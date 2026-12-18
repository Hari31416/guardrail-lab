"""Langfuse sink over OpenTelemetry.

Each audit event becomes one span. All spans of a run share a trace id, so Langfuse
shows a run as one trace. GenAI attributes follow the OpenTelemetry conventions and
the full redacted event is the span input, which lets `query` rebuild it.
Only hashes, counts and reason codes ever reach this sink.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import time
from typing import Any

import httpx
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

from app.core.adapter import BaseAdapter
from app.core.config import ROOT
from app.core.contracts import AuditEvent
from app.core.registry import REGISTRY
from app.layers.gateway.setup import read_env

logger = logging.getLogger(__name__)


def trace_id_for(run_id: str) -> int:
    return int(hashlib.sha256(run_id.encode()).hexdigest()[:32], 16)


@REGISTRY.register("audit", "langfuse")
class LangfuseAudit(BaseAdapter):
    layer = "audit"
    name = "langfuse"
    version = "1"

    def __init__(self, base_url: str | None = None) -> None:
        env = {
            k: v.strip().strip("\"'")
            for k, v in {**read_env(ROOT / ".env"), **os.environ}.items()
        }
        self.base_url = (base_url or env["LANGFUSE_BASE_URL"]).rstrip("/")
        token = base64.b64encode(
            f"{env['LANGFUSE_PUBLIC_KEY']}:{env['LANGFUSE_SECRET_KEY']}".encode()
        ).decode()
        self._auth = {"Authorization": f"Basic {token}"}
        self._provider = TracerProvider(
            resource=Resource.create({"service.name": "guardrail-lab"})
        )
        self._provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(
                    endpoint=f"{self.base_url}/api/public/otel/v1/traces",
                    headers={**self._auth, "x-langfuse-ingestion-version": "4"},
                )
            )
        )
        self._tracer = self._provider.get_tracer("guardrail-lab.audit")

    def record(self, event: AuditEvent) -> None:
        parent = NonRecordingSpan(
            SpanContext(
                trace_id=trace_id_for(event.run_id),
                span_id=1,
                is_remote=True,
                trace_flags=TraceFlags(TraceFlags.SAMPLED),
            )
        )
        start = int(event.ts.timestamp() * 1e9)
        span = self._tracer.start_span(
            f"{event.layer}.{event.adapter}",
            context=trace.set_span_in_context(parent),
            start_time=start,
            attributes=self._attributes(event),
        )
        span.end(end_time=start + int(event.latency_ms * 1e6))

    @staticmethod
    def _attributes(event: AuditEvent) -> dict[str, Any]:
        attrs: dict[str, Any] = {
            "langfuse.observation.type": "span",
            "langfuse.observation.input": event.model_dump_json(),
            "guardrail.layer": event.layer,
            "guardrail.adapter": event.adapter,
            "guardrail.verdict": event.verdict.value,
            "guardrail.reasons": event.reasons,
            "guardrail.stage": event.stage,
        }
        if event.stage == "run":
            attrs["gen_ai.operation.name"] = "chat"
            attrs["gen_ai.system"] = "azure.ai.openai"
            for key, name in {
                "model": "gen_ai.request.model",
                "input_tokens": "gen_ai.usage.input_tokens",
                "output_tokens": "gen_ai.usage.output_tokens",
            }.items():
                if key in event.extra:
                    attrs[name] = event.extra[key]
        return attrs

    def flush(self) -> None:
        self._provider.force_flush(10_000)

    def query(self, run_id: str, wait_s: float = 20.0) -> list[AuditEvent]:
        """Read the run back from Langfuse. Ingestion is asynchronous, so poll briefly."""
        tid = f"{trace_id_for(run_id):032x}"
        deadline = time.monotonic() + wait_s
        while True:
            events = self._fetch(tid)
            if events or time.monotonic() >= deadline:
                return events
            time.sleep(2)

    def _fetch(self, tid: str) -> list[AuditEvent]:
        resp = httpx.get(
            f"{self.base_url}/api/public/v2/observations",
            params={"traceId": tid, "limit": 100, "fields": "core,basic,io"},
            headers=self._auth,
            timeout=20,
        )
        resp.raise_for_status()
        events = []
        for obs in resp.json().get("data", []):
            raw = obs.get("input")
            if raw:
                events.append(AuditEvent.model_validate_json(raw))
        return sorted(events, key=lambda e: (e.ts, e.event_id))
