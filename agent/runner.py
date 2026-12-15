"""Run one instruction: Ollama decides, the MCP server calls the backend."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent.client import DEFAULT_BACKEND_URL
from agent.loop import AgentResult, ollama_tools, run_loop
from agent.ollama import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL, chat

ROOT = Path(__file__).resolve().parent.parent


async def run_instruction(
    instruction: str,
    *,
    model: str | None = None,
    backend_url: str | None = None,
    ollama_url: str | None = None,
    max_steps: int = 12,
    history: list[dict[str, str]] | None = None,
) -> AgentResult:
    resolved_model = model or os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    resolved_backend = backend_url or os.environ.get("RISK_BUILDER_URL", DEFAULT_BACKEND_URL)
    resolved_ollama = ollama_url or os.environ.get("OLLAMA_URL", DEFAULT_OLLAMA_URL)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "agent.mcp_server"],
        cwd=str(ROOT),
        env={**os.environ, "RISK_BUILDER_URL": resolved_backend},
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            tools = ollama_tools(listed.tools)

            async def invoke(name: str, arguments: dict) -> str:
                result = await session.call_tool(name, arguments)
                return _tool_text(result)

            def complete(messages, tool_list):
                return chat(
                    base_url=resolved_ollama,
                    model=resolved_model,
                    messages=messages,
                    tools=tool_list,
                )

            return await run_loop(
                instruction,
                tools,
                invoke,
                complete,
                max_steps=max_steps,
                history=history,
            )


def _tool_text(result) -> str:
    parts = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    text = "\n".join(parts)
    if getattr(result, "isError", False):
        return json.dumps({"error": text or "The tool failed."})
    return text or "{}"
