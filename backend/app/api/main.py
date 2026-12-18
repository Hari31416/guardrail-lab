"""API skeleton. Phase 0 exposes health and, in demo profiles, the layer debug endpoint."""

from __future__ import annotations

import logging
import os
import threading
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from app.core.config import ROOT, load_profile
from app.layers.gateway.base import GatewayError
from app.layers.gateway.factory import make_gateway
from app.layers.pii.protect import PIIProtector
from app.governance.erasure import NoSuchSubject, erase
from app.layers.audit.trail import AuditError, AuditTrail
from app.layers import load_builtin
from app.pipeline import Guardrails
from app.target.ingest import NotScannable, chunk_text, ingest, scan_chunks
from app.target import tools as target_tools
from app.target.agent import Assistant, ChatOutput
from app.core.contracts import GuardResult, PolicyRequest, Verdict
from app.core.registry import LAYERS, REGISTRY, parse_spec

logger = logging.getLogger(__name__)


class DebugRequest(BaseModel):
    adapter: str
    text: str = ""
    stage: str = "input"
    lang: str | None = None
    extra: dict[str, Any] = {}


# Adapters that come in more than one variant. The inspector lists each variant as its
# own entry, written as a spec the debug route understands.
VARIANTS: dict[tuple[str, str], list[str]] = {
    ("safety", "qwen3guard"): ["size=0.6b", "size=4b"],
    ("injection", "qwen3guard_jailbreak"): ["size=0.6b", "size=4b"],
    ("validation", "nemo_guardrails"): ["self_check=true", "self_check=false"],
}


def inspector_entries(layer: str) -> list[str]:
    out: list[str] = []
    for name in sorted(REGISTRY.names(layer)):
        variants = VARIANTS.get((layer, name))
        out += [f"{name}:{v}" for v in variants] if variants else [name]
    return out


class DocumentRequest(BaseModel):
    title: str
    text: str
    lang: str = "en"


class IngestScanRequest(BaseModel):
    text: str
    adapter: str


class ChatRequest(BaseModel):
    message: str
    subject_id: int | None = None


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
    trail = None
    if profile:
        prof = load_profile(profile)
        guards = Guardrails.from_profile(prof, layers=layers)
        if layers is None or "audit" in layers:
            trail = AuditTrail(
                [REGISTRY.create("audit", s.adapter, **s.settings) for s in prof.audit]
            )
    elif pii_adapter:
        guards = Guardrails(pii=PIIProtector(REGISTRY.create("pii", pii_adapter)))
    return Assistant(gateway, model="gpt-oss-120b", guards=guards, audit=trail)


