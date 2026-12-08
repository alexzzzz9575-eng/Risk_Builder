"""Risk records built for a stored risk assessment."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.matrix import criticality_score, risk_score
from app.models import RISK_DESCRIPTION_MAX, RISK_NAME_MAX, RiskAssessment, RiskMatrixLevel, RiskRecord

router = APIRouter()

_KINDS = ("severity", "occurrence", "detectability")


class RiskRecordWrite(BaseModel):
    name: str = Field(default="", max_length=RISK_NAME_MAX)
    description: str = Field(default="", max_length=RISK_DESCRIPTION_MAX)
    severity_id: uuid.UUID | None = None
    occurrence_id: uuid.UUID | None = None
    detectability_id: uuid.UUID | None = None


class RiskRecordUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=RISK_NAME_MAX)
    description: str | None = Field(default=None, max_length=RISK_DESCRIPTION_MAX)
    severity_id: uuid.UUID | None = None
    occurrence_id: uuid.UUID | None = None
    detectability_id: uuid.UUID | None = None


class RiskRecordOut(BaseModel):
    id: uuid.UUID
    risk_assessment_id: uuid.UUID
    severity_id: uuid.UUID | None
    occurrence_id: uuid.UUID | None
    detectability_id: uuid.UUID | None
    criticality: int | None
    risk_score: int | None
    name: str
    description: str


def _require_database() -> None:
    if db.SessionLocal is None:
        db.init_db()
    if db.SessionLocal is None:
        raise HTTPException(status_code=503, detail=db.database_error or db.UNAVAILABLE)


def _run(work):
    _require_database()
    try:
        with db.session_scope() as session:
            return work(session)
    except HTTPException:
        raise
    except IntegrityError as exc:
        raise HTTPException(status_code=400, detail="That level is not on this Risk Matrix.") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=db.database_error or db.UNAVAILABLE) from exc


def _clean(value: str) -> str:
    return value.strip()


def _assessment(session, assessment_id: uuid.UUID) -> RiskAssessment:
    row = session.get(RiskAssessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Risk assessment not found.")
    return row


def _level(session, level_id: uuid.UUID | None, kind: str, matrix_id: uuid.UUID | None) -> None:
    if level_id is None:
        return
    if matrix_id is None:
        raise HTTPException(
            status_code=400,
            detail="Link a Risk Matrix on this assessment before choosing severity, occurrence, or detectability.",
        )
    level = session.get(RiskMatrixLevel, level_id)
    if level is None or level.risk_matrix_id != matrix_id or level.kind != kind:
        raise HTTPException(status_code=400, detail=f"That {kind} level is not on this Risk Matrix.")


def _scores(levels: dict[uuid.UUID, RiskMatrixLevel], row: RiskRecord) -> tuple[int | None, int | None]:
    severity = levels.get(row.severity_id) if row.severity_id else None
    occurrence = levels.get(row.occurrence_id) if row.occurrence_id else None
    detectability = levels.get(row.detectability_id) if row.detectability_id else None
    if severity is None or occurrence is None:
        return None, None
    criticality = criticality_score(severity.rank, occurrence.rank)
    if detectability is None:
        return criticality, None
    return criticality, risk_score(severity.rank, occurrence.rank, detectability.rank)


def _load_levels(session, rows: list[RiskRecord]) -> dict[uuid.UUID, RiskMatrixLevel]:
    ids = {
        level_id
        for row in rows
        for level_id in (row.severity_id, row.occurrence_id, row.detectability_id)
        if level_id is not None
    }
    if not ids:
        return {}
    found = session.scalars(select(RiskMatrixLevel).where(RiskMatrixLevel.id.in_(ids))).all()
    return {level.id: level for level in found}


def _out(row: RiskRecord, levels: dict[uuid.UUID, RiskMatrixLevel]) -> RiskRecordOut:
    criticality, score = _scores(levels, row)
    return RiskRecordOut(
        id=row.id,
        risk_assessment_id=row.risk_assessment_id,
        severity_id=row.severity_id,
        occurrence_id=row.occurrence_id,
        detectability_id=row.detectability_id,
        criticality=criticality,
        risk_score=score,
        name=row.name,
        description=row.description,
    )


def _records(session, rows: list[RiskRecord]) -> list[RiskRecordOut]:
    levels = _load_levels(session, rows)
    return [_out(row, levels) for row in rows]


@router.get("/api/assessments/{assessment_id}/risk-records", response_model=list[RiskRecordOut])
def list_risk_records(assessment_id: uuid.UUID) -> list[RiskRecordOut]:
    def work(session):
        _assessment(session, assessment_id)
        rows = session.scalars(
            select(RiskRecord)
            .where(RiskRecord.risk_assessment_id == assessment_id)
            .order_by(RiskRecord.created_at, RiskRecord.id)
        ).all()
        return _records(session, list(rows))

    return _run(work)


@router.post(
    "/api/assessments/{assessment_id}/risk-records",
    response_model=RiskRecordOut,
    status_code=201,
)
def create_risk_record(assessment_id: uuid.UUID, payload: RiskRecordWrite) -> RiskRecordOut:
    def work(session):
        assessment = _assessment(session, assessment_id)
        for kind in _KINDS:
            _level(session, getattr(payload, f"{kind}_id"), kind, assessment.risk_matrix_id)
        row = RiskRecord(
            risk_assessment_id=assessment.id,
            name=_clean(payload.name),
            description=_clean(payload.description),
            severity_id=payload.severity_id,
            occurrence_id=payload.occurrence_id,
            detectability_id=payload.detectability_id,
        )
        session.add(row)
        session.flush()
        session.refresh(row)
        return _records(session, [row])[0]

    return _run(work)


@router.patch("/api/risk-records/{record_id}", response_model=RiskRecordOut)
def update_risk_record(record_id: uuid.UUID, payload: RiskRecordUpdate) -> RiskRecordOut:
    changes = payload.model_dump(exclude_unset=True)

    def work(session):
        row = session.get(RiskRecord, record_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Risk record not found.")
        assessment = _assessment(session, row.risk_assessment_id)
        if "name" in changes:
            row.name = _clean(changes["name"] or "")
        if "description" in changes:
            row.description = _clean(changes["description"] or "")
        for kind in _KINDS:
            key = f"{kind}_id"
            if key not in changes:
                continue
            _level(session, changes[key], kind, assessment.risk_matrix_id)
            setattr(row, key, changes[key])
        session.flush()
        session.refresh(row)
        return _records(session, [row])[0]

    return _run(work)
