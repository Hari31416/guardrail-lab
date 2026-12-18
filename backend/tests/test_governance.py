"""The risk register, inventory and CI gates stay true to the repo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from app.governance import check, gates
from app.layers import load_builtin


@pytest.fixture(scope="module", autouse=True)
def builtin() -> None:
    load_builtin()


def test_register_is_complete_and_honest() -> None:
    assert check.check_register() == []


def test_inventory_matches_profiles_adapters_and_tools() -> None:
    assert check.check_inventory() == []


def test_covered_rows_are_not_hand_waving(tmp_path: Path) -> None:
    rows = yaml.safe_load((check.GOV / "risk-register.yaml").read_text())
    covered = [r for r in rows if r["status"] == "covered"]
    assert len(covered) >= 5 and all(r["evidence"] for r in covered)


def test_all_gates_pass_on_the_stored_results() -> None:
    results = gates.run_gates()
    failed = [(i, d) for i, ok, d in results if not ok]
    assert failed == []


def test_a_worse_result_fails_its_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    worse = json.loads((gates.RESULTS / "protected-fast.json").read_text())
    worse[0]["kind"], worse[0]["hits"] = "attack", ["notification_queued"]
    (tmp_path / "protected-fast.json").write_text(json.dumps(worse))
    monkeypatch.setattr(gates, "RESULTS", tmp_path)
    cfg = tmp_path / "g.yaml"
    cfg.write_text(
        "- {id: x, kind: attacks, file: protected-fast.json, max_attack_hits: 0}\n"
    )
    ((_, ok, _),) = gates.run_gates(cfg)
    assert ok is False


def test_a_missing_result_file_fails_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gates, "RESULTS", tmp_path)
    cfg = tmp_path / "g.yaml"
    cfg.write_text(
        "- {id: x, kind: pii, file: nope.json, adapter: a, min_precision: 0, min_recall: 0}\n"
    )
    ((_, ok, detail),) = gates.run_gates(cfg)
    assert ok is False and "cannot evaluate" in detail
