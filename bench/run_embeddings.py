"""Local multilingual embedding models used for RAG."""

from __future__ import annotations

import logging
import sys
import time
from typing import Any

from common import LENGTHS, make_text, rss_mb, save, stats

log = logging.getLogger("bench.embeddings")
FASTEMBED = ["sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "intfloat/multilingual-e5-large"]


def run(quick: bool) -> None:
    from fastembed import TextEmbedding

    reps = 8 if quick else 20
    out: dict[str, Any] = {}
    for name in FASTEMBED:
        try:
            before = rss_mb()
            t = time.perf_counter()
            model = TextEmbedding(name)
            list(model.embed(["warm up"]))
            load_ms = (time.perf_counter() - t) * 1000
            cells: dict[str, Any] = {}
            dim = 0
            for lang in ("en", "hi"):
                for length in ("short", "medium"):
                    text = make_text(lang, LENGTHS[length])
                    times = []
                    for _ in range(reps):
                        s = time.perf_counter()
                        vec = next(iter(model.embed([text])))
                        times.append((time.perf_counter() - s) * 1000)
                    dim = len(vec)
                    cells[f"{lang}/{length}"] = stats(times)
            batch = [make_text("en", LENGTHS["medium"])] * 16
            s = time.perf_counter()
            list(model.embed(batch))
            out[name] = {"load_ms": load_ms, "rss_delta_mb": rss_mb() - before, "dim": dim, "cells": cells, "batch16_medium_ms": (time.perf_counter() - s) * 1000}
            log.info("%s done", name)
            del model
        except Exception as exc:
            out[name] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
            log.warning("%s failed: %s", name, exc)
    print(save("embeddings", out))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run("--quick" in sys.argv)
