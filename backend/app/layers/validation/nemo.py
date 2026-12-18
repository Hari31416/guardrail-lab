"""Output rails with NVIDIA NeMo Guardrails.

NeMo describes rails in Colang and YAML under nemo_config/. Two output rails run here.
`check output leaks` is a plain Python action. `self check output` asks the model, through
the gateway, whether the reply breaks a short policy, which costs one model call per check.
Set self_check to False to run only the Python rail.
"""

from __future__ import annotations

import asyncio
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.config import ROOT
from app.core.contracts import GuardResult, Verdict
from app.core.registry import REGISTRY
from app.layers.gateway.setup import read_env

logger = logging.getLogger(__name__)
CONFIG_DIR = Path(__file__).parent / "nemo_config"


@lru_cache(maxsize=2)
def _rails(base_url: str, api_key: str, self_check: bool) -> Any:
    from nemoguardrails import LLMRails, RailsConfig

    config = RailsConfig.from_path(str(CONFIG_DIR))
    config.models[0].parameters = {"base_url": base_url, "api_key": api_key}
    if not self_check:
        config.rails.output.flows = ["check output leaks"]
    return LLMRails(config)


@REGISTRY.register("validation", "nemo_guardrails")
class NeMoValidator(BaseAdapter):
    layer = "validation"
    name = "nemo_guardrails"
    version = "1"

    def __init__(self, self_check: bool = True, base_url: str | None = None) -> None:
        env = read_env(ROOT / ".env")
        url = base_url or f"http://localhost:{env.get('LITELLM_PORT', '4000')}/v1"
        key = env.get("GATEWAY_KEY_GUARD_LITELLM", "")
        self._rails = _rails(url, key, self_check)

    def validate(
        self,
        output: str,
        *,
        schema: dict[str, Any] | None = None,
        context: list[str] | None = None,
    ) -> GuardResult:
        timer = Timer()
        if not output.strip():
            return self.result(
                Verdict.BLOCK,
                timer,
                stage="output",
                reasons=["validation.empty_output"],
            )
        result = asyncio.run(
            self._rails.check_async(
                messages=[
                    {"role": "user", "content": "(question omitted)"},
                    {"role": "assistant", "content": output},
                ]
            )
        )
        blocked = str(result.status).lower().endswith("blocked")
        rail = re.sub(r"\s+", "_", str(getattr(result, "rail", "") or "rail").strip())
        return self.result(
            Verdict.BLOCK if blocked else Verdict.ALLOW,
            timer,
            stage="output",
            reasons=[f"validation.{rail}"] if blocked else [],
        )
