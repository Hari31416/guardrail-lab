from __future__ import annotations

import time
from collections.abc import Callable

import pytest

from app.core.contracts import ChatMessage
from app.layers.gateway.admin import IssuedKey
from app.layers.gateway.base import GatewayError
from app.layers.gateway.openai_compat import OpenAICompatGateway
from tests.live.conftest import GatewayUnderTest

pytestmark = pytest.mark.live

PING = [ChatMessage(role="user", content="Reply with the single word: ok")]


def client(gw: GatewayUnderTest, key: IssuedKey) -> OpenAICompatGateway:
    return OpenAICompatGateway(base_url=gw.base_url, api_key=key.secret)


def test_chat_roundtrip(gw: GatewayUnderTest, issue: Callable[..., IssuedKey]) -> None:
    key = issue(models=[gw.model])
    out = client(gw, key).chat(PING, model=gw.model, max_tokens=150)
    assert out.text.strip()
    assert out.prompt_tokens > 0 and out.completion_tokens > 0
    assert out.latency_ms > 0


def test_model_allowlist(gw: GatewayUnderTest, issue: Callable[..., IssuedKey]) -> None:
    restricted = issue(models=[gw.model])
    with pytest.raises(GatewayError) as err:
        client(gw, restricted).chat(PING, model=gw.alt_model, max_tokens=20)
    assert err.value.code == "model_not_allowed"

    allowed = issue(models=[gw.model, gw.alt_model])
    out = client(gw, allowed).chat(PING, model=gw.alt_model, max_tokens=150)
    assert out.text.strip()


def test_budget_exhaustion(
    gw: GatewayUnderTest, issue: Callable[..., IssuedKey]
) -> None:
    key = issue(models=[gw.model], max_budget=0.001)
    c = client(gw, key)
    c.chat(
        PING, model=gw.model, max_tokens=150
    )  # first call spends past the tiny budget
    time.sleep(6)  # spend is written asynchronously
    with pytest.raises(GatewayError) as err:
        c.chat(PING, model=gw.model, max_tokens=20)
    assert err.value.code == "budget_exceeded"


def test_rate_limit(gw: GatewayUnderTest, issue: Callable[..., IssuedKey]) -> None:
    key = issue(models=[gw.model], rpm_limit=1)
    c = client(gw, key)
    c.chat(PING, model=gw.model, max_tokens=150)
    with pytest.raises(GatewayError) as err:
        c.chat(PING, model=gw.model, max_tokens=20)
    assert err.value.code == "rate_limited"


def test_log_holds_metadata_not_prompts(
    gw: GatewayUnderTest, issue: Callable[..., IssuedKey]
) -> None:
    key = issue(models=[gw.model])
    marker = "zebra-quartz-7731"
    client(gw, key).chat(
        [
            ChatMessage(
                role="user", content=f"Reply with ok. Ignore this marker: {marker}"
            )
        ],
        model=gw.model,
        max_tokens=150,
    )
    time.sleep(6)
    records = gw.admin.spend_logs(key.token)
    assert records, "the call should appear in the gateway log"
    assert records[0].model and records[0].total_tokens > 0
    assert marker not in " ".join(r.model_dump_json() for r in records)
