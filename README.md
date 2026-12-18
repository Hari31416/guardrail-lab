# guardrail-lab

A bank support chatbot wrapped in swappable guardrail and governance layers, built only from open source tools and measured against Indian rules. It is a learning project. All data is synthetic, the test sets are small, and nothing here is legal advice.

The chatbot retrieves from documents, can run read only SQL, and can queue a customer message that a human must approve. Seven layers sit around it. Each layer has one interface and at least two adapters, and a YAML profile chooses which adapter runs, so swapping a tool is a config change.

| Layer | Job | Adapters |
| --- | --- | --- |
| Gateway | Role keys, rate limits, budgets | LiteLLM, Bifrost |
| PII | Find and tokenise or mask personal data | Presidio, GLiNER, IndicNER, composite |
| Safety | Unsafe request or reply | Qwen3Guard 0.6B and 4B, LLM judge |
| Injection | Text that gives the model orders | ProtectAI deberta v2, Qwen3Guard jailbreak category |
| Validation | Is the reply fit to show | Guardrails AI, NeMo Guardrails |
| Policy | May this role use this tool on this data for this purpose | OPA, Casbin |
| Audit | A record of every decision | Postgres, Langfuse over OpenTelemetry |

Also included: document ingestion with an injection scan and quarantine, a DPDP style erasure workflow, a risk register for the OWASP LLM Top 10 and Indian obligations, CI gates over the eval results, and a small web UI with a layer inspector and an ingestion scan page. An [agent skill](skills/adopt-guardrails/SKILL.md) turns the same approach into a guide for other projects.

## Quick start with a coding agent

The [adopt-guardrails skill](skills/adopt-guardrails/SKILL.md) guides a coding agent through adding guard layers and governance to your own LLM project. It lists the options per layer, helps you choose, and uses this repo as a worked example and a source of adapters. Point your agent to the raw skill file when asking it to make a project safer:

```txt
Use https://raw.githubusercontent.com/Hari31416/guardrail-lab/main/skills/adopt-guardrails/SKILL.md to add guardrails to this project.
```

You can also install the skill with the [skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add Hari31416/skills --skill adopt-guardrails
```

## Read first

- [Project overview](docs/overview.html), a standalone page covering what was built, why, results, compute and limits. Download and open it in a browser.
- [Results of every layer and tool](docs/results.md)
- [Implementation plan](docs/plan.md)
- [Compute, memory and latency](docs/compute.md)

Reports per phase: [baseline](docs/baseline-report.md), [PII](docs/pii-report.md), [safety, injection and validation](docs/guard-report.md), [policy](docs/policy-report.md), [audit and erasure](docs/audit-report.md), [governance and CI gates](docs/governance-report.md), [ingestion](docs/ingestion-report.md).

## What you need

- Docker, for Postgres with pgvector, OPA, LiteLLM and Bifrost
- Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node with pnpm
- [Ollama](https://ollama.com), for the Qwen3Guard models
- An OpenAI-compatible chat endpoint. The lab used `gpt-oss-120b` on Azure AI Foundry. Any compatible endpoint works if you change the model name in `config/`
- Optional: a Langfuse project for the Langfuse sink, and a Hugging Face token to download the gated IndicNER model

Memory is not a constraint. The local models need about 4 GB in the lean setup and 8 GB in the standard one.

## Run it

```sh
make setup                # install backend dependencies and create .env
# fill .env: chat endpoint and key, Postgres password, LiteLLM and Bifrost keys
make up                   # Postgres, OPA, LiteLLM, Bifrost
make seed                 # synthetic customers and documents
make gateway-setup        # role keys for both gateways, written to .env
make ollama-up            # in another terminal, then once: make ollama-pull
make api-ui               # API on :8000 with the demo routes on
make frontend             # UI on :5173
```

Some adapters need the optional dependency groups. Run `cd backend && uv sync --all-groups` for PII models and the validation frameworks.

## Try each layer alone

```sh
make demo LAYER=pii            # canned cases for one layer, every adapter side by side
make demos                     # every layer
make test                      # contract tests, offline
make attacks PROFILE=balanced  # the attack set against a guard profile, a few thousand tokens
make governance                # risk register, inventory and eval gates
make results                   # regenerate docs/results.md from stored results
```

The UI has three pages. Chat shows each guard decision per turn and the audit record. The layer inspector runs pasted text through several adapters side by side. The ingestion scan page shows which chunks of a document would be quarantined.

## Layout

```
backend/app/layers/    one folder per layer, one file per adapter
backend/app/pipeline.py   the guards applied at five trust boundaries
backend/app/target/    the chatbot, its tools, SQL classifier and ingestion
backend/app/governance/   erasure, register checker, CI gates
config/profiles/       fast, balanced, strict, fake
config/policy/         rules, data catalog and the decision table
governance/            risk register, inventory, runbook, consent and disclosure text
evals/                 attack sets, labelled sets and stored results
infra/                 docker compose, OPA policies, gateway config
frontend/              Vite, React, TypeScript, shadcn
```

## Honest limits

- Test sets hold tens of cases written by one person. The numbers show how the tools differ. They do not rate the tools in general.
- Hindi and Hinglish are weaker for every classifier. deberta flags most benign Hindi input.
- Roles come from request headers. There is no sign in.
- The default setup sends chat turns to a managed model and traces to a managed Langfuse project outside India. That is acceptable for synthetic data and not for real personal data. See the limits in the overview.
- Indian law section numbers are left out on purpose. Check timelines and obligations against the official text before relying on this.

## Security notes

`.env` holds keys and is ignored by git. Never commit it. The role headers and the demo routes are for a local lab and must not be exposed to a network.

## License

MIT. See [LICENSE](LICENSE). Third party models and tools keep their own licenses, so check them before reuse.
