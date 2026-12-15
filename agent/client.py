"""HTTP client for the Risk Builder API."""

from __future__ import annotations

import json
from typing import Any

import httpx

DEFAULT_BACKEND_URL = "http://127.0.0.1:8001"


class BackendError(Exception):
    """The Risk Builder API refused a call or could not be reached."""

    def __init__(self, status: int, message: str) -> None:
        self.status = status
        self.message = message
        super().__init__(message)


class BackendClient:
    """Talk to the running Risk Builder service. The agent does not touch its database."""

    def __init__(
        self,
        base_url: str = DEFAULT_BACKEND_URL,
        timeout: float = 30,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout, transport=transport)

    def close(self) -> None:
        self._client.close()

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        try:
            response = self._client.request(method, path, json=payload)
        except httpx.HTTPError as exc:
            raise BackendError(
                0,
                f"Cannot reach the Risk Builder backend at {self.base_url}.",
            ) from exc
        if response.status_code >= 400:
            raise BackendError(response.status_code, _error_message(response))
        if response.status_code == 204 or not response.content:
            return None
        return response.json()


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except json.JSONDecodeError:
        text = response.text.strip()
        return text or f"The backend returned {response.status_code}."
    detail = body.get("detail", body) if isinstance(body, dict) else body
    if isinstance(detail, str):
        return detail
    return json.dumps(detail)
