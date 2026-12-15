"""Chat completion against a local Ollama server."""

from __future__ import annotations

from typing import Any

import httpx

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "llama3.2"


class OllamaError(Exception):
    """Ollama could not be reached, or it rejected the chat request."""


def chat(
    *,
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    timeout: float = 180,
) -> dict[str, Any]:
    """Return the assistant message. Tool calls, when present, are on that message."""
    try:
        response = httpx.post(
            f"{base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "messages": messages,
                "tools": tools,
                "stream": False,
            },
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise OllamaError(f"Cannot reach Ollama at {base_url}.") from exc
    if response.status_code >= 400:
        detail = response.text.strip() or f"Ollama returned {response.status_code}."
        raise OllamaError(detail)
    message = response.json().get("message")
    if not isinstance(message, dict):
        raise OllamaError("Ollama returned a chat response without a message.")
    return message
