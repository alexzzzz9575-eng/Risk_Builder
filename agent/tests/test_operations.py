import json

import httpx

from agent.client import BackendClient
from agent.operations import (
    assign_risk_matrix,
    compute_matrix,
    create_assessment,
    create_sod_level,
    list_working_matrix,
    save_matrix,
)


def _client(handler) -> BackendClient:
    return BackendClient("http://risk.test", transport=httpx.MockTransport(handler))


def test_create_sod_level_returns_the_new_level_and_clears_computation():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/levels"
        body = json.loads(request.content)
        assert body == {
            "kind": "severity",
            "rank": 2,
            "name": "Major",
            "description": "Serious harm",
        }
        return httpx.Response(
            200,
            json={
                "levels": [
                    {"id": 1, "kind": "severity", "rank": 1, "name": "Minor", "description": ""},
                    {"id": 4, "kind": "severity", "rank": 2, "name": "Major", "description": "Serious harm"},
                ],
                "criticalities": [],
                "risks": [],
            },
        )

    created = create_sod_level(_client(handler), " Severity ", 2, "Major", "Serious harm")
    assert created["created"] == {
        "id": 4,
        "kind": "severity",
        "rank": 2,
        "name": "Major",
        "description": "Serious harm",
    }
    assert created["computed"] is False
    assert created["level_count"] == 2


def test_unknown_dimension_is_rejected_without_calling_the_backend():
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("The backend should not be called.")

    result = create_sod_level(_client(handler), "impact", 1, "Minor")
    assert result["status"] == 400
    assert "severity" in result["error"]


def test_list_working_matrix_names_missing_dimensions():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/state"
        return httpx.Response(
            200,
            json={
                "levels": [{"id": 1, "kind": "severity", "rank": 1, "name": "Minor", "description": ""}],
                "criticalities": [],
                "risks": [],
            },
        )

    listed = list_working_matrix(_client(handler))
    assert listed["missing_dimensions"] == ["occurrence", "detectability"]
    assert listed["computed"] is False


def test_compute_and_save_report_counts_and_the_saved_id():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/compute":
            return httpx.Response(
                200,
                json={
                    "levels": [],
                    "criticalities": [{"id": 1}, {"id": 2}],
                    "risks": [{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}],
                },
            )
        assert request.url.path == "/api/matrices"
        assert json.loads(request.content) == {"name": "Line trial"}
        return httpx.Response(
            201,
            json={"id": "matrix-1", "name": "Line trial", "cell_count": 4},
        )

    computed = compute_matrix(_client(handler))
    assert computed == {
        "criticality_count": 2,
        "risk_count": 4,
        "note": "Computed in memory only. Call save_matrix so the other pages can use it.",
    }
    saved = save_matrix(_client(handler), "Line trial")
    assert saved == {"id": "matrix-1", "name": "Line trial", "cell_count": 4}


def test_create_assessment_and_assign_its_matrix():
    assessment_id = "ba080a99-65a5-47c6-877e-d4eb140cf096"
    matrix_id = "4f401e8e-ac35-412a-b8b1-6db7058816f1"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.url.path == "/api/assessments"
            assert json.loads(request.content) == {"description": "Packaging line jam"}
            return httpx.Response(
                201,
                json={"id": assessment_id, "description": "Packaging line jam", "risk_matrix_id": None},
            )
        assert request.method == "PATCH"
        assert request.url.path == f"/api/assessments/{assessment_id}"
        assert json.loads(request.content) == {"risk_matrix_id": matrix_id}
        return httpx.Response(
            200,
            json={
                "id": assessment_id,
                "description": "Packaging line jam",
                "risk_matrix_id": matrix_id,
            },
        )

    created = create_assessment(_client(handler), "Packaging line jam")
    assert created["risk_matrix_id"] is None
    assigned = assign_risk_matrix(_client(handler), assessment_id, matrix_id)
    assert assigned["risk_matrix_id"] == matrix_id


def test_assign_rejects_an_id_that_did_not_come_from_the_tools():
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("The backend should not be called.")

    result = assign_risk_matrix(_client(handler), "not-an-id", "matrix-1")
    assert result["status"] == 400
    assert "assessment_id" in result["error"]


def test_save_computes_before_writing_when_the_matrix_is_not_computed():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path == "/api/matrices" and calls.count("POST /api/matrices") == 1:
            return httpx.Response(400, json={"detail": "Compute the matrix before saving."})
        if request.url.path == "/api/compute":
            return httpx.Response(
                200,
                json={"levels": [], "criticalities": [{"id": 1}], "risks": [{"id": 1}, {"id": 2}, {"id": 3}]},
            )
        assert json.loads(request.content) == {"name": "Tester"}
        return httpx.Response(
            201,
            json={
                "id": "11111111-1111-1111-1111-111111111111",
                "name": "Tester",
                "cell_count": 9,
            },
        )

    saved = save_matrix(_client(handler), "Tester")
    assert calls == ["POST /api/matrices", "POST /api/compute", "POST /api/matrices"]
    assert saved == {
        "id": "11111111-1111-1111-1111-111111111111",
        "name": "Tester",
        "cell_count": 9,
    }


def test_save_reports_a_compute_failure_without_writing():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/api/matrices":
            return httpx.Response(400, json={"detail": "Compute the matrix before saving."})
        return httpx.Response(400, json={"detail": "Add a level for severity, occurrence, detectability before computing."})

    result = save_matrix(_client(handler), "Empty")
    assert calls == ["/api/matrices", "/api/compute"]
    assert result["status"] == 400
    assert "severity" in result["error"]


def test_backend_error_is_returned_to_the_model():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/matrices"
        return httpx.Response(400, json={"detail": "Name is required."})

    result = save_matrix(_client(handler), " ")
    assert result == {"error": "Name is required.", "status": 400}
