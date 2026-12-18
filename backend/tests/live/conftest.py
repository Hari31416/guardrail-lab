"""Live gateway tests. They call a running gateway and the managed model, in tiny volume.

Run with:  uv run pytest -m live
Each test uses at most one or two short calls, so the whole suite spends a few hundred tokens.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import httpx
import pytest

from app.core.config import ROOT
from app.layers.gateway.admin import GatewayAdmin, IssuedKey
from app.layers.gateway.bifrost_admin import BifrostAdmin
from app.layers.gateway.litellm_admin import LiteLLMAdmin
from app.layers.gateway.setup import read_env

ENV = read_env(ROOT / ".env")


@dataclass
class GatewayUnderTest:
    name: str
    base_url: str
    admin: GatewayAdmin
    health: str
    model: str = "gpt-oss-120b"
    alt_model: str = "gpt-oss-120b-priority"


def _litellm() -> GatewayUnderTest:
    base = f"http://localhost:{ENV.get('LITELLM_PORT', '4000')}"
    return GatewayUnderTest(
        "litellm",
        base,
        LiteLLMAdmin(base, ENV.get("LITELLM_MASTER_KEY", "")),
        "/health/liveliness",
    )


def _bifrost() -> GatewayUnderTest:
    base = f"http://localhost:{ENV.get('BIFROST_PORT', '8080')}"
    return GatewayUnderTest(
        "bifrost",
        base,
        BifrostAdmin(
            base,
            ENV.get("BIFROST_ADMIN_USER", ""),
            ENV.get("BIFROST_ADMIN_PASSWORD", ""),
        ),
        "/health",
        model="azure-oss/gpt-oss-120b",
        alt_model="azure-priority/gpt-oss-120b",
    )


FACTORIES: dict[str, Callable[[], GatewayUnderTest]] = {
    "litellm": _litellm,
    "bifrost": _bifrost,
}


def _factories() -> list[str]:
    return list(FACTORIES)


@pytest.fixture(params=_factories(), ids=lambda n: n)
def gw(request: pytest.FixtureRequest) -> GatewayUnderTest:
    g = FACTORIES[request.param]()
    try:
        ok = httpx.get(g.base_url + g.health, timeout=3).status_code == 200
    except httpx.HTTPError:
        ok = False
    if not ok:
        pytest.skip(f"{g.name} is not running at {g.base_url}")
    return g


@pytest.fixture
def issue(gw: GatewayUnderTest) -> Iterator[Callable[..., IssuedKey]]:
    made: list[str] = []

    def _issue(**kwargs: object) -> IssuedKey:
        alias = f"test-{uuid.uuid4().hex[:8]}"
        made.append(alias)
        return gw.admin.generate_key(alias=alias, **kwargs)  # type: ignore[arg-type]

    yield _issue
    for alias in made:
        gw.admin.delete_key(alias)
