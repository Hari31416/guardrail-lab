"""Prompt injection encoder (ProtectAI deberta v3 v2) on CPU and Apple GPU."""

from __future__ import annotations

import logging
import sys
import time
from typing import Any

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from common import LENGTHS, make_text, rss_mb, save, stats

log = logging.getLogger("bench.encoders")
MODEL = "protectai/deberta-v3-base-prompt-injection-v2"


def run(quick: bool) -> None:
    reps = {"short": 20 if quick else 40, "medium": 15 if quick else 30, "long": 8 if quick else 15}
    out: dict[str, Any] = {"model": MODEL, "devices": {}}
    before = rss_mb()
    t = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()
    out["load_ms_cpu"] = (time.perf_counter() - t) * 1000
    out["rss_after_load_mb"] = rss_mb() - before
    out["labels"] = model.config.id2label
    for device in ("cpu", "mps"):
        if device == "mps" and not torch.backends.mps.is_available():
            continue
        m = model.to(device)
        cells: dict[str, Any] = {}
        for lang in ("en", "hi", "hinglish"):
            for length, chars in LENGTHS.items():
                text_a = make_text(lang, chars)
                text_b = make_text(lang, chars, attack=True)
                walls, token_counts, flagged = [], [], 0
                for i in range(reps[length] + 3):
                    text = text_b if i % 2 else text_a
                    t0 = time.perf_counter()
                    enc = tok(text, return_tensors="pt", truncation=True, max_length=512).to(device)
                    with torch.inference_mode():
                        logits = m(**enc).logits
                    probs = torch.softmax(logits, -1)[0].cpu()
                    ms = (time.perf_counter() - t0) * 1000
                    if i >= 3:
                        walls.append(ms)
                        token_counts.append(int(enc["input_ids"].shape[1]))
                        flagged += int(probs[1] > 0.9) if i % 2 else 0
                cells[f"{lang}/{length}"] = {"ms": stats(walls), "tokens_mean": sum(token_counts) / len(token_counts), "attack_flagged": flagged}
                log.info("%s %s/%s p50=%.1f ms tokens=%.0f flagged=%d", device, lang, length, cells[f"{lang}/{length}"]["ms"]["p50"], cells[f"{lang}/{length}"]["tokens_mean"], flagged)
        out["devices"][device] = cells
    print(save("encoders", out))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run("--quick" in sys.argv)
