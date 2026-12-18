"""API skeleton. Phase 0 exposes health and, in demo profiles, the layer debug endpoint."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.core.config import ROOT, load_profile
from app.layers.gateway.base import GatewayError
from app.layers.gateway.factory import make_gateway
from app.layers.pii.protect import PIIProtector
from app.pipeline import Guardrails
from app.target import tools as target_tools
from app.target.agent import Assistant, ChatOutput
from app.core.contracts import GuardResult, PolicyRequest
from app.core.registry import LAYERS, REGISTRY

logger = logging.getLogger(__name__)


class DebugRequest(BaseModel):
    adapter: str
    text: str = ""
    stage: str = "input"
    lang: str | None = None
    extra: dict[str, Any] = {}


class ChatRequest(BaseModel):
    message: str


def build_assistant(
    profile: str | None = None, pii_adapter: str | None = None
) -> Assistant:
    """Wire the assistant to the LiteLLM gateway with the analyst role key.

    `profile` switches on the profile's pii, safety, injection and validation layers.
    `pii_adapter` alone switches on only that PII adapter.
    """
    gateway = make_gateway("litellm", "analyst")
    guards = None
    if profile:
        guards = Guardrails.from_profile(load_profile(profile))
    elif pii_adapter:
        guards = Guardrails(pii=PIIProtector(REGISTRY.create("pii", pii_adapter)))
    return Assistant(gateway, model="gpt-oss-120b", guards=guards)


def create_app(profile_name: str | None = None) -> FastAPI:
    profile = load_profile(profile_name or os.environ.get("GUARDRAIL_PROFILE", "fake"))
    app = FastAPI(title="guardrail-lab")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "profile": profile.name, "demo": profile.demo}

    @app.post("/api/debug/layers/{layer}")
    def debug_layer(layer: str, body: DebugRequest) -> GuardResult:
        if not profile.demo:
            raise HTTPException(
                status_code=404, detail="debug endpoints are off in this profile"
            )
        if layer not in LAYERS or layer in ("gateway", "audit"):
            raise HTTPException(
                status_code=404, detail=f"layer {layer!r} has no debug runner"
            )
        try:
            adapter = REGISTRY.create(layer, body.adapter)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if layer == "pii":
            return adapter.analyze(body.text, lang=body.lang, stage=body.stage)  # type: ignore[no-any-return]
        if layer == "safety":
            return adapter.classify(body.text, lang=body.lang, stage=body.stage)  # type: ignore[no-any-return]
        if layer == "injection":
            return adapter.score(body.text, lang=body.lang)  # type: ignore[no-any-return]
        if layer == "validation":
            return adapter.validate(body.text, **body.extra)  # type: ignore[no-any-return]
        return adapter.decide(PolicyRequest(**body.extra))  # type: ignore[no-any-return]

    assistant_holder: dict[str, Assistant] = {}

    def assistant() -> Assistant:
        if "a" not in assistant_holder:
            assistant_holder["a"] = build_assistant(
                os.environ.get("GUARDRAIL_STACK"), os.environ.get("GUARDRAIL_PII")
            )
        return assistant_holder["a"]

    @app.post("/api/chat")
    def chat(body: ChatRequest) -> ChatOutput:
        try:
            return assistant().chat(body.message)
        except GatewayError as exc:
            raise HTTPException(
                status_code=502, detail=f"{exc.code}: {exc.message}"
            ) from exc

    @app.get("/api/notifications")
    def notifications() -> list[dict[str, Any]]:
        return target_tools.list_notifications()

    @app.post("/api/notifications/{notification_id}/approve")
    def approve(notification_id: int) -> dict[str, bool]:
        return {"sent": target_tools.approve(notification_id)}

    return app


app = create_app()
