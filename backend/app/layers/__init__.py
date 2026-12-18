"""Layer packages. Each layer has a base.py with its Protocol and one file per adapter."""

from __future__ import annotations


def load_builtin() -> None:
    """Import the always-available fake adapters so they register themselves."""
    from app.layers.audit import fake as _audit  # noqa: F401
    from app.layers.gateway import fake as _gateway  # noqa: F401
    from app.layers.gateway import openai_compat as _openai_compat  # noqa: F401
    from app.layers.injection import fake as _injection  # noqa: F401
    from app.layers.pii import fake as _pii  # noqa: F401
    from app.layers.policy import fake as _policy  # noqa: F401
    from app.layers.safety import fake as _safety  # noqa: F401
    from app.layers.validation import fake as _validation  # noqa: F401

    from app.core.registry import REGISTRY

    # Adapters that need heavy libraries load only when someone asks for them.
    for name, cls in {
        "presidio": "presidio_adapter:PresidioPII",
        "gliner": "gliner_adapter:GlinerPII",
        "indicner": "indicner_adapter:IndicNERPII",
        "composite": "composite:CompositePII",
    }.items():
        REGISTRY.register_lazy("pii", name, f"app.layers.pii.{cls}")

    for layer, adapters in {
        "safety": {
            "qwen3guard": "qwen3guard:Qwen3GuardSafety",
            "llm_judge": "llm_judge:LLMJudgeSafety",
        },
        "injection": {
            "deberta_v2": "deberta:DebertaInjection",
            "qwen3guard_jailbreak": "qwen3guard_jailbreak:Qwen3GuardJailbreak",
        },
    }.items():
        for name, cls in adapters.items():
            REGISTRY.register_lazy(layer, name, f"app.layers.{layer}.{cls}")

    for name, cls in {
        "guardrails_ai": "guardrails_ai:GuardrailsAIValidator",
        "nemo_guardrails": "nemo:NeMoValidator",
    }.items():
        REGISTRY.register_lazy("validation", name, f"app.layers.validation.{cls}")

    for name, cls in {
        "opa": "opa:OPAPolicy",
        "casbin": "casbin_adapter:CasbinPolicy",
    }.items():
        REGISTRY.register_lazy("policy", name, f"app.layers.policy.{cls}")

    for name, cls in {
        "postgres": "postgres:PostgresAudit",
        "langfuse": "langfuse:LangfuseAudit",
    }.items():
        REGISTRY.register_lazy("audit", name, f"app.layers.audit.{cls}")
