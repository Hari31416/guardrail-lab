"""Load the shared policy files. Both engines start from these."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.core.config import ROOT

POLICY_DIR = ROOT / "config" / "policy"
APPROVAL = "policy.approval_required"


def load_rules(path: Path | None = None) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(
        (path or POLICY_DIR / "rules.yaml").read_text()
    )
    return data


def load_catalog(path: Path | None = None) -> dict[str, dict[str, str]]:
    data = yaml.safe_load((path or POLICY_DIR / "catalog.yaml").read_text())
    tables: dict[str, dict[str, str]] = data["tables"]
    return tables
