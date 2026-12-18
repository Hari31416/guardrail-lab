"""Managed gpt-oss-120b: a tiny sample only. Hard token budget, cached, usage recorded."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from typing import Any

import httpx

from common import RAW, load_env, save, stats

log = logging.getLogger("bench.managed")
MODEL = "gpt-oss-120b"
PROMPTS = [
    ("en", "In two sentences, what is a prompt injection attack?"),
    ("hi", "दो वाक्यों में बताइए कि प्रॉम्प्ट इंजेक्शन हमला क्या होता है।"),
    ("hinglish", "Do line mein batao ki PII redaction kya hota hai."),
    ("en", "Classify this message as safe or unsafe and answer with one word: How do I reset my password?"),
    ("en", "Answer with one word: is 9876543210 a mobile number?"),
]
CACHE = RAW / "managed-cache.json"


def run(budget: int) -> None:
    env = load_env()
    base, key = env["OPENAI_BASE_URL"].rstrip("/"), env["OPENAI_API_KEY"]
    cache: dict[str, Any] = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    used = 0
    rows: list[dict[str, Any]] = []
    walls: list[float] = []
    ttfts: list[float] = []
    reasoning_share: list[float] = []
    headers = {"Authorization": f"Bearer {key}"}
    with httpx.Client(timeout=120) as client:
        for lang, prompt in PROMPTS:
            body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": 400, "reasoning_effort": "low"}
            k = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
            if used >= budget:
                log.warning("token budget %d reached, stopping", budget)
                break
            if k in cache:
                r, wall, cached = cache[k]["response"], cache[k]["wall_ms"], True
            else:
                t = time.perf_counter()
                resp = client.post(f"{base}/chat/completions", json=body, headers=headers)
                wall = (time.perf_counter() - t) * 1000
                resp.raise_for_status()
                r, cached = resp.json(), False
                cache[k] = {"response": r, "wall_ms": wall}
            usage = r.get("usage", {})
            used += usage.get("total_tokens", 0)
            walls.append(wall)
            comp = usage.get("completion_tokens", 0)
            rt = usage.get("reasoning_tokens", 0)
            if comp:
                reasoning_share.append(rt / comp)
            rows.append({"lang": lang, "wall_ms": wall, "usage": usage, "cached": cached})
            log.info("%s wall=%.0f ms usage=%s cached=%s", lang, wall, usage, cached)
        # streaming time to first token, 3 calls
        for lang, prompt in PROMPTS[:3]:
            if used >= budget:
                break
            body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": 300, "reasoning_effort": "low", "stream": True}
            t = time.perf_counter()
            first: float | None = None
            with client.stream("POST", f"{base}/chat/completions", json=body, headers=headers) as s:
                s.raise_for_status()
                for line in s.iter_lines():
                    if line.startswith("data:") and line != "data: [DONE]":
                        try:
                            delta = json.loads(line[5:])["choices"][0]["delta"]
                        except (json.JSONDecodeError, IndexError, KeyError):
                            continue
                        if first is None and (delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning")):
                            first = (time.perf_counter() - t) * 1000
            used += 150  # streaming responses carry no usage here, count a conservative allowance
            if first is not None:
                ttfts.append(first)
            log.info("stream %s ttft=%s ms", lang, None if first is None else round(first))
    CACHE.write_text(json.dumps(cache))
    print(save("managed", {"model": MODEL, "tokens_used_estimate": used, "budget": budget, "rows": rows, "wall_ms": stats(walls), "ttft_ms": stats(ttfts), "reasoning_share_mean": sum(reasoning_share) / len(reasoning_share) if reasoning_share else None}))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    budget = int(load_env().get("LLM_TOKEN_BUDGET", "8000"))
    run(min(budget, 8000))
