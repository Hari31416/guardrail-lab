"""Reversible tokenisation. The vault lives in memory for one conversation turn.

Values are swapped for tokens such as <IN_MOBILE_1> before text goes to a model
or a log. The same value always gets the same token inside one vault. The vault is
never serialised and has no repr that shows values.
"""

from __future__ import annotations

import re

from app.core.contracts import Entity
from app.layers.pii.common import merge

_TOKEN = re.compile(r"<[A-Z_]+_\d+>")


class Vault:
    def __init__(self) -> None:
        self._by_value: dict[tuple[str, str], str] = {}
        self._by_token: dict[str, str] = {}
        self._counts: dict[str, int] = {}

    def __repr__(self) -> str:
        return f"Vault(tokens={len(self._by_token)})"

    def __len__(self) -> int:
        return len(self._by_token)

    def protect(self, text: str, entities: list[Entity]) -> str:
        out = text
        for e in reversed(merge(entities)):
            value = text[e.start : e.end]
            key = (e.type, value)
            token = self._by_value.get(key)
            if token is None:
                n = self._counts.get(e.type, 0) + 1
                self._counts[e.type] = n
                token = f"<{e.type}_{n}>"
                self._by_value[key] = token
                self._by_token[token] = value
            out = out[: e.start] + token + out[e.end :]
        return out

    def restore(self, text: str) -> str:
        """Put original values back. Tokens this vault did not issue stay as they are."""
        return _TOKEN.sub(lambda m: self._by_token.get(m.group(0), m.group(0)), text)
