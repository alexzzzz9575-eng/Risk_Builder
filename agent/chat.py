"""Chat page for commanding the local Risk Builder agent."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from agent.client import DEFAULT_BACKEND_URL
from agent.loop import AgentResult
from agent.ollama import DEFAULT_OLLAMA_MODEL, OllamaError
from agent.runner import run_instruction

CHAT_PORT = 5176
MESSAGE_MAX = 4000
HISTORY_MAX = 12
STATIC = Path(__file__).resolve().parent / "static"

Runner = Callable[..., Awaitable[AgentResult]]


def create_app(run: Runner | None = None) -> Starlette:
    runner = run or run_instruction
    lock = asyncio.Lock()

    async def index(_request: Request) -> FileResponse:
        return FileResponse(STATIC / "index.html")

    async def styles(_request: Request) -> FileResponse:
        return FileResponse(STATIC / "chat.css", media_type="text/css")

    async def status(_request: Request) -> JSONResponse:
        return JSONResponse(
            {
                "model": os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
                "backend": os.environ.get("RISK_BUILDER_URL", DEFAULT_BACKEND_URL),
            }
        )

    async def chat(request: Request) -> JSONResponse:
        if lock.locked():
            return JSONResponse(
                {"detail": "The agent is already working on an instruction."},
                status_code=409,
            )
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"detail": "Send a JSON message."}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"detail": "Send a JSON message."}, status_code=400)
        message = body.get("message")
        if not isinstance(message, str) or not message.strip():
            return JSONResponse({"detail": "Write an instruction first."}, status_code=400)
        message = message.strip()
        if len(message) > MESSAGE_MAX:
            return JSONResponse({"detail": "That instruction is too long."}, status_code=400)

        async with lock:
            try:
                result = await runner(message, history=_history(body.get("history")))
            except OllamaError as exc:
                return JSONResponse({"detail": str(exc)}, status_code=503)
            except Exception:
                return JSONResponse(
                    {"detail": "The agent could not finish that instruction."},
                    status_code=500,
                )
        return JSONResponse({"reply": result.reply, "steps": result.steps})

    return Starlette(
        routes=[
            Route("/", index),
            Route("/chat.css", styles),
            Route("/api/status", status),
            Route("/api/chat", chat, methods=["POST"]),
        ]
    )


def _history(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    turns: list[dict[str, str]] = []
    for item in value[-HISTORY_MAX:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            continue
        cleaned = content.strip()
        if cleaned:
            turns.append({"role": role, "content": cleaned[:MESSAGE_MAX]})
    return turns


def serve(port: int = CHAT_PORT) -> None:
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="info")
