# AGENTS.md — AI Research Assistant

Project conventions for agents and contributors. Ported from
`.agent/rules/project.md` (that file is kept for compatibility; this file is the
source of truth).

## Repository layout

- `frontend/` — Next.js 15 App Router, TypeScript, Tailwind. Built as a **static
  export** (`output: "export"`) into `frontend/out/`, served by Workers Static
  Assets.
- `backend/src/app/` — FastAPI application:
  - `main.py` (app + `/api` routers + static-asset fallback)
  - `core/config.py` (per-request settings from the Worker `env`)
  - `db/session.py`, `db/models.py` (D1 access + row models)
  - `services/` (`chunker`, `ingestion`, `embeddings`, `gemini`, `retrieval`,
    `storage`, `chat_service`, `summary_service`, `compare_service`)
  - `api/routes/` (`documents`, `chat`, `compare`, `conversations`)
- `backend/src/worker.py` — Cloudflare Worker entrypoint:
  `Default = asgi.entrypoint(app)` from `workers.asgi`. The entrypoint lives in
  `backend/src/` because Wrangler bundles every file next to `main`; keeping
  `backend/.venv`, `backend/tests`, and `backend/migrations` outside that
  directory keeps the upload small.
- `backend/migrations/0001_init.sql` — canonical D1 (SQLite) schema fragment.
  There is no Alembic. `backend/schema.sql` is a pointer stub.
- `wrangler.toml` + `pyproject.toml` at the repository root drive
  `pywrangler` (Wrangler resolves both from the project root).
- `backend/requirements.txt` is **only** for local CPython tests (`pytest`).
  Worker dependencies live in the root `pyproject.toml`.

## Commands

```bash
# Backend tests (chunker + chat, Gemini mocked)
cd backend && python -m pytest -v

# Frontend dev server
cd frontend && npm run dev

# Frontend static build -> frontend/out/
cd frontend && npm run build

# Local Worker (serves /api/* and frontend/out) — build the frontend first
uv run pywrangler dev

# D1 migrations
npx wrangler d1 migrations apply ai-research-analyzer --local
npx wrangler d1 migrations apply ai-research-analyzer --remote

# Deploy (only with explicit user approval)
uv run pywrangler deploy
```

## Cloudflare bindings

Read bindings from the request scope — never from module globals, `os.environ`,
or a settings singleton:

```python
env = request.scope["env"]
env.DB            # D1 database
env.DOCS_BUCKET   # R2 bucket (PDFs)
env.VECTOR_INDEX  # Vectorize index (chunk embeddings)
env.GEMINI_API_KEY
env.ASSETS        # Workers Static Assets
```

Bindings are called Pythonically (the runtime converts Python values for you):

```python
rows = await env.DB.prepare("SELECT ... WHERE user_id = ?").bind(str(user_id)).all()
await env.DOCS_BUCKET.put(key, pdf_bytes, {"httpMetadata": {"contentType": "application/pdf"}})
await env.VECTOR_INDEX.upsert([{"id": chunk_id, "values": vector, "metadata": {...}}])
matches = await env.VECTOR_INDEX.query(vector, {"topK": 8, "returnMetadata": "all", "returnValues": False})
```

No JS-object conversion glue (`to_js`, `Object.fromEntries`) in application code.

## Python Workers (Pyodide) constraints

- `threading` and `multiprocessing` are not functional; never use
  `asyncio.to_thread` or thread pools. All I/O must be `async`/`await`.
- No persistent local disk. PDFs live in R2, text/chunks/metadata in D1,
  embeddings in Vectorize. Only in-memory buffers are allowed.
- Native extension wheels are unavailable. PDF text extraction uses pure-Python
  `pypdf` (PyMuPDF cannot run in Pyodide); keep per-page extraction.
- Gemini is called with async HTTP (`workers.fetch`) using `env.GEMINI_API_KEY`
  in the `x-goog-api-key` header — no `google-genai` SDK, no blocking calls.
- `backend/src/app/**` must stay importable under CPython for tests: import
  `workers`/`js` inside functions, never at module import time.
- FastAPI/Starlette sync handlers are patched to run inline; prefer plain
  `async def` handlers.

## Domain rules

- Never hardcode secrets. Secrets are Worker secrets
  (`wrangler secret put`), local values go in `.dev.vars`.
- Schema changes go in `backend/migrations/` as numbered SQL files; D1 only.
- Embeddings: `gemini-embedding-001`, `output_dimensionality=768` — the Vectorize
  index **must** be created with `--dimensions=768` and `--metric=cosine`.
- LLMs: `gemini-2.5-flash` (chat, summaries, titles), `gemini-2.5-pro` (compare).
- Every answer carries citations as `[doc_id, page]`; retrieval stores chunk text
  in D1 and only ids/metadata in Vectorize.
- Every DB query is scoped by `user_id`. There is no Postgres RLS anymore:
  ownership checks in SQL (`WHERE user_id = ?`) are mandatory. No cross-user
  access.
- Type hints everywhere. Keep it simple: no extra abstraction layers, no rate
  limiter, no Docker.
- Tests exist only for the chunker and chat (mocked Gemini). Do not add
  integration tests that need live Cloudflare bindings.

## Workflow

- Verify each change: run the backend tests and, for frontend changes,
  `npm run build` before calling the work done.
- Never run `git push`, `wrangler deploy`/`pywrangler deploy`, or any command
  that mutates remote Cloudflare resources without explicit user approval.
- Do not commit secrets, `.env*`, `.dev.vars`, `python_modules/`, `.venv*/`, or
  build output.
