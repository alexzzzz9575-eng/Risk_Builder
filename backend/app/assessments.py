"""HTTP routes for risk assessment records stored in PostgreSQL."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import RiskAssessment

ASSESSMENT_DESCRIPTION_MAX = 2000

router = APIRouter()


class AssessmentWrite(BaseModel):
    description: str = Field(default="", max_length=ASSESSMENT_DESCRIPTION_MAX)
    risk_matrix_id: uuid.UUID | None = None


class AssessmentUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=ASSESSMENT_DESCRIPTION_MAX)
    risk_matrix_id: uuid.UUID | None = None


class AssessmentRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    description: str
    risk_matrix_id: uuid.UUID | None


def _require_database() -> None:
    if db.SessionLocal is None:
        db.init_db()
    if db.SessionLocal is None:
        raise HTTPException(status_code=503, detail=db.database_error or db.UNAVAILABLE)


def _cleaned_description(value: str) -> str:
    return value.strip()


def _run(work):
    _require_database()
    try:
        with db.session_scope() as session:
            return work(session)
    except HTTPException:
        raise
    except IntegrityError as exc:
        raise HTTPException(status_code=400, detail="Risk matrix not found.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=db.database_error or db.UNAVAILABLE) from exc


@router.get("/api/assessments", response_model=list[AssessmentRecord])
def list_assessments() -> list[AssessmentRecord]:
    def work(session):
        rows = session.scalars(select(RiskAssessment).order_by(RiskAssessment.created_at, RiskAssessment.id)).all()
        return [AssessmentRecord.model_validate(row) for row in rows]

    return _run(work)


@router.post("/api/assessments", response_model=AssessmentRecord, status_code=201)
def create_assessment(payload: AssessmentWrite) -> AssessmentRecord:
    def work(session):
        row = RiskAssessment(
            description=_cleaned_description(payload.description),
            risk_matrix_id=payload.risk_matrix_id,
        )
        session.add(row)
        session.flush()
        session.refresh(row)
        return AssessmentRecord.model_validate(row)

    return _run(work)


@router.patch("/api/assessments/{assessment_id}", response_model=AssessmentRecord)
def update_assessment(assessment_id: uuid.UUID, payload: AssessmentUpdate) -> AssessmentRecord:
    changes = payload.model_dump(exclude_unset=True)

    def work(session):
        row = session.get(RiskAssessment, assessment_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Risk assessment not found.")
        if "description" in changes:
            row.description = _cleaned_description(changes["description"] or "")
        if "risk_matrix_id" in changes:
            row.risk_matrix_id = changes["risk_matrix_id"]
        session.flush()
        session.refresh(row)
        return AssessmentRecord.model_validate(row)

    return _run(work)


@router.delete("/api/assessments/{assessment_id}", status_code=204)
def delete_assessment(assessment_id: uuid.UUID) -> Response:
    def work(session):
        row = session.get(RiskAssessment, assessment_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Risk assessment not found.")
        session.delete(row)
        return Response(status_code=204)

    return _run(work)
