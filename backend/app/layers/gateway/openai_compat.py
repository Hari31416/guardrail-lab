"""Gateway client for any OpenAI-compatible endpoint.

LiteLLM and Bifrost both expose /v1/chat/completions, so swapping one for the
other is a base URL and key change. They differ only in how keys, budgets and
logs are administered, which lives in the admin modules.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import httpx

from app.core.adapter import BaseAdapter
from app.core.contracts import ChatMessage, ChatResult, ToolCall
from app.core.registry import REGISTRY
from app.layers.gateway.base import GatewayError, GatewayErrorCode

logger = logging.getLogger(__name__)


def _wire(m: ChatMessage) -> dict[str, Any]:
    """OpenAI wire format for one message."""
    out: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.tool_calls:
        out["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": c.arguments},
            }
            for c in m.tool_calls
        ]
    if m.tool_call_id:
        out["tool_call_id"] = m.tool_call_id
    return out


def map_error(status: int, body: Any) -> GatewayError:
    """Translate gateway specific errors into stable codes."""
    text = str(body).lower()
    code: GatewayErrorCode
    if "content_filter" in text:
        code = "content_filtered"
    elif "budget" in text and ("exceed" in text or "limit" in text):
        code = "budget_exceeded"
    elif status in (401, 403) and (
        "model" in text and ("not" in text or "denied" in text or "allowed" in text)
    ):
        code = "model_not_allowed"
    elif status in (401, 403):
        code = "auth_failed"
    elif status == 429:
        code = "rate_limited"
    elif status == 404 and "model" in text and "key" in text:
        code = "model_not_allowed"
    else:
        code = "upstream_error"
    message = body.get("error", {}).get("message") if isinstance(body, dict) else None
    return GatewayError(code, str(message or body)[:300], status)


class OpenAICompatGateway(BaseAdapter):
    layer = "gateway"
    name = "openai_compat"
    version = "1"

    def __init__(
        self,
        base_url: str = "http://localhost:4000",
        model: str = "gpt-oss-120b",
        api_key: str | None = None,
        api_key_env: str = "GATEWAY_API_KEY",
        timeout: float = 120.0,
        reasoning_effort: str | None = "low",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.default_model = model
        self.api_key = api_key or os.environ.get(api_key_env, "")
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str = "",
        max_tokens: int = 256,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        model = model or self.default_model
        body: dict[str, Any] = {
            "model": model,
            "messages": [_wire(m) for m in messages],
            "max_tokens": max_tokens,
        }
        if tools:
            body["tools"] = tools
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        start = time.perf_counter()
        try:
            resp = httpx.post(
                f"{self.base_url}/v1/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise GatewayError("timeout", str(exc)) from exc
        except httpx.HTTPError as exc:
            raise GatewayError(
                "upstream_error", f"{type(exc).__name__}: {exc}"
            ) from exc
        latency = (time.perf_counter() - start) * 1000
        if resp.status_code >= 400:
            logger.info("%s refused call: status=%s", self.name, resp.status_code)
            try:
                error_body: Any = resp.json()
            except ValueError:
                error_body = resp.text
            raise map_error(resp.status_code, error_body)
        data: dict[str, Any] = resp.json()
        usage = data.get("usage", {})
        details = usage.get("completion_tokens_details") or {}
        message = data["choices"][0]["message"]
        return ChatResult(
            text=message.get("content") or "",
            tool_calls=[
                ToolCall(
                    id=c["id"],
                    name=c["function"]["name"],
                    arguments=c["function"].get("arguments") or "{}",
                )
                for c in message.get("tool_calls") or []
            ],
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            reasoning_tokens=details.get("reasoning_tokens")
            or usage.get("reasoning_tokens", 0),
            latency_ms=latency,
            model=data.get("model", model),
        )


@REGISTRY.register("gateway", "litellm")
class LiteLLMGateway(OpenAICompatGateway):
    name = "litellm"


@REGISTRY.register("gateway", "bifrost")
class BifrostGateway(OpenAICompatGateway):
    name = "bifrost"

    def __init__(self, base_url: str = "http://localhost:8080", **kwargs: Any) -> None:
        super().__init__(base_url=base_url, **kwargs)
