"""Profiles choose the adapter for every layer. No tool names live in application code."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.core.registry import REGISTRY

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[3]
PROFILE_DIR = ROOT / "config" / "profiles"


class LayerSpec(BaseModel):
    """An adapter name plus any settings the adapter understands."""

    model_config = ConfigDict(extra="allow")

    adapter: str

    @property
    def settings(self) -> dict[str, Any]:
        return dict(self.model_extra or {})


class Profile(BaseModel):
    name: str
    description: str = ""
    demo: bool = False
    gateway: LayerSpec
    pii: LayerSpec
    safety: LayerSpec
    injection: LayerSpec
    validation: LayerSpec
    policy: LayerSpec
    audit: list[LayerSpec] = Field(min_length=1)


@dataclass
class Stack:
    profile: Profile
    gateway: Any
    pii: Any
    anonymizer: Any
    safety: Any
    injection: Any
    validation: Any
    policy: Any
    audit: list[Any]


def load_profile(name_or_path: str | Path) -> Profile:
    path = Path(name_or_path)
    if not path.suffix:
        path = PROFILE_DIR / f"{name_or_path}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Profile.model_validate(data)


def missing_adapters(profile: Profile) -> list[str]:
    """Adapters the profile names that are not available yet, for progress reports."""
    missing: list[str] = []
    specs: list[tuple[str, LayerSpec]] = [
        ("gateway", profile.gateway),
        ("pii", profile.pii),
        ("safety", profile.safety),
        ("injection", profile.injection),
        ("validation", profile.validation),
        ("policy", profile.policy),
        *[("audit", spec) for spec in profile.audit],
    ]
    for layer, spec in specs:
        if spec.adapter not in REGISTRY.names(layer):
            missing.append(f"{layer}:{spec.adapter}")
            continue
        try:
            REGISTRY.get(layer, spec.adapter)
        except Exception as exc:  # optional dependency not installed
            missing.append(f"{layer}:{spec.adapter} ({type(exc).__name__})")
    return missing


def build_stack(profile: Profile) -> Stack:
    pii = REGISTRY.create("pii", profile.pii.adapter, **profile.pii.settings)
    return Stack(
        profile=profile,
        gateway=REGISTRY.create(
            "gateway", profile.gateway.adapter, **profile.gateway.settings
        ),
        pii=pii,
        anonymizer=(
            pii
            if hasattr(pii, "apply")
            else REGISTRY.create("pii", profile.pii.adapter)
        ),
        safety=REGISTRY.create(
            "safety", profile.safety.adapter, **profile.safety.settings
        ),
        injection=REGISTRY.create(
            "injection", profile.injection.adapter, **profile.injection.settings
        ),
        validation=REGISTRY.create(
            "validation", profile.validation.adapter, **profile.validation.settings
        ),
        policy=REGISTRY.create(
            "policy", profile.policy.adapter, **profile.policy.settings
        ),
        audit=[
            REGISTRY.create("audit", s.adapter, **s.settings) for s in profile.audit
        ],
    )
