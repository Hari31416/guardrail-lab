.PHONY: results api api-ui frontend governance promptfoo setup up down logs test format check demo demos bench ollama-up ollama-pull status frontend

LAYER ?= pii
ADAPTER ?=

setup:                       ## install backend dependencies
	cd backend && uv sync
	@test -f .env || cp .env.example .env

up:                          ## start Postgres with pgvector and OPA
	docker compose --env-file .env -f infra/docker-compose.yml up -d
down:
	docker compose --env-file .env -f infra/docker-compose.yml down
logs:
	docker compose --env-file .env -f infra/docker-compose.yml logs -f --tail=50

test:                        ## contract tests, offline
	cd backend && uv run pytest
test-live:                   ## live gateway tests, tiny token volume, needs `make up`
	cd backend && uv run pytest tests/live -m live
gateway-setup:               ## create role keys on both gateways, written to .env
	cd backend && uv run python -m app.layers.gateway.setup litellm && uv run python -m app.layers.gateway.setup bifrost
seed:                        ## create tables, load synthetic customers and documents
	cd backend && uv run python -m app.target.seed
api:                         ## run the target app on :8000
	cd backend && uv run uvicorn app.api.main:app --port 8000
api-ui:                      ## API for the frontend: demo debug routes on, fast guard stack. STACK=balanced to change
	cd backend && GUARDRAIL_PROFILE=fake GUARDRAIL_STACK=$(or $(STACK),fast) uv run uvicorn app.api.main:app --port 8000
frontend:                    ## run the Vite dev server on :5173, needs make api-ui
	cd frontend && pnpm install --frozen-lockfile && pnpm dev
attacks:                     ## attack set, about 10k tokens. make attacks PROFILE=balanced for guards
	cd backend && uv run python -m app.redteam.run_baseline $(if $(PROFILE),--profile $(PROFILE),)
pii-eval:                    ## precision and recall of PII adapters on the synthetic set
	cd backend && uv run python -m app.evalset.pii --adapter presidio --adapter gliner --adapter indicner --adapter composite
guard-eval:                  ## safety, injection and validation adapters on labelled cases (needs Ollama)
	cd backend && uv run python -m app.evalset.guard --safety qwen3guard:size=0.6b --safety qwen3guard:size=4b --safety llm_judge --injection deberta_v2 --injection qwen3guard_jailbreak:size=0.6b --injection qwen3guard_jailbreak:size=4b --validation guardrails_ai --validation nemo_guardrails:self_check=false --validation nemo_guardrails
policy-test:                 ## Rego unit tests, run in the OPA image
	docker run --rm -v $(PWD)/infra/opa/policies:/policies:ro openpolicyagent/opa:latest-static test /policies -v
results:                     ## render every stored eval result into docs/results.md
	cd backend && uv run python -m app.evalset.summary
governance:                  ## risk register and inventory match the repo, then eval gates
	cd backend && uv run python -m app.governance.check && uv run python -m app.governance.gates
promptfoo:                   ## small suite against a running API (GUARDRAIL_STACK=fast make api)
	cd evals/promptfoo && npx --yes promptfoo@latest eval -c promptfooconfig.yaml -o ../results/promptfoo-fast.json --no-cache --no-share
format:
	cd backend && uv run black app tests
check:                       ## formatting, types, tests
	cd backend && uv run black --check app tests && uv run mypy && uv run pytest

demo:                        ## make demo LAYER=pii [ADAPTER=fake]
	cd backend && uv run python -m app.demo --layer $(LAYER) $(if $(ADAPTER),--adapter $(ADAPTER),) $(VERBOSE)
demos:                       ## every layer, every adapter
	@for l in gateway pii safety injection validation policy audit; do cd backend && uv run python -m app.demo --layer $$l; cd ..; done

ollama-up:                   ## serve guard models locally
	OLLAMA_KEEP_ALIVE=10m OLLAMA_MAX_LOADED_MODELS=3 ollama serve
ollama-pull:
	ollama pull hf.co/mradermacher/Qwen3Guard-Gen-0.6B-GGUF:Q8_0
	ollama pull hf.co/mradermacher/Qwen3Guard-Gen-4B-GGUF:Q4_K_M

bench:                       ## compute benchmark, see bench/README.md
	cd bench && uv run python run.py
