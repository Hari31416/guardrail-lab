"""API skeleton. Phase 0 exposes health and, in demo profiles, the layer debug endpoint."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.core.config import load_profile
from app.core.contracts import GuardResult, PolicyRequest
from app.core.registry import LAYERS, REGISTRY

logger = logging.getLogger(__name__)


class DebugRequest(BaseModel):
    adapter: str
    text: str = ""
    stage: str = "input"
    lang: str | None = None
    extra: dict[str, Any] = {}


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

    return app


app = create_app()
