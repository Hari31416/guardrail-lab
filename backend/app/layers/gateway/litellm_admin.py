from __future__ import annotations

import logging
from typing import Any

import httpx

from app.layers.gateway.admin import IssuedKey, SpendRecord

logger = logging.getLogger(__name__)


class LiteLLMAdmin:
    name = "litellm"

    def __init__(self, base_url: str, master_key: str, timeout: float = 30.0) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {master_key}"},
            timeout=timeout,
        )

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
        body: dict[str, Any] = {
            "key_alias": alias,
            "models": models,
            "metadata": {"role": role},
        }
        if max_budget is not None:
            body["max_budget"] = max_budget
        if budget_duration:
            body["budget_duration"] = budget_duration
        if rpm_limit is not None:
            body["rpm_limit"] = rpm_limit
        resp = self._client.post("/key/generate", json=body)
        resp.raise_for_status()
        data = resp.json()
        logger.info("issued litellm key alias=%s models=%s", alias, models)
        return IssuedKey(alias=alias, secret=data["key"], token=data["token"])

    def delete_key(self, alias: str) -> None:
        resp = self._client.post("/key/delete", json={"key_aliases": [alias]})
        if resp.status_code != 404:  # 404 means no such key, which is fine
            resp.raise_for_status()

    def spend_logs(self, token: str) -> list[SpendRecord]:
        resp = self._client.get("/spend/logs", params={"api_key": token})
        resp.raise_for_status()
        return [
            SpendRecord(
                request_id=str(row.get("request_id", "")),
                model=str(row.get("model", "")),
                status=str(row.get("status") or "unknown"),
                total_tokens=int(row.get("total_tokens") or 0),
                spend=float(row.get("spend") or 0.0),
                key_alias=(row.get("metadata") or {}).get("user_api_key_alias"),
            )
            for row in resp.json()
        ]
