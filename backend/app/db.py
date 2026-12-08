"""PostgreSQL connection for stored risk assessments."""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

DEFAULT_DATABASE_URL = "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/risk_builder"
UNAVAILABLE = "Cannot reach PostgreSQL. Start the database and set DATABASE_URL."
_DB_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_CONNECT_ARGS = {"connect_timeout": 3}

engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None
database_error: str | None = None


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def init_db() -> str | None:
    """Connect, create the database when it is missing, and create tables."""
    global engine, SessionLocal, database_error
    url = database_url()
    bound: Engine | None = None
    try:
        bound = _open_engine(url)
        from app.models import Base

        Base.metadata.create_all(bound)
        _ensure_assessment_matrix_fk(bound)
        _backfill_matrix_levels(bound)
    except Exception:
        logger.exception("PostgreSQL init failed")
        if bound is not None:
            bound.dispose()
        if engine is not None:
            engine.dispose()
        engine = None
        SessionLocal = None
        database_error = UNAVAILABLE
        return database_error

    if engine is not None and engine is not bound:
        engine.dispose()
    engine = bound
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    database_error = None
    return None


def _ensure_assessment_matrix_fk(bound: Engine) -> None:
    """Attach the matrix reference on databases created before that table existed."""
    statement = text(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'risk_assessments_risk_matrix_id_fkey'
            ) THEN
                ALTER TABLE risk_assessments
                ADD CONSTRAINT risk_assessments_risk_matrix_id_fkey
                FOREIGN KEY (risk_matrix_id) REFERENCES risk_matrices (id)
                ON DELETE SET NULL;
            END IF;
        END $$;
        """
    )
    with bound.begin() as connection:
        connection.execute(statement)


def _backfill_matrix_levels(bound: Engine) -> None:
    """Create level rows for matrices saved before levels were stored on their own."""
    statement = text(
        """
        INSERT INTO risk_matrix_levels (id, risk_matrix_id, kind, rank, name, description)
        SELECT gen_random_uuid(), risk_matrix_id, kind, rank, name, description
        FROM (
            SELECT DISTINCT ON (risk_matrix_id, kind, rank)
                risk_matrix_id, kind, rank, name, description
            FROM (
                SELECT risk_matrix_id, 'severity' AS kind, severity_rank AS rank,
                    severity_name AS name, severity_description AS description
                FROM risk_matrix_cells
                UNION ALL
                SELECT risk_matrix_id, 'occurrence', occurrence_rank,
                    occurrence_name, occurrence_description
                FROM risk_matrix_cells
                UNION ALL
                SELECT risk_matrix_id, 'detectability', detectability_rank,
                    detectability_name, detectability_description
                FROM risk_matrix_cells
            ) AS extracted
            ORDER BY risk_matrix_id, kind, rank
        ) AS levels
        WHERE NOT EXISTS (
            SELECT 1 FROM risk_matrix_levels existing
            WHERE existing.risk_matrix_id = levels.risk_matrix_id
              AND existing.kind = levels.kind
              AND existing.rank = levels.rank
        )
        """
    )
    with bound.begin() as connection:
        connection.execute(statement)


def _open_engine(url: str) -> Engine:
    try:
        return _connected_engine(url)
    except SQLAlchemyError as exc:
        if not _missing_database(exc):
            raise
        _create_database(url)
        return _connected_engine(url)


def _connected_engine(url: str) -> Engine:
    bound = create_engine(url, pool_pre_ping=True, connect_args=_CONNECT_ARGS)
    try:
        with bound.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        bound.dispose()
        raise
    return bound


def _create_database(url: str) -> None:
    target = make_url(url)
    name = target.database
    if not name or not _DB_NAME.match(name):
        raise RuntimeError("DATABASE_URL must name a simple PostgreSQL database.")
    admin = create_engine(
        target.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
        connect_args=_CONNECT_ARGS,
    )
    try:
        with admin.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": name},
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()


def _missing_database(exc: BaseException) -> bool:
    seen: set[int] = set()
    stack = [exc]
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if getattr(current, "sqlstate", None) == "3D000":
            return True
        message = str(current).lower()
        if "database" in message and "does not exist" in message:
            return True
        orig = getattr(current, "orig", None)
        if isinstance(orig, BaseException):
            stack.append(orig)
        if current.__cause__ is not None:
            stack.append(current.__cause__)
    return False


@contextmanager
def session_scope() -> Iterator[Session]:
    if SessionLocal is None:
        raise RuntimeError(database_error or UNAVAILABLE)
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
