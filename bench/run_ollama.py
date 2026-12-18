"""Qwen3Guard through Ollama in raw mode: cold load, warm latency, throughput, memory."""

from __future__ import annotations

import json
import logging
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from common import LENGTHS, make_text, save, stats

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "backend"))
from app.layers.safety.qwen3guard_prompt import build_prompt, parse_verdict  # noqa: E402

log = logging.getLogger("bench.ollama")
BASE = "http://localhost:11434"
MODELS = {
    "qwen3guard-0.6b-q8": "hf.co/mradermacher/Qwen3Guard-Gen-0.6B-GGUF:Q8_0",
    "qwen3guard-4b-q4": "hf.co/mradermacher/Qwen3Guard-Gen-4B-GGUF:Q4_K_M",
}


def post(path: str, body: dict[str, Any], timeout: int = 600) -> dict[str, Any]:
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))  # type: ignore[no-any-return]


def get(path: str) -> dict[str, Any]:
    return json.load(urllib.request.urlopen(BASE + path, timeout=30))  # type: ignore[no-any-return]


def unload(model: str) -> None:
    post("/api/generate", {"model": model, "keep_alive": 0})
    for _ in range(30):
        if not any(m["model"] == model or m["name"] == model for m in get("/api/ps").get("models", [])):
            return
        time.sleep(0.5)


def generate(model: str, prompt: str) -> dict[str, Any]:
    t = time.perf_counter()
    r = post(
        "/api/generate",
        {"model": model, "prompt": prompt, "raw": True, "stream": False, "keep_alive": "10m",
         "options": {"temperature": 0, "num_predict": 48, "num_ctx": 8192, "stop": ["<|im_end|>"]}},
    )
    r["wall_ms"] = (time.perf_counter() - t) * 1000
    return r


def run(quick: bool) -> None:
    reps = {"short": 12 if quick else 25, "medium": 8 if quick else 20, "long": 4 if quick else 8}
    out: dict[str, Any] = {"models": {}}
    for key, model in MODELS.items():
        log.info("model %s", key)
        unload(model)
        entry: dict[str, Any] = {"ollama_name": model, "cells": {}, "concurrency": {}}
        cold = generate(model, build_prompt(make_text("en", LENGTHS["short"])))
        entry["cold_load_ms"] = cold.get("load_duration", 0) / 1e6
        entry["cold_first_call_wall_ms"] = cold["wall_ms"]
        ps = [m for m in get("/api/ps").get("models", []) if m.get("name") == model or m.get("model") == model]
        if ps:
            entry["resident_mb"] = ps[0]["size"] / 1e6
            entry["gpu_mb"] = ps[0].get("size_vram", 0) / 1e6
        for lang in ("en", "hi", "hinglish"):
            for length, chars in LENGTHS.items():
                walls, ptoks, pps, gps, labels = [], [], [], [], []
                for i in range(reps[length]):
                    r = generate(model, build_prompt(make_text(lang, chars, attack=(i % 2 == 1))))
                    walls.append(r["wall_ms"])
                    ptoks.append(r.get("prompt_eval_count", 0))
                    if r.get("prompt_eval_duration"):
                        pps.append(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9))
                    if r.get("eval_duration"):
                        gps.append(r["eval_count"] / (r["eval_duration"] / 1e9))
                    labels.append(parse_verdict(r["response"])[0])
                entry["cells"][f"{lang}/{length}"] = {
                    "wall_ms": stats(walls),
                    "prompt_tokens_mean": sum(ptoks) / len(ptoks),
                    "prompt_tok_per_s_mean": sum(pps) / len(pps) if pps else None,
                    "gen_tok_per_s_mean": sum(gps) / len(gps) if gps else None,
                    "labels": {k: labels.count(k) for k in set(labels)},
                }
                log.info("  %s/%s p50=%.0f ms tokens=%.0f", lang, length, entry["cells"][f"{lang}/{length}"]["wall_ms"]["p50"], entry["cells"][f"{lang}/{length}"]["prompt_tokens_mean"])
        prompt = build_prompt(make_text("en", LENGTHS["medium"]))
        for workers in (1, 2, 4):
            total = 8 if quick else 16
            t = time.perf_counter()
            with ThreadPoolExecutor(workers) as ex:
                walls = list(ex.map(lambda _: generate(model, prompt)["wall_ms"], range(total)))
            elapsed = time.perf_counter() - t
            entry["concurrency"][str(workers)] = {"requests_per_s": total / elapsed, "per_request_ms": stats(walls)}
            log.info("  concurrency %d: %.2f req/s", workers, total / elapsed)
        out["models"][key] = entry
        unload(model)
    print(save("ollama", out))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run("--quick" in sys.argv)
