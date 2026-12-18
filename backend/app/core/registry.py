"""Adapter registry.

Adapters register under a layer and a name. Real adapters import heavy libraries,
so they register lazily by import path and load only when a profile asks for them.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

LAYERS = ("gateway", "pii", "safety", "injection", "validation", "policy", "audit")


class AdapterNotFound(KeyError):
    pass


class Registry:
    def __init__(self) -> None:
        self._eager: dict[str, dict[str, type[Any]]] = {layer: {} for layer in LAYERS}
        self._lazy: dict[str, dict[str, str]] = {layer: {} for layer in LAYERS}
        self._builtin_loaded = False

    def register(self, layer: str, name: str) -> Callable[[type[Any]], type[Any]]:
        def decorator(cls: type[Any]) -> type[Any]:
            self._eager[layer][name] = cls
            return cls

        return decorator

    def register_lazy(self, layer: str, name: str, target: str) -> None:
        """target is 'package.module:ClassName'."""
        self._lazy[layer][name] = target

    def _load_builtin(self) -> None:
        if not self._builtin_loaded:
            self._builtin_loaded = True
            from app.layers import load_builtin

            load_builtin()

    def names(self, layer: str) -> list[str]:
        self._load_builtin()
        return sorted(set(self._eager[layer]) | set(self._lazy[layer]))

    def get(self, layer: str, name: str) -> type[Any]:
        self._load_builtin()
        if name in self._eager[layer]:
            return self._eager[layer][name]
        target = self._lazy[layer].get(name)
        if target is None:
            raise AdapterNotFound(
                f"{layer}: no adapter named {name!r}. Known: {self.names(layer)}"
            )
        module_name, _, class_name = target.partition(":")
        module = importlib.import_module(module_name)
        cls: type[Any] = getattr(module, class_name)
        self._eager[layer][name] = cls
        return cls

    def create(self, layer: str, name: str, **settings: Any) -> Any:
        cls = self.get(layer, name)
        logger.debug("creating %s adapter %s", layer, name)
        return cls(**settings)


REGISTRY = Registry()


def parse_spec(spec: str) -> tuple[str, dict[str, Any]]:
    """`qwen3guard:size=4b,flag=true` becomes ("qwen3guard", {"size": "4b", "flag": True})."""
    name, _, rest = spec.partition(":")
    kwargs: dict[str, Any] = {}
    for part in filter(None, rest.split(",")):
        k, _, v = part.partition("=")
        kwargs[k] = {"true": True, "false": False}.get(v.lower(), v)
    return name, kwargs
