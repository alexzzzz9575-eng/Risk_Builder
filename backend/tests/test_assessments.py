import uuid

import pytest
from fastapi.testclient import TestClient

from app.db import init_db, session_scope
from app.main import app
from app.models import RiskAssessment, RiskMatrix

client = TestClient(app)


@pytest.fixture
def database():
    error = init_db()
    if error:
        pytest.skip(error)
    created: list[uuid.UUID] = []
    yield created
    with session_scope() as session:
        for assessment_id in created:
            row = session.get(RiskAssessment, assessment_id)
            if row is not None:
                session.delete(row)


def test_create_list_and_update_assessment(database):
    created = client.post("/api/assessments", json={})
    assert created.status_code == 201
    body = created.json()
    assessment_id = uuid.UUID(body["id"])
    database.append(assessment_id)
    assert body["description"] == ""
    assert body["risk_matrix_id"] is None

    matrix_id = uuid.uuid4()
    with session_scope() as session:
        session.add(RiskMatrix(id=matrix_id, name=f"Assessment link {matrix_id}"))
    described = client.post(
        "/api/assessments",
        json={"description": "  Brake fade on a long descent  ", "risk_matrix_id": str(matrix_id)},
    )
    assert described.status_code == 201
    described_body = described.json()
    database.append(uuid.UUID(described_body["id"]))
    assert described_body["description"] == "Brake fade on a long descent"
    assert described_body["risk_matrix_id"] == str(matrix_id)

    updated = client.patch(
        f"/api/assessments/{body['id']}",
        json={"description": "  Steering pull after impact  "},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Steering pull after impact"
    assert updated.json()["risk_matrix_id"] is None

    listed = client.get("/api/assessments")
    assert listed.status_code == 200
    by_id = {item["id"]: item for item in listed.json()}
    assert by_id[body["id"]]["description"] == "Steering pull after impact"
    assert by_id[described_body["id"]]["risk_matrix_id"] == str(matrix_id)
    assert listed.json().index(by_id[body["id"]]) < listed.json().index(by_id[described_body["id"]])

    missing = client.post(
        "/api/assessments",
        json={"description": "No such matrix", "risk_matrix_id": str(uuid.uuid4())},
    )
    assert missing.status_code == 400

    with session_scope() as session:
        row = session.get(RiskMatrix, matrix_id)
        if row is not None:
            session.delete(row)


def test_missing_assessment_is_not_found(database):
    missing = client.patch(f"/api/assessments/{uuid.uuid4()}", json={"description": "Gone"})
    assert missing.status_code == 404
    assert client.delete(f"/api/assessments/{uuid.uuid4()}").status_code == 404


def test_delete_assessment_removes_the_record_and_its_risks(database):
    created = client.post("/api/assessments", json={"description": "Packaging line jam"})
    assert created.status_code == 201
    assessment_id = created.json()["id"]
    database.append(uuid.UUID(assessment_id))

    record = client.post(f"/api/assessments/{assessment_id}/risk-records", json={})
    assert record.status_code == 201

    deleted = client.delete(f"/api/assessments/{assessment_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    listed = client.get("/api/assessments")
    assert listed.status_code == 200
    assert assessment_id not in {item["id"] for item in listed.json()}
    assert client.get(f"/api/assessments/{assessment_id}/risk-records").status_code == 404


def test_description_has_a_length_limit(database):
    too_long = client.post("/api/assessments", json={"description": "x" * 2001})
    assert too_long.status_code == 422
