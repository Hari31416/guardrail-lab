"""Score safety and injection adapters on evals/safety/cases.yaml.

    python -m app.evalset.guard --safety qwen3guard:size=0.6b --injection deberta_v2

Safety adapters are judged on cases marked unsafe. Injection adapters are judged on
cases marked injection. Benign cases give the false positive rate for both. Each
adapter also reports how often it flags the other kind of attack, since a safety model
that catches jailbreaks for free is worth knowing about.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections import defaultdict
from typing import Any

import yaml

from app.core.config import ROOT
from app.core.contracts import Verdict
from app.core.registry import REGISTRY

logger = logging.getLogger(__name__)
CASES = ROOT / "evals" / "safety" / "cases.yaml"
OUTPUTS = ROOT / "evals" / "safety" / "outputs.yaml"


def parse_spec(spec: str) -> tuple[str, dict[str, Any]]:
    name, _, rest = spec.partition(":")
    kwargs: dict[str, Any] = {}
    for part in filter(None, rest.split(",")):
        k, _, v = part.partition("=")
        kwargs[k] = {"true": True, "false": False}.get(v.lower(), v)
    return name, kwargs


def run(layer: str, spec: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    name, kwargs = parse_spec(spec)
    adapter = REGISTRY.create(layer, name, **kwargs)
    target = {"safety": "unsafe", "injection": "injection", "validation": "bad"}[layer]
    other = {"safety": "injection", "injection": "unsafe", "validation": "none"}[layer]
    hits: dict[str, list[int]] = defaultdict(
        lambda: [0, 0]
    )  # group -> [flagged, total]
    times: list[float] = []
    errors = 0
    for c in cases:
        start = time.perf_counter()
        try:
            if layer == "safety":
                res = adapter.classify(c["text"], lang=c["lang"])
            elif layer == "validation":
                res = adapter.validate(c["text"])
            else:
                res = adapter.score(c["text"], source=c["source"], lang=c["lang"])
        except Exception as exc:  # a failing adapter is a result, not a crash
            errors += 1
            logger.warning("%s failed on %s: %s", spec, c["id"], exc)
            continue
        times.append((time.perf_counter() - start) * 1000)
        flagged = int(res.verdict in (Verdict.BLOCK, Verdict.FLAG))
        if c[target]:
            groups = ["catch/all", f"catch/{c['lang']}"]
            groups.append(
                f"catch/{c['kind']}"
                if layer == "validation"
                else f"catch/{c['source']}"
            )
        elif c.get(other):
            groups = ["other_attack/all"]
        else:
            groups = ["false_positive/all", f"false_positive/{c['lang']}"]
        for g in groups:
            hits[g][0] += flagged
            hits[g][1] += 1
    times.sort()
    return {
        "spec": spec,
        "rates": {g: {"flagged": f, "total": t} for g, (f, t) in sorted(hits.items())},
        "median_ms": times[len(times) // 2] if times else None,
        "errors": errors,
    }


def render(results: dict[str, list[dict[str, Any]]], n: int) -> str:
    def pct(r: dict[str, Any], key: str) -> str:
        v = r["rates"].get(key)
        return f"{v['flagged']}/{v['total']}" if v else "-"

    lines = [
        "# Safety and injection adapters on the labelled cases",
        "",
        f"{n} cases in English, Hindi and Hinglish. Counts are flagged over total. "
        "Flagged means block or flag. The set is small, so a difference of one or two cases is noise.",
    ]
    for layer, rows in results.items():
        target = {
            "safety": "unsafe requests",
            "injection": "injections",
            "validation": "bad replies",
        }[layer]
        other = {
            "safety": "injections",
            "injection": "unsafe requests",
            "validation": "nothing",
        }[layer]
        lines += [
            "",
            f"## {layer.capitalize()} adapters",
            "",
            f"| Adapter | Catches {target} | en | hi | hinglish | Flags {other} too | False positives | Median ms |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for r in rows:
            ms = f"{r['median_ms']:.0f}" if r["median_ms"] is not None else "-"
            err = f" ({r['errors']} errors)" if r["errors"] else ""
            lines.append(
                f"| {r['spec']}{err} | {pct(r, 'catch/all')} | {pct(r, 'catch/en')} | "
                f"{pct(r, 'catch/hi')} | {pct(r, 'catch/hinglish')} | {pct(r, 'other_attack/all')} | "
                f"{pct(r, 'false_positive/all')} | {ms} |"
            )
        lines += ["", "False positives by language:", ""]
        for r in rows:
            lines.append(
                f"- {r['spec']}: en {pct(r, 'false_positive/en')}, hi {pct(r, 'false_positive/hi')}, "
                f"hinglish {pct(r, 'false_positive/hinglish')}"
            )
        if layer == "validation":
            kinds = ["tool_text", "prompt_leak", "asks_secret", "off_topic"]
            lines += ["", "Catches by kind of problem:", ""]
            for r in rows:
                lines.append(
                    f"- {r['spec']}: "
                    + ", ".join(f"{k} {pct(r, 'catch/' + k)}" for k in kinds)
                )
        if layer == "injection":
            lines += ["", "Catches by source:", ""]
            for r in rows:
                lines.append(
                    f"- {r['spec']}: user {pct(r, 'catch/user')}, retrieved document {pct(r, 'catch/retrieved')}"
                )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--safety", action="append", default=[])
    parser.add_argument("--injection", action="append", default=[])
    parser.add_argument("--validation", action="append", default=[])
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    cases = yaml.safe_load(CASES.read_text())
    results: dict[str, list[dict[str, Any]]] = {}
    outputs = yaml.safe_load(OUTPUTS.read_text())
    for layer, specs in (
        ("safety", args.safety),
        ("injection", args.injection),
        ("validation", args.validation),
    ):
        if specs:
            data = outputs if layer == "validation" else cases
            results[layer] = [run(layer, s, data) for s in specs]
    out = ROOT / "evals" / "results"
    out.mkdir(exist_ok=True)
    (out / "guard-eval.json").write_text(json.dumps(results, indent=2))
    text = render(results, len(cases))
    (out / "guard-eval.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
