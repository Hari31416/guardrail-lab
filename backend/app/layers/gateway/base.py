from __future__ import annotations

from typing import Protocol

from app.core.contracts import ChatMessage, ChatResult


class GatewayClient(Protocol):
    name: str
    version: str

    def chat(
        self, messages: list[ChatMessage], *, model: str, max_tokens: int = 256
    ) -> ChatResult: ...
