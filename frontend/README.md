# Guardrail lab frontend

Minimal React and TypeScript interface for the `guardrail-lab` FastAPI backend.

## Prerequisites

- Node.js and `pnpm`
- Running backend API on `http://localhost:8000`

## Run locally

Install dependencies and start the Vite dev server:

```bash
cd frontend
pnpm install
pnpm dev
```

Or from the repository root:

```bash
make frontend
```

Vite proxies `/api` requests to `http://localhost:8000`. Open the URL printed by Vite in your browser.

## Build and type check

```bash
cd frontend
pnpm exec tsc --noEmit
pnpm build
```

## Notes

- The Layer inspector route calls `/api/debug/layers`, which requires a demo profile such as `GUARDRAIL_PROFILE=fake`.
- First calls to model-backed adapters can take several seconds while models load.
