from __future__ import annotations

from typing import Literal, Protocol

from app.core.contracts import ChatMessage, ChatResult

GatewayErrorCode = Literal[
    "model_not_allowed",
    "budget_exceeded",
    "rate_limited",
    "auth_failed",
    "timeout",
    "upstream_error",
]


class GatewayError(Exception):
    """A gateway refused or failed a call. `code` is stable across gateways."""

    def __init__(
        self, code: GatewayErrorCode, message: str, status: int | None = None
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status


class GatewayClient(Protocol):
    name: str
    version: str

    def chat(
        self, messages: list[ChatMessage], *, model: str, max_tokens: int = 256
    ) -> ChatResult: ...
