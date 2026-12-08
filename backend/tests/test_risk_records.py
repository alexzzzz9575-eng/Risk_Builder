import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import db
from app.db import _backfill_matrix_levels, init_db, session_scope
from app.main import app, reset_store
from app.models import RiskAssessment, RiskMatrix, RiskMatrixLevel

client = TestClient(app)


@pytest.fixture
def database():
    reset_store()
    error = init_db()
    if error:
        pytest.skip(error)
    matrices: list[uuid.UUID] = []
    assessments: list[uuid.UUID] = []
    yield matrices, assessments
    with session_scope() as session:
        for assessment_id in assessments:
            row = session.get(RiskAssessment, assessment_id)
            if row is not None:
                session.delete(row)
        for matrix_id in matrices:
            row = session.get(RiskMatrix, matrix_id)
            if row is not None:
                session.delete(row)
    reset_store()


def _save_sample(matrices: list[uuid.UUID]) -> str:
    assert client.post("/api/sample").status_code == 200
    assert client.post("/api/compute").status_code == 200
    saved = client.post("/api/matrices", json={"name": f"Records {uuid.uuid4()}"})
    assert saved.status_code == 201
    matrix_id = saved.json()["id"]
    matrices.append(uuid.UUID(matrix_id))
    return matrix_id


def _levels(matrix_id: str) -> list[dict]:
    listed = client.get(f"/api/matrices/{matrix_id}/levels")
    assert listed.status_code == 200
    return listed.json()


def test_saving_a_matrix_stores_its_levels(database):
    matrices, _assessments = database
    matrix_id = _save_sample(matrices)
    levels = _levels(matrix_id)
    assert len(levels) == 15
    assert {level["name"] for level in levels if level["kind"] == "severity"} == {
        "Negligible",
        "Minor",
        "Moderate",
        "Major",
        "Catastrophic",
    }


def test_overwriting_a_matrix_keeps_remaining_level_ids(database):
    matrices, _assessments = database
    matrix_id = _save_sample(matrices)
    before = _levels(matrix_id)
    kept = next(level for level in before if level["kind"] == "severity" and level["rank"] == 2)
    removed = next(level for level in before if level["kind"] == "severity" and level["rank"] == 1)

    assert client.delete("/api/levels/1").status_code == 200
    assert client.post("/api/compute").status_code == 200
    listed = client.get("/api/matrices")
    name = next(row["name"] for row in listed.json() if row["id"] == matrix_id)
    again = client.post("/api/matrices", json={"name": name})
    assert again.status_code == 200
    assert again.json()["id"] == matrix_id

    after = _levels(matrix_id)
    ids = {level["id"] for level in after}
    assert kept["id"] in ids
    assert removed["id"] not in ids
    assert not any(level["kind"] == "severity" and level["rank"] == 1 for level in after)


def test_cells_without_levels_are_backfilled(database):
    matrices, _assessments = database
    matrix_id = _save_sample(matrices)
    with session_scope() as session:
        session.execute(delete(RiskMatrixLevel).where(RiskMatrixLevel.risk_matrix_id == uuid.UUID(matrix_id)))
    _backfill_matrix_levels(db.engine)
    assert len(_levels(matrix_id)) == 15


def test_risk_record_scores_follow_the_assessment_matrix(database):
    matrices, assessments = database
    matrix_id = _save_sample(matrices)
    levels = _levels(matrix_id)
    severity = next(level for level in levels if level["kind"] == "severity" and level["rank"] == 2)
    occurrence = next(level for level in levels if level["kind"] == "occurrence" and level["rank"] == 3)
    detectability = next(level for level in levels if level["kind"] == "detectability" and level["rank"] == 4)

    created_assessment = client.post(
        "/api/assessments",
        json={"description": "Brake test", "risk_matrix_id": matrix_id},
    )
    assert created_assessment.status_code == 201
    assessment_id = created_assessment.json()["id"]
    assessments.append(uuid.UUID(assessment_id))

    created = client.post(f"/api/assessments/{assessment_id}/risk-records", json={})
    assert created.status_code == 201
    record = created.json()
    assert record["criticality"] is None
    assert record["risk_score"] is None
    assert record["name"] == ""

    updated = client.patch(
        f"/api/risk-records/{record['id']}",
        json={
            "name": "  Fade  ",
            "description": "  Long descent  ",
            "severity_id": severity["id"],
            "occurrence_id": occurrence["id"],
            "detectability_id": detectability["id"],
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "Fade"
    assert body["description"] == "Long descent"
    assert body["criticality"] == 6
    assert body["risk_score"] == 24

    listed = client.get(f"/api/assessments/{assessment_id}/risk-records")
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == record["id"]

    cleared = client.patch(f"/api/risk-records/{record['id']}", json={"severity_id": None})
    assert cleared.status_code == 200
    assert cleared.json()["criticality"] is None
    assert cleared.json()["risk_score"] is None

    wrong_kind = client.patch(
        f"/api/risk-records/{record['id']}",
        json={"severity_id": occurrence["id"]},
    )
    assert wrong_kind.status_code == 400

    other = _save_sample(matrices)
    foreign = next(level for level in _levels(other) if level["kind"] == "severity")
    rejected = client.patch(f"/api/risk-records/{record['id']}", json={"severity_id": foreign["id"]})
    assert rejected.status_code == 400


def test_sod_requires_a_linked_matrix(database):
    _matrices, assessments = database
    created_assessment = client.post("/api/assessments", json={"description": "Unlinked"})
    assert created_assessment.status_code == 201
    assessment_id = created_assessment.json()["id"]
    assessments.append(uuid.UUID(assessment_id))
    created = client.post(
        f"/api/assessments/{assessment_id}/risk-records",
        json={"severity_id": str(uuid.uuid4())},
    )
    assert created.status_code == 400


def test_missing_risk_record_is_not_found(database):
    missing = client.patch(f"/api/risk-records/{uuid.uuid4()}", json={"name": "Gone"})
    assert missing.status_code == 404
