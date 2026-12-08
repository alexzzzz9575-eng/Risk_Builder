"""HTTP routes for the risk matrix service."""

from __future__ import annotations

import itertools
import threading

from fastapi import APIRouter, HTTPException

from app.matrix import (
    KIND_ORDER,
    SAMPLE_LEVELS,
    Criticality,
    DimensionKind,
    Level,
    LevelNotFound,
    MatrixError,
    Risk,
    compute,
    ensure_unique_rank,
    normalize_text,
)
from app.schemas import (
    CriticalityRecord,
    LevelInput,
    LevelRecord,
    LevelUpdate,
    LinkedLevel,
    MatrixState,
    RiskRecord,
    RiskView,
    ScoreGroupMember,
    ScoreGroupView,
)

router = APIRouter()

_levels: dict[int, Level] = {}
_criticalities: list[Criticality] = []
_risks: list[Risk] = []
_ids = itertools.count(1)
_lock = threading.Lock()


def reset_store() -> None:
    global _ids
    with _lock:
        _levels.clear()
        _criticalities.clear()
        _risks.clear()
        _ids = itertools.count(1)


def _snapshot() -> MatrixState:
    levels = sorted(_levels.values(), key=lambda level: (KIND_ORDER[level.kind], level.rank, level.id))
    return MatrixState(
        levels=[
            LevelRecord(
                id=level.id,
                kind=level.kind,
                rank=level.rank,
                name=level.name,
                description=level.description,
            )
            for level in levels
        ],
        criticalities=[
            CriticalityRecord(
                id=item.id,
                severity_id=item.severity_id,
                occurrence_id=item.occurrence_id,
                score=item.score,
            )
            for item in _criticalities
        ],
        risks=[
            RiskRecord(
                id=item.id,
                severity_id=item.severity_id,
                occurrence_id=item.occurrence_id,
                detectability_id=item.detectability_id,
                criticality_id=item.criticality_id,
                score=item.score,
            )
            for item in _risks
        ],
    )


def _clear_computed() -> None:
    _criticalities.clear()
    _risks.clear()


def read_state() -> MatrixState:
    with _lock:
        return _snapshot()


def export_matrix() -> tuple[list[Level], list[Risk]]:
    """Return the computed matrix that can be stored as cells."""
    with _lock:
        if not _risks:
            raise MatrixError("Compute the matrix before saving.")
        return list(_levels.values()), list(_risks)


def install_levels(rows: list[tuple[DimensionKind, int, str, str]]) -> MatrixState:
    """Replace the working matrix with saved levels and recompute every cell."""
    global _ids
    with _lock:
        _levels.clear()
        _clear_computed()
        _ids = itertools.count(1)
        for kind, rank, name, description in rows:
            level_id = next(_ids)
            _levels[level_id] = Level(level_id, kind, rank, name, description)
        criticalities, risks = compute(list(_levels.values()))
        _criticalities[:] = criticalities
        _risks[:] = risks
        return _snapshot()


def add_level(kind: DimensionKind, rank: int, name: str, description: str) -> MatrixState:
    global _ids
    cleaned_name, cleaned_description = normalize_text(name, description)
    with _lock:
        ensure_unique_rank(list(_levels.values()), kind, rank)
        level_id = next(_ids)
        _levels[level_id] = Level(level_id, kind, rank, cleaned_name, cleaned_description)
        _clear_computed()
        return _snapshot()


def update_level(level_id: int, rank: int, name: str, description: str) -> MatrixState:
    cleaned_name, cleaned_description = normalize_text(name, description)
    with _lock:
        current = _levels.get(level_id)
        if current is None:
            raise LevelNotFound()
        ensure_unique_rank(list(_levels.values()), current.kind, rank, ignore_id=level_id)
        _levels[level_id] = Level(level_id, current.kind, rank, cleaned_name, cleaned_description)
        if rank != current.rank:
            _clear_computed()
        return _snapshot()


def delete_level(level_id: int) -> MatrixState:
    with _lock:
        if level_id not in _levels:
            raise LevelNotFound()
        del _levels[level_id]
        _clear_computed()
        return _snapshot()


def compute_matrix() -> MatrixState:
    with _lock:
        criticalities, risks = compute(list(_levels.values()))
        _criticalities[:] = criticalities
        _risks[:] = risks
        return _snapshot()


