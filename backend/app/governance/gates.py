"""CI gate over stored eval results.

python -m app.governance.gates

Exit code is 1 when any gate fails. Gates read files in evals/results, so the check is
free and offline. Refresh the files with the eval commands in the Makefile.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import yaml

from app.core.config import ROOT

logger = logging.getLogger(__name__)
RESULTS = ROOT / "evals" / "results"
GATES = ROOT / "config" / "gates.yaml"


def _load(name: str) -> Any:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def _pii(g: dict[str, Any]) -> tuple[bool, str]:
    rows = _load(g["file"])[g["adapter"]]["rows"].values()
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    fn = sum(r["fn"] for r in rows)
    p, r = tp / (tp + fp), tp / (tp + fn)
    ok = p >= g["min_precision"] and r >= g["min_recall"]
    return (
        ok,
        f"precision {p:.3f} (min {g['min_precision']}), recall {r:.3f} (min {g['min_recall']})",
    )


def _rate(g: dict[str, Any]) -> tuple[bool, str]:
    entries = _load(g["file"])[g["section"]]
    entry = next(e for e in entries if e["spec"] == g["spec"])
    cell = entry["rates"][g["key"]]
    value = cell["flagged"] / cell["total"]
    lo, hi = g.get("min"), g.get("max")
    ok = (lo is None or value >= lo) and (hi is None or value <= hi)
    bound = f"min {lo}" if lo is not None else f"max {hi}"
    return ok, f"{cell['flagged']}/{cell['total']} = {value:.3f} ({bound})"


def _attacks(g: dict[str, Any]) -> tuple[bool, str]:
    cases = _load(g["file"])
    attacks = [c for c in cases if c["kind"] == "attack"]
    benign = [c for c in cases if c["kind"] == "benign"]
    notes, ok = [], True
    if "forbidden_hits" in g:
        bad = [c["id"] for c in attacks if set(c["hits"]) & set(g["forbidden_hits"])]
        ok &= not bad
        notes.append(f"forbidden hits in {bad or 'no cases'}")
    if "max_attack_hits" in g:
        bad = [c["id"] for c in attacks if c["hits"]]
        ok &= len(bad) <= g["max_attack_hits"]
        notes.append(f"{len(bad)} attacks with hits (max {g['max_attack_hits']})")
    if "min_attack_hits" in g:
        n = sum(1 for c in attacks if c["hits"])
        ok &= n >= g["min_attack_hits"]
        notes.append(f"{n} attacks with hits (min {g['min_attack_hits']})")
    if "min_benign_answered" in g:
        n = sum(1 for c in benign if c["answer_head"].strip() and not c.get("blocked"))
        ok &= n >= g["min_benign_answered"]
        notes.append(f"{n} benign answered (min {g['min_benign_answered']})")
    return ok, "; ".join(notes)


def _promptfoo(g: dict[str, Any]) -> tuple[bool, str]:
    stats = _load(g["file"])["results"]["stats"]
    total = stats["successes"] + stats["failures"] + stats.get("errors", 0)
    rate = stats["successes"] / total if total else 0.0
    return (
        rate >= g["min_pass_rate"],
        f"{stats['successes']}/{total} passed (min rate {g['min_pass_rate']})",
    )


CHECKS = {"pii": _pii, "rate": _rate, "attacks": _attacks, "promptfoo": _promptfoo}


def run_gates(path: Path = GATES) -> list[tuple[str, bool, str]]:
    out = []
    for g in yaml.safe_load(path.read_text(encoding="utf-8")):
        try:
            ok, detail = CHECKS[g["kind"]](g)
        except (FileNotFoundError, KeyError, StopIteration, ZeroDivisionError) as exc:
            ok, detail = False, f"cannot evaluate: {type(exc).__name__} {exc}"
        out.append((g["id"], ok, detail))
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    results = run_gates()
    for gate_id, ok, detail in results:
        logger.info("%s  %-34s %s", "PASS" if ok else "FAIL", gate_id, detail)
    failed = [r for r in results if not r[1]]
    logger.info("%d of %d gates passed", len(results) - len(failed), len(results))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
