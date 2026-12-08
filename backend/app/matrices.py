"""Save and load named risk matrices in PostgreSQL."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.api import export_matrix, install_levels
from app.matrix import KIND_ORDER, DimensionKind, MatrixError
from app.models import MATRIX_NAME_MAX, RiskMatrix, RiskMatrixCell, RiskMatrixLevel
from app.schemas import MatrixState

router = APIRouter()


class MatrixName(BaseModel):
    name: str = Field(..., min_length=1, max_length=MATRIX_NAME_MAX)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required.")
        return cleaned


class MatrixSummary(BaseModel):
    id: uuid.UUID
    name: str


class MatrixCreated(MatrixSummary):
    cell_count: int


class MatrixLevelRecord(BaseModel):
    id: uuid.UUID
    kind: str
    rank: int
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
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=db.database_error or db.UNAVAILABLE) from exc


def _levels_from_cells(cells: list[RiskMatrixCell]) -> list[tuple[DimensionKind, int, str, str]]:
    seen: dict[tuple[DimensionKind, int], tuple[DimensionKind, int, str, str]] = {}
    for cell in cells:
        for kind, rank, name, description in (
            (DimensionKind.severity, cell.severity_rank, cell.severity_name, cell.severity_description),
            (DimensionKind.occurrence, cell.occurrence_rank, cell.occurrence_name, cell.occurrence_description),
            (
                DimensionKind.detectability,
                cell.detectability_rank,
                cell.detectability_name,
                cell.detectability_description,
            ),
        ):
            seen.setdefault((kind, rank), (kind, rank, name, description))
    return sorted(seen.values(), key=lambda item: (KIND_ORDER[item[0]], item[1]))


@router.get("/api/matrices", response_model=list[MatrixSummary])
def list_matrices() -> list[MatrixSummary]:
    def work(session):
        rows = session.scalars(select(RiskMatrix).order_by(func.lower(RiskMatrix.name), RiskMatrix.id)).all()
        return [MatrixSummary(id=row.id, name=row.name) for row in rows]

    return _run(work)


def _store_levels(session, matrix_id: uuid.UUID, levels) -> None:
    """Keep one level row per kind and rank, reusing its id when the rank remains."""
    existing = session.scalars(
        select(RiskMatrixLevel).where(RiskMatrixLevel.risk_matrix_id == matrix_id)
    ).all()
    by_key = {(row.kind, row.rank): row for row in existing}
    seen: set[tuple[str, int]] = set()
    for level in levels:
        key = (level.kind.value, level.rank)
        seen.add(key)
        row = by_key.get(key)
        if row is None:
            session.add(
                RiskMatrixLevel(
                    risk_matrix_id=matrix_id,
                    kind=key[0],
                    rank=level.rank,
                    name=level.name,
                    description=level.description,
                )
            )
            continue
        row.name = level.name
        row.description = level.description
    for key, row in by_key.items():
        if key not in seen:
            session.delete(row)


def _store_cells(session, matrix_id: uuid.UUID, risks, by_id: dict) -> None:
    session.execute(delete(RiskMatrixCell).where(RiskMatrixCell.risk_matrix_id == matrix_id))
    for risk in risks:
        severity = by_id[risk.severity_id]
        occurrence = by_id[risk.occurrence_id]
        detectability = by_id[risk.detectability_id]
        session.add(
            RiskMatrixCell(
                risk_matrix_id=matrix_id,
                severity_rank=severity.rank,
                severity_name=severity.name,
                severity_description=severity.description,
                occurrence_rank=occurrence.rank,
                occurrence_name=occurrence.name,
                occurrence_description=occurrence.description,
                detectability_rank=detectability.rank,
                detectability_name=detectability.name,
                detectability_description=detectability.description,
                score=risk.score,
            )
        )


@router.post("/api/matrices", response_model=MatrixCreated, status_code=201)
def save_matrix(payload: MatrixName, response: Response) -> MatrixCreated:
    """Create a matrix, or replace the cells of the matrix that already has this name."""
    try:
        levels, risks = export_matrix()
    except MatrixError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    by_id = {level.id: level for level in levels}

    def work(session):
        matrix = session.scalar(
            select(RiskMatrix).where(func.lower(RiskMatrix.name) == payload.name.lower())
        )
        created = matrix is None
        if created:
            matrix = RiskMatrix(name=payload.name)
            session.add(matrix)
            try:
                session.flush()
            except IntegrityError:
                session.rollback()
                matrix = session.scalar(
                    select(RiskMatrix).where(func.lower(RiskMatrix.name) == payload.name.lower())
                )
                if matrix is None:
                    raise
                created = False
        matrix.name = payload.name
        _store_levels(session, matrix.id, levels)
        _store_cells(session, matrix.id, risks, by_id)
        session.flush()
        return MatrixCreated(id=matrix.id, name=matrix.name, cell_count=len(risks)), created

    body, created = _run(work)
    if not created:
        response.status_code = 200
    return body


@router.get("/api/matrices/{matrix_id}/levels", response_model=list[MatrixLevelRecord])
def list_matrix_levels(matrix_id: uuid.UUID) -> list[MatrixLevelRecord]:
    def work(session):
        matrix = session.get(RiskMatrix, matrix_id)
        if matrix is None:
            raise HTTPException(status_code=404, detail="Risk matrix not found.")
        rows = session.scalars(
            select(RiskMatrixLevel).where(RiskMatrixLevel.risk_matrix_id == matrix.id)
        ).all()
        ordered = sorted(rows, key=lambda row: (KIND_ORDER[DimensionKind(row.kind)], row.rank, row.name))
        return [
            MatrixLevelRecord(
                id=row.id,
                kind=row.kind,
                rank=row.rank,
                name=row.name,
                description=row.description,
            )
            for row in ordered
        ]

    return _run(work)


@router.post("/api/matrices/{matrix_id}/load", response_model=MatrixState)
def load_matrix(matrix_id: uuid.UUID) -> MatrixState:
    def work(session):
        matrix = session.get(RiskMatrix, matrix_id)
        if matrix is None:
            raise HTTPException(status_code=404, detail="Risk matrix not found.")
        cells = session.scalars(
            select(RiskMatrixCell).where(RiskMatrixCell.risk_matrix_id == matrix.id)
        ).all()
        if not cells:
            raise HTTPException(status_code=404, detail="That risk matrix has no cells.")
        try:
            return install_levels(_levels_from_cells(list(cells)))
        except MatrixError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return _run(work)