class RecordNotFound(Exception):
    """Raised when a selected cell has no matching stored record."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


def _linked_level(level_id: int) -> LinkedLevel:
    level = _levels.get(level_id)
    if level is None:
        raise RecordNotFound("Level not found.")
    return LinkedLevel(
        id=level.id,
        rank=level.rank,
        name=level.name,
        description=level.description,
    )


def read_risk(risk_id: int) -> RiskView:
    with _lock:
        risk = next((item for item in _risks if item.id == risk_id), None)
        if risk is None:
            raise RecordNotFound("Risk record not found.")
        criticality = next((item for item in _criticalities if item.id == risk.criticality_id), None)
        if criticality is None:
            raise RecordNotFound("Criticality record not found.")
        return RiskView(
            id=risk.id,
            score=risk.score,
            severity=_linked_level(risk.severity_id),
            occurrence=_linked_level(risk.occurrence_id),
            detectability=_linked_level(risk.detectability_id),
            criticality_id=criticality.id,
            criticality_score=criticality.score,
        )


def read_score_group(score: int, detectability_id: int) -> ScoreGroupView:
    with _lock:
        detectability = _levels.get(detectability_id)
        if detectability is None or detectability.kind != DimensionKind.detectability:
            raise RecordNotFound("Detectability record not found.")
        members: list[ScoreGroupMember] = []
        risk_score: int | None = None
        for risk in _risks:
            if risk.detectability_id != detectability_id:
                continue
            criticality = next((item for item in _criticalities if item.id == risk.criticality_id), None)
            if criticality is None or criticality.score != score:
                continue
            if risk_score is None:
                risk_score = risk.score
            members.append(
                ScoreGroupMember(
                    risk_id=risk.id,
                    criticality_id=criticality.id,
                    severity=_linked_level(risk.severity_id),
                    occurrence=_linked_level(risk.occurrence_id),
                )
            )
        if not members:
            raise RecordNotFound("No risks match that criticality and detectability.")
        return ScoreGroupView(
            criticality_score=score,
            risk_score=risk_score,
            detectability=_linked_level(detectability_id),
            records=members,
        )


def load_sample() -> MatrixState:
    global _ids
    with _lock:
        _levels.clear()
        _clear_computed()
        _ids = itertools.count(1)
        for kind, rank, name, description in SAMPLE_LEVELS:
            level_id = next(_ids)
            _levels[level_id] = Level(level_id, kind, rank, name, description)
        return _snapshot()


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (LevelNotFound, RecordNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MatrixError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/")
def root() -> dict[str, str]:
    return {
        "service": "risk-matrix",
        "docs": "/docs",
        "state": "/api/state",
        "compute": "/api/compute",
        "assessments": "/api/assessments",
        "matrices": "/api/matrices",
        "risk_records": "/api/assessments/{id}/risk-records",
    }


@router.get("/api/state", response_model=MatrixState)
def state() -> MatrixState:
    return read_state()


@router.post("/api/levels", response_model=MatrixState)
def create_level(payload: LevelInput) -> MatrixState:
    return _run(add_level, payload.kind, payload.rank, payload.name, payload.description)


@router.patch("/api/levels/{level_id}", response_model=MatrixState)
def patch_level(level_id: int, payload: LevelUpdate) -> MatrixState:
    return _run(update_level, level_id, payload.rank, payload.name, payload.description)


@router.delete("/api/levels/{level_id}", response_model=MatrixState)
def remove_level(level_id: int) -> MatrixState:
    return _run(delete_level, level_id)


@router.get("/api/risks/{risk_id}", response_model=RiskView)
def risk_detail(risk_id: int) -> RiskView:
    return _run(read_risk, risk_id)


@router.get("/api/score-groups", response_model=ScoreGroupView)
def score_group(score: int, detectability_id: int) -> ScoreGroupView:
    return _run(read_score_group, score, detectability_id)


@router.post("/api/compute", response_model=MatrixState)
def compute_endpoint() -> MatrixState:
    return _run(compute_matrix)


@router.post("/api/sample", response_model=MatrixState)
def sample_endpoint() -> MatrixState:
    return load_sample()
