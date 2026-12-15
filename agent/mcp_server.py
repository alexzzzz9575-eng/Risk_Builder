"""MCP server whose tools perform Risk Builder backend actions.

Run with `python -m agent.mcp_server`. The process speaks MCP on stdin and stdout.
"""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from agent.client import DEFAULT_BACKEND_URL, BackendClient
from agent.operations import (
    assign_risk_matrix,
    compute_matrix,
    create_assessment,
    create_sod_level,
    list_assessments,
    list_saved_matrices,
    list_working_matrix,
    save_matrix,
)

mcp = FastMCP("risk-builder-agent")


def _call(work):
    client = BackendClient(os.environ.get("RISK_BUILDER_URL", DEFAULT_BACKEND_URL))
    try:
        return work(client)
    finally:
        client.close()


@mcp.tool(name="list_working_matrix")
def list_working_matrix_tool() -> dict:
    """List SOD levels on the working matrix and whether it has been computed.

    missing_dimensions names any of severity, occurrence, or detectability that still has no level.
    """
    return _call(list_working_matrix)


@mcp.tool(name="create_sod_level")
def create_sod_level_tool(kind: str, rank: int, name: str, description: str = "") -> dict:
    """Create one severity, occurrence, or detectability level on the working matrix.

    kind is severity, occurrence, or detectability.
    rank is a whole number from 1 to 100 and must be unique within that dimension.
    A higher rank means worse impact, more frequent occurrence, or harder detection.
    """
    return _call(lambda client: create_sod_level(client, kind, rank, name, description))


@mcp.tool(name="compute_matrix")
def compute_matrix_tool() -> dict:
    """Compute criticality and risk for every SOD combination on the working matrix.

    Each dimension needs at least one level. Compute again after any level change, then save.
    """
    return _call(compute_matrix)


@mcp.tool(name="save_matrix")
def save_matrix_tool(name: str) -> dict:
    """Save the working matrix under this name so the other pages can use it.

    Levels must already exist. If they have not been computed yet, this computes them and then stores the matrix.
    Saving a name that already exists replaces that matrix and keeps its id.
    The returned id is what assign_risk_matrix expects.
    """
    return _call(lambda client: save_matrix(client, name))


@mcp.tool(name="list_saved_matrices")
def list_saved_matrices_tool() -> dict:
    """List saved risk matrices by id and name."""
    return _call(list_saved_matrices)


@mcp.tool(name="create_assessment")
def create_assessment_tool(description: str = "") -> dict:
    """Create a risk assessment. Assign a matrix separately with assign_risk_matrix."""
    return _call(lambda client: create_assessment(client, description))


@mcp.tool(name="list_assessments")
def list_assessments_tool() -> dict:
    """List risk assessments, including the matrix id assigned to each one."""
    return _call(list_assessments)


@mcp.tool(name="assign_risk_matrix")
def assign_risk_matrix_tool(assessment_id: str, risk_matrix_id: str) -> dict:
    """Assign a saved risk matrix to an assessment.

    assessment_id comes from create_assessment or list_assessments.
    risk_matrix_id comes from save_matrix or list_saved_matrices.
    """
    return _call(lambda client: assign_risk_matrix(client, assessment_id, risk_matrix_id))


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
