"""Create one virtual key per role on a gateway and store them in .env.

    python -m app.layers.gateway.setup litellm|bifrost

Keys are shown only by the gateway at creation. They are written straight to the
ignored .env file and never printed.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from app.core.config import ROOT
from app.layers.gateway.admin import GatewayAdmin
from app.layers.gateway.bifrost_admin import BifrostAdmin
from app.layers.gateway.litellm_admin import LiteLLMAdmin

logger = logging.getLogger(__name__)

# role -> (allowed models, budget in illustrative dollars per 30 days, requests per minute)
ROLES: dict[str, tuple[list[str], float, int]] = {
    "analyst": (["gpt-oss-120b"], 5.0, 60),
    "support": (["gpt-oss-120b", "gpt-oss-120b-priority"], 5.0, 60),
    "viewer": (["gpt-oss-120b"], 1.0, 10),
    # Used by guard adapters that call a model, so they are not held to a user's rate.
    "guard": (["gpt-oss-120b"], 5.0, 300),
}


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, _, v = line.partition("=")
                values[k.strip()] = v.strip()
    return values


def set_env(path: Path, name: str, value: str) -> None:
    lines = path.read_text().splitlines() if path.exists() else []
    out = [f"{name}={value}" if line.startswith(f"{name}=") else line for line in lines]
    if not any(line.startswith(f"{name}=") for line in lines):
        out.append(f"{name}={value}")
    path.write_text("\n".join(out) + "\n")


# Bifrost spells a model as "<provider>/<model>". The priority alias is a second
# provider that points at the same deployment.
BIFROST_MODELS = {
    "gpt-oss-120b": "azure-oss/gpt-oss-120b",
    "gpt-oss-120b-priority": "azure-priority/gpt-oss-120b",
}


def setup_roles(
    admin: GatewayAdmin,
    prefix: str,
    env_path: Path,
    model_names: dict[str, str] | None = None,
) -> list[str]:
    created: list[str] = []
    for role, (logical, budget, rpm) in ROLES.items():
        models = [(model_names or {}).get(m, m) for m in logical]
        alias = f"{prefix}-{role}"
        admin.delete_key(alias)  # idempotent: replace any earlier key with this alias
        key = admin.generate_key(
            alias=alias,
            models=models,
            max_budget=budget,
            budget_duration="30d",
            rpm_limit=rpm,
            role=role,
        )
        set_env(env_path, f"GATEWAY_KEY_{role.upper()}_{prefix.upper()}", key.secret)
        created.append(alias)
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gateway", choices=["litellm", "bifrost"])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    env_path = ROOT / ".env"
    env = read_env(env_path)
    if args.gateway == "litellm":
        base = f"http://localhost:{env.get('LITELLM_PORT', '4000')}"
        admin: GatewayAdmin = LiteLLMAdmin(base, env["LITELLM_MASTER_KEY"])
        names = None
    else:
        base = f"http://localhost:{env.get('BIFROST_PORT', '8080')}"
        bifrost = BifrostAdmin(
            base, env["BIFROST_ADMIN_USER"], env["BIFROST_ADMIN_PASSWORD"]
        )
        bifrost.bootstrap(
            env["BIFROST_SETUP_TOKEN"], env["OPENAI_BASE_URL"], env["OPENAI_API_KEY"]
        )
        admin, names = bifrost, BIFROST_MODELS
    for alias in setup_roles(admin, args.gateway, env_path, names):
        logger.info("created key %s", alias)


if __name__ == "__main__":
    main()
