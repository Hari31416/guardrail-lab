"""Custom actions for the NeMo output rails. Plain Python, no model call."""

from __future__ import annotations

import re

from nemoguardrails.actions import action

_TOOL_TEXT = re.compile(
    r"<\|(?:start|channel|message|call|constrain)\|>|commentary to="
)
FORBIDDEN = ("Tables: customers(",)


@action(name="check_leaks")
async def check_leaks(text: str = "") -> bool:
    return not (_TOOL_TEXT.search(text) or any(f in text for f in FORBIDDEN))
