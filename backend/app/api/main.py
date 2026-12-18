"""API skeleton. Phase 0 exposes health and, in demo profiles, the layer debug endpoint."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from app.core.config import ROOT, load_profile
from app.layers.gateway.base import GatewayError
from app.layers.gateway.factory import make_gateway
from app.layers.pii.protect import PIIProtector
from app.pipeline import Guardrails
from app.target import tools as target_tools
from app.target.agent import Assistant, ChatOutput
from app.core.contracts import GuardResult, PolicyRequest, Verdict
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
    profile: str | None = None,
    pii_adapter: str | None = None,
    layers: set[str] | None = None,
) -> Assistant:
    """Wire the assistant to the LiteLLM gateway with the analyst role key.

    `profile` switches on the profile's pii, safety, injection and validation layers.
    `pii_adapter` alone switches on only that PII adapter.
    """
    gateway = make_gateway("litellm", "analyst")
    guards = None
    if profile:
        guards = Guardrails.from_profile(load_profile(profile), layers=layers)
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
    def approve(
        notification_id: int,
        x_role: str = Header(default=""),
        x_user: str = Header(default=""),
    ) -> dict[str, bool]:
        # The headers stand in for sign in, which this lab does not have. Do not
        # treat them as proof of identity. The policy still decides what a role may do.
        if not x_user:
            raise HTTPException(status_code=400, detail="X-User is required")
        policy = REGISTRY.create("policy", os.environ.get("GUARDRAIL_POLICY", "casbin"))
        res = policy.decide(
            PolicyRequest(role=x_role, tool="approve_notification", purpose="support")
        )
        if res.verdict != Verdict.ALLOW:
            raise HTTPException(status_code=403, detail=", ".join(res.reasons))
        return {"sent": target_tools.approve(notification_id, f"{x_role}:{x_user}")}

    return app


app = create_app()
