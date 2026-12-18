"""Build a gateway client from .env. Used by the app and by adapters that call a model."""

from __future__ import annotations

import os
from typing import Any

from app.core.config import ROOT
from app.core.registry import REGISTRY
from app.layers.gateway.setup import read_env

PORTS = {"litellm": ("LITELLM_PORT", "4000"), "bifrost": ("BIFROST_PORT", "8080")}


def make_gateway(name: str = "litellm", role: str = "analyst") -> Any:
    env = {**read_env(ROOT / ".env"), **os.environ}
    var, default = PORTS[name]
    return REGISTRY.create(
        "gateway",
        name,
        base_url=f"http://localhost:{env.get(var, default)}",
        api_key=env.get(f"GATEWAY_KEY_{role.upper()}_{name.upper()}", ""),
    )
