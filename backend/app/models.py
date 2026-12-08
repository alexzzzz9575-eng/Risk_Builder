"""Stored risk assessments, matrices, matrix levels, cells, and risk records."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.matrix import DESCRIPTION_MAX, NAME_MAX

MATRIX_NAME_MAX = 80
RISK_NAME_MAX = 80
RISK_DESCRIPTION_MAX = 2000


class Base(DeclarativeBase):
    pass


class RiskMatrix(Base):
    """A named risk matrix. One row exists per name, ignoring letter case."""

    __tablename__ = "risk_matrices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(MATRIX_NAME_MAX), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RiskMatrixLevel(Base):
    """One severity, occurrence, or detectability level on a saved matrix."""

    __tablename__ = "risk_matrix_levels"
    __table_args__ = (
        UniqueConstraint("risk_matrix_id", "kind", "rank", name="uq_risk_matrix_levels_kind_rank"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    risk_matrix_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("risk_matrices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX), nullable=False, default="")


class RiskMatrixCell(Base):
    """One severity, occurrence, and detectability combination in a saved matrix."""

    __tablename__ = "risk_matrix_cells"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    risk_matrix_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("risk_matrices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    severity_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    severity_name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    severity_description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX), nullable=False, default="")
    occurrence_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    occurrence_name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    occurrence_description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX), nullable=False, default="")
    detectability_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    detectability_name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    detectability_description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX), nullable=False, default="")
    score: Mapped[int] = mapped_column(Integer, nullable=False)


class RiskAssessment(Base):
    """A risk assessment row.

    ``created_at`` orders rows in the builder. It is not one of the assessment fields.
    """

    __tablename__ = "risk_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    risk_matrix_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "risk_matrices.id",
            name="risk_assessments_risk_matrix_id_fkey",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RiskRecord(Base):
    """A risk built for one assessment.

    Criticality and risk score are derived from the linked level ranks.
    ``created_at`` orders rows. It is not one of the risk fields.
    """

    __tablename__ = "risk_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    risk_assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("risk_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    severity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("risk_matrix_levels.id", ondelete="SET NULL"),
        nullable=True,
    )
    occurrence_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("risk_matrix_levels.id", ondelete="SET NULL"),
        nullable=True,
    )
    detectability_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("risk_matrix_levels.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(RISK_NAME_MAX), nullable=False, default="", server_default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


Index("uq_risk_matrices_name_lower", func.lower(RiskMatrix.name), unique=True)
