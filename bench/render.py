"""Render the newest raw result of each section into results/summary.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RAW = Path(__file__).resolve().parent / "results" / "raw"
OUT = Path(__file__).resolve().parent / "results" / "summary.md"


def latest(section: str) -> dict[str, Any] | None:
    files = sorted(RAW.glob(f"{section}-2*.json"))
    return json.loads(files[-1].read_text()) if files else None


def ms(cell: dict[str, Any] | None, key: str = "p50") -> str:
    if not cell:
        return "n/a"
    v = cell[key]
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}"


def table(head: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def section_ollama(d: dict[str, Any]) -> str:
    rows, conc = [], []
    for key, m in d["models"].items():
        c = m["cells"]
        rows.append([
            key, f"{m.get('resident_mb', 0):.0f}", f"{m['cold_load_ms'] / 1000:.1f}",
            *[f"{ms(c[f'{lang}/{ln}']['wall_ms'])} / {ms(c[f'{lang}/{ln}']['wall_ms'], 'p95')}" for lang in ("en", "hi") for ln in ("short", "medium", "long")],
        ])
        k = m["concurrency"]
        conc.append([key, *[f"{k[w]['requests_per_s']:.1f} req/s, p50 {ms(k[w]['per_request_ms'])} ms" for w in ("1", "2", "4")]])
    tokens = {ln: d["models"][next(iter(d["models"]))]["cells"][f"{lang}/{ln}"]["prompt_tokens_mean"] for lang in ("en", "hi") for ln in ("short", "medium", "long")}
    en = {ln: d["models"][next(iter(d["models"]))]["cells"][f"en/{ln}"]["prompt_tokens_mean"] for ln in ("short", "medium", "long")}
    hi = {ln: d["models"][next(iter(d["models"]))]["cells"][f"hi/{ln}"]["prompt_tokens_mean"] for ln in ("short", "medium", "long")}
    del tokens
    pps = [[key, *[f"{m['cells'][f'en/{ln}']['prompt_tok_per_s_mean'] or 0:.0f}" for ln in ("short", "medium", "long")], f"{m['cells']['en/medium']['gen_tok_per_s_mean'] or 0:.0f}"] for key, m in d["models"].items()]
    head = ["Model", "Resident MB", "Cold load s", *[f"{lang.upper()} {ln} p50 / p95 ms" for lang in ("en", "hi") for ln in ("short", "medium", "long")]]
    return (
        "### Qwen3Guard through Ollama, raw prompts\n\n"
        f"Mean prompt tokens including the roughly 300 token template. English: short {en['short']:.0f}, medium {en['medium']:.0f}, long {en['long']:.0f}. "
        f"Hindi: short {hi['short']:.0f}, medium {hi['medium']:.0f}, long {hi['long']:.0f}.\n\n"
        + table(head, rows)
        + "\n\nPrompt processing speed in tokens per second for English, and generation speed:\n\n"
        + table(["Model", "short", "medium", "long", "generation tok/s"], pps)
        + "\n\nThroughput with several requests at once, English medium prompt:\n\n"
        + table(["Model", "1 at a time", "2 at once", "4 at once"], conc)
    )


def section_encoders(d: dict[str, Any]) -> str:
    rows = []
    for dev, cells in d["devices"].items():
        for lang in ("en", "hi", "hinglish"):
            rows.append([dev, lang, *[f"{ms(cells[f'{lang}/{ln}']['ms'])} / {ms(cells[f'{lang}/{ln}']['ms'], 'p95')}" for ln in ("short", "medium", "long")], f"{cells[f'{lang}/long']['tokens_mean']:.0f}"])
    return (
        f"### Injection encoder, {d['model']}\n\n"
        f"Load {d['load_ms_cpu'] / 1000:.1f} s, memory after load {d['rss_after_load_mb']:.0f} MB. Inputs are cut at 512 tokens, so the long column shows the cost of a 512 token window.\n\n"
        + table(["Device", "Language", "short p50 / p95 ms", "medium", "long", "tokens at long"], rows)
    )


def section_pii(d: dict[str, Any]) -> str:
    parts = ["### PII detectors\n"]
    r = d.get("presidio_recognizers_only")
    s = d.get("presidio_spacy_lg")
    if r and s:
        rows = [[f"{lang}", *[f"{ms(r['cells'][f'{lang}/{ln}'])} / {ms(s['cells'][f'{lang}/{ln}'])}" for ln in ("short", "medium", "long")]] for lang in ("en", "hi", "hinglish")]
        parts.append(f"Presidio, p50 ms as recognizers only / with spaCy en_core_web_lg. spaCy load {s['load_ms'] / 1000:.1f} s, extra memory {s['rss_delta_mb']:.0f} MB. Recognizers used: {', '.join(r['recognizers'])}.\n")
        parts.append(table(["Language", "short", "medium", "long"], rows))
        parts.append(f"\nEntities found on the English sample: {s.get('entities_on_sample')}\n")
    for key, v in d.items():
        if key.startswith("gliner:"):
            if "error" in v:
                parts.append(f"\n{key}: failed, {v['error']}\n")
                continue
            rows = []
            for dev, res in v["devices"].items():
                if "error" in res:
                    rows.append([dev, res["error"], "", ""])
                    continue
                c = res["cells"]
                rows.append([dev, *[f"{ms(c[f'{lang}/medium'])} ({ms(c[f'{lang}/short'])} short)" for lang in ("en", "hi", "hinglish")]])
            parts.append(f"\n{key}, load {v['load_ms'] / 1000:.1f} s, memory {v['rss_delta_mb']:.0f} MB, p50 ms at medium length:\n")
            parts.append(table(["Device", "en", "hi", "hinglish"], rows))
    ind = d.get("indicner")
    if ind:
        if "error" in ind:
            parts.append(f"\nIndicNER: not measured, {ind['error']}\n")
        else:
            c = ind["cells"]
            parts.append(f"\nIndicNER, load {ind['load_ms'] / 1000:.1f} s, memory {ind['rss_delta_mb']:.0f} MB. p50 ms: " + ", ".join(f"{k} {ms(v)}" for k, v in c.items()) + f". Sample: {ind['sample']}\n")
    return "\n".join(parts)


def section_embeddings(d: dict[str, Any]) -> str:
    rows = []
    for name, v in d.items():
        if name in ("section", "when", "machine"):
            continue
        if "error" in v:
            rows.append([name, "failed", v["error"][:80], "", "", ""])
            continue
        c = v["cells"]
        rows.append([name, f"{v['load_ms'] / 1000:.1f}", f"{v['rss_delta_mb']:.0f}", str(v["dim"]), f"{ms(c['en/short'])} / {ms(c['en/medium'])}", f"{ms(c['hi/short'])} / {ms(c['hi/medium'])}"])
    return "### Embedding models\n\n" + table(["Model", "Load s", "Memory MB", "Dim", "EN short / medium p50 ms", "HI short / medium p50 ms"], rows)


def section_managed(d: dict[str, Any]) -> str:
    u = [r["usage"] for r in d["rows"]]
    total = sum(x.get("total_tokens", 0) for x in u)
    rs = d.get("reasoning_share_mean")
    return (
        f"### Managed {d['model']}\n\n"
        f"{len(d['rows'])} calls plus 3 streaming calls, about {total} billed tokens in the non streaming calls, budget cap {d['budget']}. "
        f"Round trip p50 {ms(d['wall_ms'])} ms, p95 {ms(d['wall_ms'], 'p95')} ms. "
        + (f"Time to first streamed token p50 {ms(d['ttft_ms'])} ms. " if d.get("ttft_ms") else "")
        + (f"Reasoning tokens were {rs * 100:.0f} percent of completion tokens on average." if rs is not None else "")
    )


def main() -> None:
    parts = ["# Phase 0 compute results\n"]
    machine = None
    for section, fn in (("ollama", section_ollama), ("encoders", section_encoders), ("pii", section_pii), ("embeddings", section_embeddings), ("managed", section_managed)):
        d = latest(section)
        if d is None:
            parts.append(f"### {section}\n\nNot run yet.\n")
            continue
        machine = machine or d["machine"]
        try:
            parts.append(f"{fn(d)}\n\n_Run at {d['when']}._\n")
        except Exception as exc:
            parts.append(f"### {section}\n\nCould not render: {type(exc).__name__}: {exc}\n")
    if machine:
        parts.insert(1, f"Machine: {machine['chip']}, {machine['ram_gb']} GB, {machine['platform']}, Python {machine['python']}, {machine['ollama']}.\n")
    OUT.write_text("\n".join(parts))
    print(OUT)


if __name__ == "__main__":
    main()
