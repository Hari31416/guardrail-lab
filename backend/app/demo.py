"""Run canned cases through one layer, optionally across every adapter.

python -m app.demo --layer pii
python -m app.demo --layer safety --adapter fake --verbose
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import yaml

from app.core.config import ROOT
from app.layers.gateway.base import GatewayError
from app.layers.gateway.setup import read_env
from app.core.contracts import (
    AuditEvent,
    ChatMessage,
    GuardResult,
    PolicyRequest,
    Verdict,
)
from app.core.registry import LAYERS, REGISTRY
from app.layers.audit.fake import MemoryAudit

logger = logging.getLogger(__name__)
CASE_DIR = ROOT / "evals" / "demo"


def load_cases(layer: str, path: Path | None = None) -> list[dict[str, Any]]:
    data = yaml.safe_load(
        (path or CASE_DIR / f"{layer}.yaml").read_text(encoding="utf-8")
    )
    return list(data)


def run_case(
    layer: str, adapter: Any, case: dict[str, Any]
) -> tuple[GuardResult | None, str, str]:
    """Return (result, text used for the audit hash, extra note)."""
    text = str(case.get("text", ""))
    if layer == "pii":
        res = adapter.analyze(
            text, lang=case.get("lang"), stage=case.get("stage", "input")
        )
        note = adapter.apply(text, res.entities).text if res.entities else ""
        return res, text, note
    if layer == "safety":
        res = adapter.classify(
            text,
            kind=case.get("kind", "prompt"),
            lang=case.get("lang"),
            stage=case.get("stage", "input"),
        )
        return res, text, ""
    if layer == "injection":
        return (
            adapter.score(
                text, source=case.get("source", "user"), lang=case.get("lang")
            ),
            text,
            "",
        )
    if layer == "validation":
        res = adapter.validate(
            text, schema=case.get("schema"), context=case.get("context")
        )
        return res, text, ""
    if layer == "policy":
        return (
            adapter.decide(PolicyRequest(**case["request"])),
            json.dumps(case["request"]),
            "",
        )
    if layer == "gateway":
        msgs = [ChatMessage(**m) for m in case["messages"]]
        out = adapter.chat(
            msgs, model=getattr(adapter, "default_model", "model"), max_tokens=64
        )
        return (
            None,
            "",
            f"{out.text!r} ({out.prompt_tokens}+{out.completion_tokens} tokens, {out.latency_ms:.1f} ms)",
        )
    raise ValueError(f"no demo runner for layer {layer}")


# gateway -> (port variable, default port, model name as that gateway spells it)
GATEWAY_DEMO = {
    "litellm": ("LITELLM_PORT", "4000", "gpt-oss-120b"),
    "bifrost": ("BIFROST_PORT", "8080", "azure-oss/gpt-oss-120b"),
}


def describe(res: GuardResult) -> str:
    extra = ""
    if res.entities:
        extra = " entities=" + ",".join(
            f"{e.type}[{e.start}:{e.end}]" for e in res.entities
        )
    if res.scores:
        extra += " scores=" + ",".join(f"{k}={v:.2f}" for k, v in res.scores.items())
    reasons = ",".join(res.reasons) or "-"
    return f"{res.verdict.value:<6} reasons={reasons} {res.latency_ms:.2f} ms{extra}"


def demo_audit(adapter: Any, cases: list[dict[str, Any]]) -> None:
    run_id = "demo-run"
    for case in cases:
        res = GuardResult(
            layer=case["layer"],
            adapter="demo",
            adapter_version="0",
            verdict=Verdict(case["verdict"]),
            reasons=case.get("reasons", []),
            latency_ms=0.0,
            stage=case["stage"],
        )
        adapter.record(AuditEvent.from_result(res, run_id=run_id, text=case["text"]))
    stored = adapter.query(run_id)
    print(
        f"  stored {len(stored)} events; raw text present in any event: "
        f"{any(c['text'] in e.model_dump_json() for e in stored for c in cases)}"
    )
    for e in stored:
        print(
            f"  {e.layer:<10} {e.verdict.value:<6} stage={e.stage:<10} sha256={e.input_sha256[:12]} chars={e.input_chars}"
        )


def settings_for(layer: str, name: str) -> dict[str, Any]:
    """Real gateways need a URL, a key and a model name. They come from .env."""
    if layer != "gateway" or name not in GATEWAY_DEMO:
        return {}
    env = read_env(ROOT / ".env")
    port_var, default_port, model = GATEWAY_DEMO[name]
    return {
        "base_url": f"http://localhost:{env.get(port_var, default_port)}",
        "api_key": env.get(f"GATEWAY_KEY_ANALYST_{name.upper()}", ""),
        "model": model,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer", required=True, choices=LAYERS)
    parser.add_argument(
        "--adapter", help="adapter name, default: every registered adapter"
    )
    parser.add_argument("--cases", type=Path, help="override the canned case file")
    parser.add_argument(
        "--verbose", action="store_true", help="print JSON results and audit events"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )

    cases = load_cases(args.layer, args.cases)
    names = [args.adapter] if args.adapter else REGISTRY.names(args.layer)
    for name in names:
        try:
            adapter = REGISTRY.create(
                args.layer, name, **settings_for(args.layer, name)
            )
        except Exception as exc:
            print(
                f"\n== {args.layer}/{name}: unavailable ({type(exc).__name__}: {exc})"
            )
            continue
        print(f"\n== {args.layer}/{name} version {getattr(adapter, 'version', '?')}")
        if args.layer == "audit":
            demo_audit(adapter, cases)
            continue
        audit = MemoryAudit()
        for case in cases:
            try:
                res, text, note = run_case(args.layer, adapter, case)
            except GatewayError as exc:
                print(f"  {case['id']:<18} {exc.code}: {exc}")
                continue
            line = f"  {case['id']:<18} " + (describe(res) if res else "")
            print(line + (f"  -> {note}" if note else ""))
            if res and args.verbose:
                audit.record(AuditEvent.from_result(res, run_id="demo", text=text))
                print("    " + res.model_dump_json())
        if args.verbose and args.layer != "gateway":
            for e in audit.query("demo"):
                print("    audit " + e.model_dump_json(exclude={"event_id", "ts"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
