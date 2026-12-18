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

## Ingestion scan

The third page runs the upload scan as a dry run. It chunks the pasted text and shows each chunk's verdict per injection detector side by side. Nothing is stored. It uses `POST /api/debug/ingest-scan`, which is available only in demo profiles.
