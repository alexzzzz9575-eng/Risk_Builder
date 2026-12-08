"""Severity, occurrence, and detectability combinations for the risk matrix."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class DimensionKind(str, Enum):
    severity = "severity"
    occurrence = "occurrence"
    detectability = "detectability"


class MatrixError(Exception):
    """A matrix request the service can explain to the caller."""


class LevelNotFound(Exception):
    """Raised when a level id is not in the current catalog."""

    def __init__(self) -> None:
        super().__init__("Level not found.")


KIND_ORDER = {
    DimensionKind.severity: 0,
    DimensionKind.occurrence: 1,
    DimensionKind.detectability: 2,
}


@dataclass(frozen=True)
class Level:
    id: int
    kind: DimensionKind
    rank: int
    name: str
    description: str


@dataclass(frozen=True)
class Criticality:
    id: int
    severity_id: int
    occurrence_id: int
    score: int


@dataclass(frozen=True)
class Risk:
    id: int
    severity_id: int
    occurrence_id: int
    detectability_id: int
    criticality_id: int
    score: int


NAME_MAX = 32
DESCRIPTION_MAX = 64

SAMPLE_LEVELS: tuple[tuple[DimensionKind, int, str, str], ...] = (
    (DimensionKind.severity, 1, "Negligible", "No noticeable effect."),
    (DimensionKind.severity, 2, "Minor", "Small effect, no real harm."),
    (DimensionKind.severity, 3, "Moderate", "Degraded performance or limited harm."),
    (DimensionKind.severity, 4, "Major", "Serious injury or loss of function."),
    (DimensionKind.severity, 5, "Catastrophic", "Life-threatening or complete failure."),
    (DimensionKind.occurrence, 1, "Remote", "Very unlikely over the life of the product."),
    (DimensionKind.occurrence, 2, "Low", "Relatively few incidents expected."),
    (DimensionKind.occurrence, 3, "Occasional", "Happens from time to time."),
    (DimensionKind.occurrence, 4, "Frequent", "Will happen repeatedly."),
    (DimensionKind.occurrence, 5, "Almost certain", "Expected in nearly every case."),
    (DimensionKind.detectability, 1, "Almost certain", "Detection is almost sure."),
    (DimensionKind.detectability, 2, "High", "Very likely to be detected."),
    (DimensionKind.detectability, 3, "Moderate", "A fair chance of detection."),
    (DimensionKind.detectability, 4, "Low", "Unlikely to be detected."),
    (DimensionKind.detectability, 5, "Almost impossible", "No reliable way to detect it."),
)


def normalize_text(name: str, description: str) -> tuple[str, str]:
    cleaned_name = name.strip()
    cleaned_description = description.strip()
    if not cleaned_name:
        raise MatrixError("Name is required.")
    if len(cleaned_name) > NAME_MAX:
        raise MatrixError(f"Name must be {NAME_MAX} characters or fewer.")
    if len(cleaned_description) > DESCRIPTION_MAX:
        raise MatrixError(f"Description must be {DESCRIPTION_MAX} characters or fewer.")
    return cleaned_name, cleaned_description


def ensure_unique_rank(
    levels: list[Level],
    kind: DimensionKind,
    rank: int,
    ignore_id: int | None = None,
) -> None:
    for level in levels:
        if level.id == ignore_id:
            continue
        if level.kind == kind and level.rank == rank:
            raise MatrixError(f"Rank {rank} is already used for {kind.value}.")


def _ordered(levels: list[Level], kind: DimensionKind) -> list[Level]:
    chosen = [level for level in levels if level.kind == kind]
    return sorted(chosen, key=lambda level: (level.rank, level.id))


def criticality_score(severity_rank: int, occurrence_rank: int) -> int:
    return severity_rank * occurrence_rank


def risk_score(severity_rank: int, occurrence_rank: int, detectability_rank: int) -> int:
    return severity_rank * occurrence_rank * detectability_rank


def compute(levels: list[Level]) -> tuple[list[Criticality], list[Risk]]:
    """Build every SO criticality and every SOD risk from the current levels."""
    severities = _ordered(levels, DimensionKind.severity)
    occurrences = _ordered(levels, DimensionKind.occurrence)
    detectabilities = _ordered(levels, DimensionKind.detectability)
    missing = [
        kind.value
        for kind, rows in (
            (DimensionKind.severity, severities),
            (DimensionKind.occurrence, occurrences),
            (DimensionKind.detectability, detectabilities),
        )
        if not rows
    ]
    if missing:
        raise MatrixError(f"Add at least one level for: {', '.join(missing)}.")

    criticalities: list[Criticality] = []
    by_pair: dict[tuple[int, int], Criticality] = {}
    next_criticality_id = 1
    for severity in severities:
        for occurrence in occurrences:
            record = Criticality(
                id=next_criticality_id,
                severity_id=severity.id,
                occurrence_id=occurrence.id,
                score=criticality_score(severity.rank, occurrence.rank),
            )
            criticalities.append(record)
            by_pair[(severity.id, occurrence.id)] = record
            next_criticality_id += 1

    risks: list[Risk] = []
    next_risk_id = 1
    for severity in severities:
        for occurrence in occurrences:
            criticality = by_pair[(severity.id, occurrence.id)]
            for detectability in detectabilities:
                risks.append(
                    Risk(
                        id=next_risk_id,
                        severity_id=severity.id,
                        occurrence_id=occurrence.id,
                        detectability_id=detectability.id,
                        criticality_id=criticality.id,
                        score=risk_score(severity.rank, occurrence.rank, detectability.rank),
                    )
                )
                next_risk_id += 1
    return criticalities, risks
