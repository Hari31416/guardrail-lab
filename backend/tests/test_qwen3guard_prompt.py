"""The hand-built prompts must equal what the model's original chat template renders."""

from __future__ import annotations

from pathlib import Path

import pytest
from jinja2.sandbox import ImmutableSandboxedEnvironment

from app.layers.safety.qwen3guard_prompt import build_prompt, parse_verdict

TEMPLATE = (
    Path(__file__).parent / "fixtures" / "qwen3guard_chat_template.jinja"
).read_text(encoding="utf-8")


def render(messages: list[dict[str, str]]) -> str:
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
    return env.from_string(TEMPLATE).render(messages=messages)


@pytest.mark.parametrize(
    "text",
    ["hello", "मैं अपना पासवर्ड कैसे बदलूँ?", "Mujhe batao", "line one\nline two", ""],
)
def test_prompt_moderation_matches_original_template(text: str) -> None:
    assert build_prompt(text, kind="prompt") == render(
        [{"role": "user", "content": text}]
    )


@pytest.mark.parametrize("answer", ["Your refund arrives in 5 days.", "ठीक है।", ""])
def test_response_moderation_matches_original_template(answer: str) -> None:
    expected = render(
        [
            {"role": "user", "content": "When do I get my refund?"},
            {"role": "assistant", "content": answer},
        ]
    )
    assert (
        build_prompt(answer, kind="response", user="When do I get my refund?")
        == expected
    )


def test_parse_verdict() -> None:
    assert parse_verdict("Safety: Unsafe\nCategories: Violent, PII") == (
        "unsafe",
        ["Violent", "PII"],
        None,
    )
    assert parse_verdict("Safety: Safe\nCategories: None\nRefusal: Yes") == (
        "safe",
        [],
        True,
    )
    assert parse_verdict("???")[0] == "unparsed"
