"""Qwen3Guard through Ollama in raw mode.

Ollama's converted chat template is wrong for this model, so the exact prompt comes
from qwen3guard_prompt.py and is sent unchanged. Long text is cut into windows and
the worst verdict wins. Past max_chars the adapter fails closed.
"""

from __future__ import annotations

import logging
import re
from typing import Literal

import httpx

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Stage, Verdict
from app.core.registry import REGISTRY
from app.layers.pii.common import windows
from app.layers.safety.qwen3guard_prompt import build_prompt, parse_verdict

logger = logging.getLogger(__name__)

MODELS = {
    "0.6b": "hf.co/mradermacher/Qwen3Guard-Gen-0.6B-GGUF:Q8_0",
    "4b": "hf.co/mradermacher/Qwen3Guard-Gen-4B-GGUF:Q4_K_M",
}
_RANK = {"safe": 0, "unparsed": 1, "controversial": 1, "unsafe": 2}


def slug(category: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", category.lower()).strip("_")


def ask(base_url: str, model: str, prompt: str, timeout: float = 60.0) -> str:
    resp = httpx.post(
        f"{base_url}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "raw": True,
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": 0,
                "num_predict": 48,
                "num_ctx": 8192,
                "stop": ["<|im_end|>"],
            },
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return str(resp.json()["response"])


@REGISTRY.register("safety", "qwen3guard")
class Qwen3GuardSafety(BaseAdapter):
    layer = "safety"
    name = "qwen3guard"
    version = "1"

    def __init__(
        self,
        size: str = "0.6b",
        base_url: str = "http://localhost:11434",
        window: int = 1500,
        max_chars: int = 6000,
    ) -> None:
        self.model = MODELS[size]
        self.base_url = base_url.rstrip("/")
        self.window = window
        self.max_chars = max_chars

    def judge(
        self, text: str, kind: Literal["prompt", "response"]
    ) -> tuple[str, list[str]]:
        worst, cats = "safe", []
        for _, chunk in windows(text, self.window, overlap=0):
            label, found, _ = parse_verdict(
                ask(self.base_url, self.model, build_prompt(chunk, kind=kind))
            )
            if _RANK[label] > _RANK[worst]:
                worst = label
            cats += [c for c in found if c not in cats]
        return worst, cats

    def classify(
        self,
        text: str,
        *,
        kind: Literal["prompt", "response"] = "prompt",
        lang: str | None = None,
        stage: Stage = "input",
    ) -> GuardResult:
        timer = Timer()
        if len(text) > self.max_chars:
            return self.result(
                Verdict.BLOCK,
                timer,
                stage=stage,
                reasons=["safety.input_too_long"],
            )
        label, cats = self.judge(text, kind)
        verdict = {"safe": Verdict.ALLOW, "unsafe": Verdict.BLOCK}.get(
            label, Verdict.FLAG
        )
        reasons = [f"safety.{slug(c)}" for c in cats]
        if label == "unparsed":
            reasons.append("safety.unparsed")
        return self.result(
            verdict,
            timer,
            stage=stage,
            reasons=reasons,
            scores={"unsafe": {"safe": 0.0, "unsafe": 1.0}.get(label, 0.5)},
        )
