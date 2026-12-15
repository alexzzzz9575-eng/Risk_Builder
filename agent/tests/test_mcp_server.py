import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

EXPECTED = {
    "assign_risk_matrix",
    "compute_matrix",
    "create_assessment",
    "create_sod_level",
    "list_assessments",
    "list_saved_matrices",
    "list_working_matrix",
    "save_matrix",
}


def test_mcp_server_exposes_the_backend_tools():
    async def listed():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "agent.mcp_server"],
            cwd=ROOT,
            env=os.environ.copy(),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                return {tool.name for tool in result.tools}

    assert asyncio.run(listed()) == EXPECTED
