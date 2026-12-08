import pytest
from fastapi.testclient import TestClient

from app.main import app, reset_store
from app.matrix import (
    DimensionKind,
    Level,
    MatrixError,
    compute,
    criticality_score,
    risk_score,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_store():
    reset_store()
    yield
    reset_store()


def _level(kind: str, rank: int, name: str, description: str = "") -> dict:
    response = client.post(
        "/api/levels",
        json={"kind": kind, "rank": rank, "name": name, "description": description},
    )
    assert response.status_code == 200
    return response.json()


def _by_name(levels: list[dict], kind: str, name: str) -> dict:
    return next(level for level in levels if level["kind"] == kind and level["name"] == name)


def test_scores_are_products():
    assert criticality_score(4, 3) == 12
    assert risk_score(4, 3, 5) == 60


def test_compute_references_every_combination():
    levels = [
        Level(2, DimensionKind.severity, 2, "Major", ""),
        Level(1, DimensionKind.severity, 1, "Minor", ""),
        Level(3, DimensionKind.occurrence, 4, "Frequent", ""),
        Level(4, DimensionKind.detectability, 3, "Moderate", ""),
        Level(5, DimensionKind.detectability, 1, "High", ""),
    ]
    criticalities, risks = compute(levels)

    assert [(item.severity_id, item.occurrence_id, item.score) for item in criticalities] == [
        (1, 3, 4),
        (2, 3, 8),
    ]
    assert [(item.severity_id, item.occurrence_id, item.detectability_id, item.criticality_id, item.score) for item in risks] == [
        (1, 3, 5, 1, 4),
        (1, 3, 4, 1, 12),
        (2, 3, 5, 2, 8),
        (2, 3, 4, 2, 24),
    ]
    pairs = {(item.severity_id, item.occurrence_id): item.id for item in criticalities}
    for risk in risks:
        assert risk.criticality_id == pairs[(risk.severity_id, risk.occurrence_id)]
        assert risk.score == criticality_score(
            next(level.rank for level in levels if level.id == risk.severity_id),
            next(level.rank for level in levels if level.id == risk.occurrence_id),
        ) * next(level.rank for level in levels if level.id == risk.detectability_id)


def test_compute_requires_every_dimension():
    with pytest.raises(MatrixError, match="severity, occurrence, detectability"):
        compute([])
    with pytest.raises(MatrixError, match="occurrence, detectability"):
        compute([Level(1, DimensionKind.severity, 1, "Minor", "")])


def test_api_sample_and_compute_matrix():
    loaded = client.post("/api/sample")
    assert loaded.status_code == 200
    levels = loaded.json()["levels"]
    assert len(levels) == 15
    assert loaded.json()["criticalities"] == []
    assert loaded.json()["risks"] == []

    computed = client.post("/api/compute")
    assert computed.status_code == 200
    body = computed.json()
    assert len(body["criticalities"]) == 25
    assert len(body["risks"]) == 125
    assert body["criticalities"][0]["score"] == 1
    assert body["criticalities"][-1]["score"] == 25
    assert body["risks"][0]["score"] == 1
    assert body["risks"][-1]["score"] == 125

    severity = _by_name(body["levels"], "severity", "Catastrophic")
    occurrence = _by_name(body["levels"], "occurrence", "Almost certain")
    detectability = _by_name(body["levels"], "detectability", "Almost impossible")
    criticality = next(
        item
        for item in body["criticalities"]
        if item["severity_id"] == severity["id"] and item["occurrence_id"] == occurrence["id"]
    )
    risk = next(
        item
        for item in body["risks"]
        if item["severity_id"] == severity["id"]
        and item["occurrence_id"] == occurrence["id"]
        and item["detectability_id"] == detectability["id"]
    )
    assert criticality["score"] == 25
    assert risk["score"] == 125
    assert risk["criticality_id"] == criticality["id"]
    assert risk["severity_id"] == severity["id"]
    assert risk["occurrence_id"] == occurrence["id"]
    assert risk["detectability_id"] == detectability["id"]

    listed = client.get("/api/state")
    assert listed.status_code == 200
    assert len(listed.json()["risks"]) == 125


def test_duplicate_rank_and_blank_name_are_rejected():
    _level("severity", 2, "Major")
    duplicate = client.post(
        "/api/levels",
        json={"kind": "severity", "rank": 2, "name": "Also major"},
    )
    assert duplicate.status_code == 400
    assert "already used" in duplicate.json()["detail"]

    same_rank_other_kind = client.post(
        "/api/levels",
        json={"kind": "occurrence", "rank": 2, "name": "Low"},
    )
    assert same_rank_other_kind.status_code == 200

    blank = client.post(
        "/api/levels",
        json={"kind": "severity", "rank": 3, "name": "   "},
    )
    assert blank.status_code == 400
    assert "Name is required" in blank.json()["detail"]

    invalid = client.post(
        "/api/levels",
        json={"kind": "severity", "rank": 0, "name": "None"},
    )
    assert invalid.status_code == 422

    long_name = client.post(
        "/api/levels",
        json={"kind": "severity", "rank": 3, "name": "n" * 33, "description": "ok"},
    )
    assert long_name.status_code == 422

    long_description = client.post(
        "/api/levels",
        json={"kind": "severity", "rank": 3, "name": "Major", "description": "d" * 65},
    )
    assert long_description.status_code == 422

    at_limit = client.post(
        "/api/levels",
        json={"kind": "severity", "rank": 3, "name": "n" * 32, "description": "d" * 64},
    )
    assert at_limit.status_code == 200


def test_level_text_is_trimmed_and_missing_level_is_not_found():
    created = _level("detectability", 1, "  High  ", "  Very likely.  ")
    stored = next(level for level in created["levels"] if level["kind"] == "detectability")
    assert stored["name"] == "High"
    assert stored["description"] == "Very likely."

    missing = client.patch(
        "/api/levels/999",
        json={"rank": 1, "name": "High", "description": ""},
    )
    assert missing.status_code == 404
    deleted = client.delete("/api/levels/999")
    assert deleted.status_code == 404


def test_edits_keep_or_clear_the_matrix():
    client.post("/api/sample")
    client.post("/api/compute")
    state = client.get("/api/state").json()
    severity = _by_name(state["levels"], "severity", "Negligible")

    renamed = client.patch(
        f"/api/levels/{severity['id']}",
        json={"rank": 1, "name": "Trivial", "description": "Still the lowest impact."},
    )
    assert renamed.status_code == 200
    assert len(renamed.json()["risks"]) == 125
    assert _by_name(renamed.json()["levels"], "severity", "Trivial")["description"] == "Still the lowest impact."

    rescored = client.patch(
        f"/api/levels/{severity['id']}",
        json={"rank": 6, "name": "Trivial", "description": "Still the lowest impact."},
    )
    assert rescored.status_code == 200
    assert rescored.json()["criticalities"] == []
    assert rescored.json()["risks"] == []

    recomputed = client.post("/api/compute")
    assert recomputed.status_code == 200
    assert len(recomputed.json()["criticalities"]) == 25
    assert len(recomputed.json()["risks"]) == 125
    top = next(
        item
        for item in recomputed.json()["criticalities"]
        if item["severity_id"] == severity["id"] and item["score"] == 30
    )
    assert top["score"] == 6 * 5

    removed = client.delete(f"/api/levels/{severity['id']}")
    assert removed.status_code == 200
    assert removed.json()["risks"] == []
    assert all(level["id"] != severity["id"] for level in removed.json()["levels"])


def test_adding_a_level_clears_a_previous_matrix():
    _level("severity", 1, "Minor")
    _level("occurrence", 1, "Remote")
    _level("detectability", 1, "High")
    first = client.post("/api/compute")
    assert first.status_code == 200
    assert len(first.json()["risks"]) == 1
    assert first.json()["risks"][0]["score"] == 1

    second = _level("severity", 2, "Major")
    assert second["criticalities"] == []
    assert second["risks"] == []

    recomputed = client.post("/api/compute")
    assert len(recomputed.json()["criticalities"]) == 2
    assert len(recomputed.json()["risks"]) == 2


def test_compute_reports_missing_dimensions():
    _level("severity", 1, "Minor")
    response = client.post("/api/compute")
    assert response.status_code == 400
    assert "occurrence" in response.json()["detail"]
    assert "detectability" in response.json()["detail"]


def test_selected_cell_loads_records_from_the_store():
    client.post("/api/sample")
    computed = client.post("/api/compute")
    assert computed.status_code == 200
    body = computed.json()
    risk = body["risks"][0]
    detail = client.get(f"/api/risks/{risk['id']}")
    assert detail.status_code == 200
    viewed = detail.json()
    assert viewed["id"] == risk["id"]
    assert viewed["score"] == 1
    assert viewed["severity"] == {"id": 1, "rank": 1, "name": "Negligible", "description": "No noticeable effect."}
    assert viewed["occurrence"]["name"] == "Remote"
    assert viewed["detectability"]["name"] == "Almost certain"
    assert viewed["criticality_id"] == risk["criticality_id"]
    assert viewed["criticality_score"] == 1

    missing = client.get("/api/risks/9999")
    assert missing.status_code == 404

    detectability = _by_name(body["levels"], "detectability", "Almost certain")
    group = client.get("/api/score-groups", params={"score": 2, "detectability_id": detectability["id"]})
    assert group.status_code == 200
    grouped = group.json()
    assert grouped["criticality_score"] == 2
    assert grouped["risk_score"] == 2
    assert grouped["detectability"]["id"] == detectability["id"]
    assert [item["severity"]["name"] for item in grouped["records"]] == ["Negligible", "Minor"]
    assert [item["occurrence"]["name"] for item in grouped["records"]] == ["Low", "Remote"]

    empty = client.get("/api/score-groups", params={"score": 99, "detectability_id": detectability["id"]})
    assert empty.status_code == 404


def test_health_and_root():
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["service"] == "risk-matrix"
