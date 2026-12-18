"""The same decision table must pass on every engine."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
import yaml

from app.core.config import ROOT
from app.core.contracts import PolicyRequest, Verdict
from app.core.registry import REGISTRY
from app.layers.policy.rules import APPROVAL

TABLE = yaml.safe_load((ROOT / "config" / "policy" / "decisions.yaml").read_text())


def _opa_up() -> bool:
    try:
        return httpx.get("http://localhost:8181/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


ENGINES = [
    "casbin",
    pytest.param(
        "opa",
        marks=[
            pytest.mark.live,
            pytest.mark.skipif(not _opa_up(), reason="OPA is not running"),
        ],
    ),
]


@pytest.fixture(scope="module")
def engines() -> dict[str, Any]:
    return {}


def engine(engines: dict[str, Any], name: str) -> Any:
    if name not in engines:
        engines[name] = REGISTRY.create("policy", name)
    return engines[name]


@pytest.mark.parametrize("name", ENGINES)
@pytest.mark.parametrize("row", TABLE, ids=lambda r: r["id"])
def test_decision_table(
    name: str, row: dict[str, Any], engines: dict[str, Any]
) -> None:
    res = engine(engines, name).decide(PolicyRequest(**row["request"]))
    assert res.verdict == Verdict(row["verdict"]), res.reasons
    expected = row.get("reasons", [])
    if row.get("approval"):
        expected = [APPROVAL]
    assert res.reasons == expected
    assert res.stage == "tool_args"
