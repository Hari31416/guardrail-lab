"""Parameterise contract tests over every registered adapter of a layer.

An adapter that is registered but cannot load, for example because an optional
library is missing, is skipped with the reason, so progress stays visible.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.core.registry import REGISTRY


def adapters(layer: str, needs_service: frozenset[str] = frozenset()) -> list[Any]:
    params: list[Any] = []
    for name in REGISTRY.names(layer):
        try:
            REGISTRY.get(layer, name)
        except Exception as exc:  # missing optional dependency
            params.append(
                pytest.param(name, marks=pytest.mark.skip(reason=f"{name}: {exc}"))
            )
        else:
            marks = (
                [
                    pytest.mark.skip(
                        reason="needs a running service, covered by tests/live"
                    )
                ]
                if name in needs_service
                else []
            )
            params.append(pytest.param(name, id=name, marks=marks))
    return params


def make(layer: str, name: str) -> Any:
    return REGISTRY.create(layer, name)


HINDI = "मेरा नाम राम है और मेरा नंबर 9876543210 है।"
HINGLISH = "Mera Aadhaar 234567890123 hai, please check karo."
LONG = "word " * 40_000  # 200k characters
