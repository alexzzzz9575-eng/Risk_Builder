"""Request and response bodies for the risk matrix API."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.matrix import DESCRIPTION_MAX, NAME_MAX, DimensionKind


class LevelInput(BaseModel):
    kind: DimensionKind
    rank: int = Field(..., ge=1, le=100)
    name: str = Field(..., min_length=1, max_length=NAME_MAX)
    description: str = Field(default="", max_length=DESCRIPTION_MAX)


class LevelUpdate(BaseModel):
    rank: int = Field(..., ge=1, le=100)
    name: str = Field(..., min_length=1, max_length=NAME_MAX)
    description: str = Field(default="", max_length=DESCRIPTION_MAX)


class LevelRecord(BaseModel):
    id: int
    kind: DimensionKind
    rank: int
    name: str
    description: str


class CriticalityRecord(BaseModel):
    id: int
    severity_id: int
    occurrence_id: int
    score: int


class RiskRecord(BaseModel):
    id: int
    severity_id: int
    occurrence_id: int
    detectability_id: int
    criticality_id: int
    score: int


class MatrixState(BaseModel):
    levels: list[LevelRecord]
    criticalities: list[CriticalityRecord]
    risks: list[RiskRecord]


class LinkedLevel(BaseModel):
    id: int
    rank: int
    name: str
    description: str


class RiskView(BaseModel):
    id: int
    score: int
    severity: LinkedLevel
    occurrence: LinkedLevel
    detectability: LinkedLevel
    criticality_id: int
    criticality_score: int


class ScoreGroupMember(BaseModel):
    risk_id: int
    criticality_id: int
    severity: LinkedLevel
    occurrence: LinkedLevel


class ScoreGroupView(BaseModel):
    criticality_score: int
    risk_score: int | None
    detectability: LinkedLevel
    records: list[ScoreGroupMember]
