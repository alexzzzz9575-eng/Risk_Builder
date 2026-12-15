"""Turn an Ollama reply into backend tool calls, then give the results back."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

SYSTEM_PROMPT = """You operate the live Risk Builder service through tools. Carry out the user's request, then stop.

Severity, occurrence, and detectability are the SOD dimensions. A level has a whole-number rank from 1 to 100, unique within its dimension. Higher ranks mean worse impact, more frequent occurrence, or harder detection.

Use the tools in this order when the user asks for a new matrix and assessment:
1. create_sod_level for every level. A 3x3 matrix is three severity levels, three occurrence levels, and three detectability levels. When the user names ranks, use that same name at that rank on every dimension.
2. compute_matrix only after every level exists. Adding a level clears a previous computation.
3. save_matrix with the name the user asked for. This writes the matrix to the database. Risk Matrices, Risk Assessments, and Risk Builder only show a matrix after this succeeds. Do not stop until save_matrix returns an id.
4. create_assessment with the description the user asked for.
5. assign_risk_matrix with the assessment id and the saved matrix id. Risk Builder uses the levels from that assigned matrix.

Do not invent ids or a matrix object. save_matrix, create_assessment, list_saved_matrices, and list_assessments return them.
When native tool calls are unavailable, reply with one JSON object and nothing else: {"tool": "<name>", "arguments": {}}.
After the work succeeds, summarize what was created, including ids and names.
"""

Invoke = Callable[[str, dict[str, Any]], Awaitable[str]]
Chat = Callable[[list[dict[str, Any]], list[dict[str, Any]]], dict[str, Any]]

_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass
class AgentResult:
    reply: str
    steps: list[dict[str, Any]] = field(default_factory=list)


def ollama_tools(mcp_tools: list[Any]) -> list[dict[str, Any]]:
    """Convert MCP tool definitions into the tool list Ollama expects."""
    converted = []
    for tool in mcp_tools:
        name = tool.name if hasattr(tool, "name") else tool["name"]
        description = tool.description if hasattr(tool, "description") else tool.get("description", "")
        parameters = tool.inputSchema if hasattr(tool, "inputSchema") else tool.get("parameters", {})
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description or "",
                    "parameters": parameters or {"type": "object", "properties": {}},
                },
            }
        )
    return converted


def tool_calls_from_message(message: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Native Ollama tool calls, or a single JSON instruction in the reply text."""
    native = []
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        name = function.get("name")
        if not name:
            continue
        native.append((str(name), _arguments(function.get("arguments"))))
    if native:
        return native
    return [(item["tool"], item["arguments"]) for item in _instructions(message.get("content") or "")]


async def run_loop(
    instruction: str,
    tools: list[dict[str, Any]],
    invoke: Invoke,
    chat: Chat,
    max_steps: int = 12,
    history: list[dict[str, str]] | None = None,
) -> AgentResult:
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in history or []:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": instruction})
    steps: list[dict[str, Any]] = []
    for _ in range(max_steps):
        message = chat(messages, tools)
        calls = tool_calls_from_message(message)
        messages.append(message)
        if not calls:
            return AgentResult(reply=(message.get("content") or "").strip(), steps=steps)
        for name, arguments in calls:
            result = await invoke(name, arguments)
            steps.append({"tool": name, "arguments": arguments, "result": result})
            messages.append({"role": "tool", "tool_name": name, "content": result})
    finished = "Stopped after the maximum number of backend calls."
    if steps:
        finished = f"{finished} Last result: {steps[-1]['result']}"
    return AgentResult(reply=finished, steps=steps)


def _arguments(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def _instructions(content: str) -> list[dict[str, Any]]:
    candidates = _FENCE.findall(content)
    stripped = content.strip()
    if not candidates and stripped.startswith("{") and stripped.endswith("}"):
        candidates = [stripped]
    found = []
    for raw in candidates:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if (
            isinstance(payload, dict)
            and isinstance(payload.get("tool"), str)
            and isinstance(payload.get("arguments"), dict)
        ):
            found.append(payload)
    return found
