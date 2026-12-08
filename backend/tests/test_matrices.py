import uuid

import pytest
from fastapi.testclient import TestClient

from app.db import init_db, session_scope
from app.main import app, reset_store
from app.models import RiskMatrix

client = TestClient(app)


@pytest.fixture
def database():
    reset_store()
    error = init_db()
    if error:
        pytest.skip(error)
    created: list[uuid.UUID] = []
    yield created
    with session_scope() as session:
        for matrix_id in created:
            row = session.get(RiskMatrix, matrix_id)
            if row is not None:
                session.delete(row)
    reset_store()


def _compute_sample() -> None:
    assert client.post("/api/sample").status_code == 200
    computed = client.post("/api/compute")
    assert computed.status_code == 200


def test_save_and_load_matrix(database):
    _compute_sample()
    saved = client.post("/api/matrices", json={"name": "  Sample scale  "})
    assert saved.status_code == 201
    body = saved.json()
    matrix_id = uuid.UUID(body["id"])
    database.append(matrix_id)
    assert body["name"] == "Sample scale"
    assert body["cell_count"] == 125

    listed = client.get("/api/matrices")
    assert listed.status_code == 200
    assert {"id": body["id"], "name": "Sample scale"} in listed.json()

    assert client.delete("/api/levels/1").status_code == 200
    loaded = client.post(f"/api/matrices/{body['id']}/load")
    assert loaded.status_code == 200
    restored = loaded.json()
    assert len(restored["levels"]) == 15
    assert len(restored["risks"]) == 125
    assert {level["name"] for level in restored["levels"] if level["kind"] == "severity"} == {
        "Negligible",
        "Minor",
        "Moderate",
        "Major",
        "Catastrophic",
    }


def test_saving_the_same_name_keeps_the_id(database):
    _compute_sample()
    first = client.post("/api/matrices", json={"name": "Shop floor"})
    assert first.status_code == 201
    matrix_id = first.json()["id"]
    database.append(uuid.UUID(matrix_id))

    assert client.delete("/api/levels/1").status_code == 200
    assert client.post("/api/compute").status_code == 200
    again = client.post("/api/matrices", json={"name": "shop floor"})
    assert again.status_code == 200
    body = again.json()
    assert body["id"] == matrix_id
    assert body["name"] == "shop floor"
    assert body["cell_count"] == 100

    listed = client.get("/api/matrices")
    assert listed.status_code == 200
    matches = [row for row in listed.json() if row["name"].lower() == "shop floor"]
    assert matches == [{"id": matrix_id, "name": "shop floor"}]

    loaded = client.post(f"/api/matrices/{matrix_id}/load")
    assert loaded.status_code == 200
    restored = loaded.json()
    assert len(restored["risks"]) == 100
    assert "Negligible" not in {level["name"] for level in restored["levels"]}


def test_save_requires_a_computed_matrix(database):
    empty = client.post("/api/matrices", json={"name": "Empty"})
    assert empty.status_code == 400


def test_blank_matrix_name_is_rejected(database):
    _compute_sample()
    blank = client.post("/api/matrices", json={"name": "   "})
    assert blank.status_code == 422
