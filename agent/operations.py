"""Backend actions the agent is allowed to perform.

Each function returns a small dict. Computed matrices can be large, so the model
sees counts and the level that changed rather than every cell.
"""

from __future__ import annotations

import uuid
from typing import Any

from agent.client import BackendClient, BackendError

KINDS = ("severity", "occurrence", "detectability")
_COMPUTE_FIRST = "Compute the matrix before saving."


def _uuid(value: str, label: str) -> str:
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        raise BackendError(400, f"{label} must be an id returned by the tools.") from None


def _guard(work):
    try:
        return work()
    except BackendError as exc:
        return {"error": exc.message, "status": exc.status}


def _levels(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": level["id"],
            "kind": level["kind"],
            "rank": level["rank"],
            "name": level["name"],
            "description": level["description"],
        }
        for level in state.get("levels", [])
    ]


def list_working_matrix(client: BackendClient) -> dict[str, Any]:
    """Levels on the working matrix, and whether it has been computed."""

    def work():
        state = client.request("GET", "/api/state")
        levels = _levels(state)
        present = {level["kind"] for level in levels}
        return {
            "levels": levels,
            "missing_dimensions": [kind for kind in KINDS if kind not in present],
            "criticality_count": len(state.get("criticalities", [])),
            "risk_count": len(state.get("risks", [])),
            "computed": bool(state.get("risks")),
        }

    return _guard(work)


def create_sod_level(
    client: BackendClient,
    kind: str,
    rank: int,
    name: str,
    description: str = "",
) -> dict[str, Any]:
    """Add one severity, occurrence, or detectability level."""

    def work():
        normalized = kind.strip().lower()
        if normalized not in KINDS:
            raise BackendError(400, "kind must be severity, occurrence, or detectability.")
        state = client.request(
            "POST",
            "/api/levels",
            {
                "kind": normalized,
                "rank": rank,
                "name": name,
                "description": description or "",
            },
        )
        matches = [
            level
            for level in state.get("levels", [])
            if level["kind"] == normalized and level["rank"] == rank
        ]
        created = max(matches, key=lambda level: level["id"]) if matches else None
        return {
            "created": _levels({"levels": [created]})[0] if created else None,
            "level_count": len(state.get("levels", [])),
            "computed": bool(state.get("risks")),
            "note": "Adding a level clears computed records. Compute the matrix again before saving.",
        }

    return _guard(work)


def compute_matrix(client: BackendClient) -> dict[str, Any]:
    """Build every criticality and risk from the current SOD levels."""

    def work():
        state = client.request("POST", "/api/compute")
        return {
            "criticality_count": len(state.get("criticalities", [])),
            "risk_count": len(state.get("risks", [])),
            "note": "Computed in memory only. Call save_matrix so the other pages can use it.",
        }

    return _guard(work)


def save_matrix(client: BackendClient, name: str) -> dict[str, Any]:
    """Store the working matrix under a name. The same name replaces that matrix.

    The other pages read this database row. If the matrix has levels but has not
    been computed yet, compute it and then save.
    """

    def work():
        try:
            saved = client.request("POST", "/api/matrices", {"name": name})
        except BackendError as exc:
            if exc.status != 400 or _COMPUTE_FIRST not in exc.message:
                raise
            client.request("POST", "/api/compute")
            saved = client.request("POST", "/api/matrices", {"name": name})
        return {
            "id": str(saved["id"]),
            "name": saved["name"],
            "cell_count": saved["cell_count"],
        }

    return _guard(work)


def list_saved_matrices(client: BackendClient) -> dict[str, Any]:
    """Saved matrices and the ids needed to assign one."""

    def work():
        rows = client.request("GET", "/api/matrices")
        return {"matrices": [{"id": row["id"], "name": row["name"]} for row in rows]}

    return _guard(work)


def create_assessment(client: BackendClient, description: str = "") -> dict[str, Any]:
    """Create a risk assessment. Link a matrix afterwards with assign_risk_matrix."""

    def work():
        created = client.request("POST", "/api/assessments", {"description": description or ""})
        return {
            "id": created["id"],
            "description": created["description"],
            "risk_matrix_id": created["risk_matrix_id"],
        }

    return _guard(work)


def list_assessments(client: BackendClient) -> dict[str, Any]:
    """Assessments and any matrix already assigned to each one."""

    def work():
        rows = client.request("GET", "/api/assessments")
        return {
            "assessments": [
                {
                    "id": row["id"],
                    "description": row["description"],
                    "risk_matrix_id": row["risk_matrix_id"],
                }
                for row in rows
            ]
        }

    return _guard(work)


def assign_risk_matrix(
    client: BackendClient,
    assessment_id: str,
    risk_matrix_id: str,
) -> dict[str, Any]:
    """Point an assessment at a saved matrix. Both ids come from the list or create tools."""

    def work():
        assessment = _uuid(assessment_id, "assessment_id")
        matrix = _uuid(risk_matrix_id, "risk_matrix_id")
        updated = client.request(
            "PATCH",
            f"/api/assessments/{assessment}",
            {"risk_matrix_id": matrix},
        )
        return {
            "id": updated["id"],
            "description": updated["description"],
            "risk_matrix_id": updated["risk_matrix_id"],
        }

    return _guard(work)