def create_app(profile_name: str | None = None) -> FastAPI:
    load_builtin()
    profile = load_profile(profile_name or os.environ.get("GUARDRAIL_PROFILE", "fake"))
    app = FastAPI(title="guardrail-lab")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "profile": profile.name, "demo": profile.demo}

    @app.get("/api/debug/layers")
    def debug_layer_list() -> dict[str, list[str]]:
        """Adapter names per layer that the inspector can run."""
        if not profile.demo:
            raise HTTPException(
                status_code=404, detail="debug endpoints are off in this profile"
            )
        return {
            layer: inspector_entries(layer)
            for layer in LAYERS
            if layer not in ("gateway", "audit")
        }

    @app.post("/api/debug/ingest-scan")
    def ingest_scan(body: IngestScanRequest) -> dict[str, Any]:
        """Dry run of the ingestion scan. Chunks the text and scores each chunk with one
        injection adapter. Nothing is stored and nothing is embedded."""
        if not profile.demo:
            raise HTTPException(
                status_code=404, detail="debug endpoints are off in this profile"
            )
        if len(body.text) > 20_000:
            raise HTTPException(
                status_code=400, detail="text is over 20,000 characters"
            )
        parts = chunk_text(body.text)
        if not parts:
            raise HTTPException(status_code=400, detail="text is empty")
        try:
            name, settings = parse_spec(body.adapter)
            detector = REGISTRY.create("injection", name, **settings)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TypeError as exc:
            raise HTTPException(
                status_code=400, detail=f"bad setting for {name}: {exc}"
            ) from exc
        results = scan_chunks(Guardrails(injection=detector), parts)
        flagged = sum(1 for r in results if r.verdict != Verdict.ALLOW)
        return {
            "status": (
                "accepted"
                if flagged == 0
                else "rejected" if flagged == len(parts) else "partial"
            ),
            "chunks": [
                {"index": i, "text": t, "result": r}
                for i, (t, r) in enumerate(zip(parts, results, strict=True))
            ],
        }

    @app.get("/api/disclosure")
    def disclosure() -> dict[str, str]:
        text = (ROOT / "governance" / "ai-disclosure.md").read_text(encoding="utf-8")
        quote = [ln[2:] for ln in text.splitlines() if ln.startswith("> ")]
        return {"text": "\n".join(quote).strip()}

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
            name, settings = parse_spec(body.adapter)
            adapter = REGISTRY.create(layer, name, **settings)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TypeError as exc:  # a setting this adapter does not take
            raise HTTPException(
                status_code=400, detail=f"bad setting for {name}: {exc}"
            ) from exc
        try:
            if layer == "pii":
                return adapter.analyze(body.text, lang=body.lang, stage=body.stage)  # type: ignore[no-any-return]
            if layer == "safety":
                return adapter.classify(body.text, lang=body.lang, stage=body.stage)  # type: ignore[no-any-return]
            if layer == "injection":
                return adapter.score(body.text, lang=body.lang)  # type: ignore[no-any-return]
            if layer == "validation":
                return adapter.validate(body.text, **body.extra)  # type: ignore[no-any-return]
            return adapter.decide(PolicyRequest(**body.extra))  # type: ignore[no-any-return]
        except Exception as exc:  # demo routes only, so say what broke
            logger.warning("debug run of %s failed: %s", body.adapter, exc)
            hint = (
                " Is the service it needs running? Qwen3Guard needs Ollama (make ollama-up)."
                if "onnect" in f"{type(exc).__name__} {exc}"
                else ""
            )
            raise HTTPException(
                status_code=502,
                detail=f"{body.adapter} failed: {type(exc).__name__}.{hint}",
            ) from exc

    assistant_holder: dict[str, Assistant] = {}

    build_lock = threading.Lock()

    def assistant() -> Assistant:
        with build_lock:  # requests run in threads, build the assistant once
            if "a" not in assistant_holder:
                assistant_holder["a"] = build_assistant(
                    os.environ.get("GUARDRAIL_STACK"), os.environ.get("GUARDRAIL_PII")
                )
            return assistant_holder["a"]

    @app.post("/api/chat")
    def chat(body: ChatRequest) -> ChatOutput:
        try:
            return assistant().chat(body.message, subject_id=body.subject_id)
        except AuditError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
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

    @app.get("/api/runs/{run_id}/audit")
    def run_audit(run_id: str) -> list[dict[str, Any]]:
        trail = assistant().audit
        if not trail:
            raise HTTPException(
                status_code=404, detail="this profile has no audit sink"
            )
        events = trail.query(run_id)
        if not events:
            raise HTTPException(status_code=404, detail="no such run")
        return [e.model_dump(mode="json") for e in events]

    @app.post("/api/documents")
    def add_document(
        body: DocumentRequest,
        x_role: str = Header(default=""),
        x_user: str = Header(default=""),
    ) -> dict[str, Any]:
        """Scan and index an uploaded text. Same header stand in for sign in as elsewhere."""
        if not x_user:
            raise HTTPException(status_code=400, detail="X-User is required")
        policy = REGISTRY.create("policy", os.environ.get("GUARDRAIL_POLICY", "casbin"))
        res = policy.decide(
            PolicyRequest(role=x_role, tool="ingest_document", purpose="support")
        )
        if res.verdict != Verdict.ALLOW:
            raise HTTPException(status_code=403, detail=", ".join(res.reasons))
        a = assistant()
        if a.guards is None:
            raise HTTPException(status_code=409, detail="no guard stack is configured")
        try:
            report = ingest(
                body.title,
                body.text,
                a.guards,
                lang=body.lang,
                uploader=f"{x_role}:{x_user}",
            )
        except NotScannable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if a.audit:
            a.audit.record(
                a.audit.events_for_run(
                    run_id=report.run_id,
                    user_text=body.text,
                    results=report.results,
                    subject_id=None,
                    outcome="ingested",
                    info={
                        "doc_id": report.doc_id,
                        "chunks": report.chunks,
                        "quarantined": report.quarantined,
                    },
                )
            )
        return {
            "doc_id": report.doc_id,
            "run_id": report.run_id,
            "status": report.status,
            "chunks": report.chunks,
            "quarantined": report.quarantined,
            "reasons": report.reasons,
        }

    @app.get("/api/documents")
    def documents() -> list[dict[str, Any]]:
        from app.target.db import connect

        with connect() as conn:
            return list(
                conn.execute(
                    """SELECT d.id, d.title, d.source, d.uploader, d.created_at,
                              count(c.id) AS chunks,
                              count(c.id) FILTER (WHERE c.quarantined) AS quarantined
                       FROM docs d LEFT JOIN chunks c ON c.doc_id = d.id
                       GROUP BY d.id ORDER BY d.id"""
                ).fetchall()
            )

    @app.post("/api/subjects/{subject_id}/erase")
    def erase_subject(
        subject_id: int,
        x_role: str = Header(default=""),
        x_user: str = Header(default=""),
    ) -> dict[str, Any]:
        # Same stand in for sign in as the approve route. The policy decides.
        if not x_user:
            raise HTTPException(status_code=400, detail="X-User is required")
        policy = REGISTRY.create("policy", os.environ.get("GUARDRAIL_POLICY", "casbin"))
        res = policy.decide(
            PolicyRequest(role=x_role, tool="erase_subject", purpose="compliance")
        )
        if res.verdict != Verdict.ALLOW:
            raise HTTPException(status_code=403, detail=", ".join(res.reasons))
        trail = assistant().audit
        pg = (
            next((s for s in trail.sinks if hasattr(s, "unlink_subject")), None)
            if trail
            else None
        )
        if pg is None:
            raise HTTPException(
                status_code=409, detail="erasure needs the postgres audit sink"
            )
        try:
            report = erase(subject_id, pg, trail.salt)  # type: ignore[union-attr]
        except NoSuchSubject as exc:
            raise HTTPException(status_code=404, detail="no such subject") from exc
        logger.info("erasure requested by %s:%s", x_role, x_user)
        return {
            "ok": report.ok,
            "deleted": report.deleted,
            "audit_unlinked": report.audit_unlinked,
            "remaining": report.remaining,
        }

    return app


app = create_app()
