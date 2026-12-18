from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.layers.gateway.admin import IssuedKey, SpendRecord

logger = logging.getLogger(__name__)

# Bifrost names a model "<provider>/<model>". The two custom providers below point
# at the same upstream deployment, which gives us a second model to test allowlists.
PROVIDERS = ("azure-oss", "azure-priority")

_DURATION = {"day": "1d", "month": "1M"}


class BifrostAdmin:
    name = "bifrost"

    def __init__(
        self, base_url: str, username: str, password: str, timeout: float = 30.0
    ) -> None:
        self._base = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._client = httpx.Client(
            base_url=self._base, auth=(username, password), timeout=timeout
        )

    def bootstrap(
        self, setup_token: str, upstream_base: str, upstream_key: str
    ) -> None:
        """One time setup of a fresh Bifrost.

        Turns on dashboard auth, stops it storing prompt content, and registers the
        upstream as OpenAI compatible custom providers. Safe to run again.
        """
        if self._client.get("/api/providers").status_code == 401:
            self._enable_auth(setup_token)
        root = re.sub(r"/v1/?$", "", upstream_base.rstrip("/"))
        listed = self._client.get("/api/providers").json()["providers"]
        existing = {p["name"] for p in listed}
        for name in PROVIDERS:
            if name in existing:
                continue
            body = {
                "provider": name,
                "keys": [],
                "network_config": {
                    "base_url": root,
                    "default_request_timeout_in_seconds": 60,
                },
                "custom_provider_config": {
                    "base_provider_type": "openai",
                    "allowed_requests": {"chat_completion": True},
                },
            }
            self._client.post("/api/providers", json=body).raise_for_status()
            # Keys given inside the create call are dropped, so add them separately.
            self._client.post(
                f"/api/providers/{name}/keys",
                json={
                    "name": f"{name}-key",
                    "value": upstream_key,
                    "models": ["*"],
                    "weight": 1.0,
                },
            ).raise_for_status()
            logger.info("registered bifrost provider %s", name)

        self._ensure_pricing()

    def _ensure_pricing(self) -> None:
        """Custom providers have no catalog price, so budgets would never trip.
        These per token prices are illustrative, matching infra/litellm/config.yaml."""
        name = "gpt-oss-120b illustrative price"
        listed = self._client.get("/api/governance/pricing-overrides")
        if listed.status_code == 200 and name in listed.text:
            return
        self._client.post(
            "/api/governance/pricing-overrides",
            json={
                "name": name,
                "scope_kind": "global",
                "match_type": "exact",
                "pattern": "gpt-oss-120b",
                "request_types": ["chat_completion"],
                "patch": {
                    "input_cost_per_token": 0.00001,
                    "output_cost_per_token": 0.00003,
                },
            },
        ).raise_for_status()

    def _enable_auth(self, setup_token: str) -> None:
        headers = {"X-Bifrost-Setup-Token": setup_token}
        cfg = httpx.get(f"{self._base}/api/config", headers=headers, timeout=30)
        cfg.raise_for_status()
        data = cfg.json()
        client_config: dict[str, Any] = data["client_config"]
        client_config["disable_content_logging"] = True
        client_config["log_retention_days"] = 7
        body = {
            "client_config": client_config,
            "framework_config": data["framework_config"],
            "auth_config": {
                "admin_username": self._username,
                "admin_password": self._password,
                "is_enabled": True,
                # Inference is authenticated by the virtual key, not the admin login.
                "disable_auth_on_inference": True,
                "setup_token": setup_token,
            },
        }
        resp = httpx.put(
            f"{self._base}/api/config", json=body, headers=headers, timeout=30
        )
        resp.raise_for_status()
        logger.info("enabled bifrost dashboard auth")

    def _find(self, alias: str) -> dict[str, Any] | None:
        rows = (
            self._client.get("/api/governance/virtual-keys").json()["virtual_keys"]
            or []
        )
        return next((r for r in rows if r["name"] == alias), None)

    def generate_key(
        self,
        *,
        alias: str,
        models: list[str],
        max_budget: float | None = None,
        budget_duration: str | None = None,
        rpm_limit: int | None = None,
        role: str | None = None,
    ) -> IssuedKey:
        """`models` are Bifrost names such as "azure-oss/gpt-oss-120b"."""
        allowed: dict[str, list[str]] = {}
        for full in models:
            provider, _, model = full.partition("/")
            allowed.setdefault(provider, []).append(model)
        body: dict[str, Any] = {
            "name": alias,
            "description": f"role={role}" if role else "",
            "provider_configs": [
                {"provider": p, "allowed_models": m, "key_ids": ["*"]}
                for p, m in allowed.items()
            ],
            "is_active": True,
        }
        if max_budget is not None:
            body["budgets"] = [
                {
                    "max_limit": max_budget,
                    "reset_duration": _DURATION.get(budget_duration or "month", "1M"),
                }
            ]
        if rpm_limit is not None:
            body["rate_limit"] = {
                "request_max_limit": rpm_limit,
                "request_reset_duration": "1m",
            }
        resp = self._client.post("/api/governance/virtual-keys", json=body)
        resp.raise_for_status()
        vk = resp.json()["virtual_key"]
        logger.info("issued bifrost key alias=%s models=%s", alias, models)
        return IssuedKey(alias=alias, secret=vk["value"], token=vk["id"])

    def delete_key(self, alias: str) -> None:
        row = self._find(alias)
        if row is None:
            return
        resp = self._client.delete(f"/api/governance/virtual-keys/{row['id']}")
        if resp.status_code != 404:
            resp.raise_for_status()

    def spend_logs(self, token: str) -> list[SpendRecord]:
        resp = self._client.get(
            "/api/logs", params={"virtual_key_ids": token, "limit": 50}
        )
        resp.raise_for_status()
        out: list[SpendRecord] = []
        for row in resp.json().get("logs", []):
            usage = row.get("token_usage") or {}
            out.append(
                SpendRecord(
                    request_id=str(row.get("id", "")),
                    model=f"{row.get('provider', '')}/{row.get('model', '')}",
                    status=str(row.get("status") or "unknown"),
                    total_tokens=int(usage.get("total_tokens") or 0),
                    spend=float(row.get("cost") or 0.0),
                    key_alias=row.get("virtual_key_name"),
                )
            )
        return out
