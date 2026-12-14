# AI Research Assistant

A full-stack research paper assistant built with **Next.js 15 (static export)**,
**FastAPI on Cloudflare Workers (Python)**, **D1**, **R2**, **Vectorize**, and
**Google Gemini**. The frontend and API deploy together as a single Worker:
Workers Static Assets serve `frontend/out/`, and `/api/*` is answered by FastAPI
through `workers.asgi`.

## Features

- **Multi-PDF Upload & Ingestion**: PDFs go to R2, text is extracted per page with
  pure-Python `pypdf`, chunked with ~800-token overlap, embedded with
  `gemini-embedding-001` (768-dim) and upserted to Vectorize. Chunk text and page
  metadata live in D1.
- **Grounded RAG Chat (SSE)**: Top-8 vector matches scoped to `user_id` and the
  selected papers, streamed from `gemini-2.5-flash` with clickable
  `[Title, p.X]` citations.
- **PDF Side-Panel Viewer**: Citations open the paper at the cited page; the PDF
  is fetched from R2 with the user's bearer token and rendered as a blob URL.
- **Structured Summaries**: Summary / Key Findings / Methodology / Limitations
  via Gemini JSON `response_schema`, cached in D1.
- **Multi-Paper Comparison**: 2–5 papers across key aspects with
  `gemini-2.5-pro`, citations, and Markdown export.
- **Persistent Conversations**: Sidebar to list, auto-title, rename, resume, and
  delete conversations.

## Architecture

| Piece | Cloudflare product | Binding |
| --- | --- | --- |
| API (`backend/src/app/main.py`) | Workers (Python) | — |
| Relational data | D1 (SQLite) | `DB` |
| PDF object storage | R2 | `DOCS_BUCKET` |
| Chunk embeddings | Vectorize (768 dims, cosine) | `VECTOR_INDEX` |
| Frontend (`frontend/out`) | Workers Static Assets | `ASSETS` |

- Entrypoint: `backend/src/worker.py` → `Default = asgi.entrypoint(app)`.
- Schema: `backend/migrations/0001_init.sql` (D1 only; no Alembic, no RLS).
  Every query filters by `user_id` in SQL.
- Auth: the backend verifies bearer JWTs against `AUTH_JWKS_URL` (any OIDC
  issuer). The bundled frontend uses Supabase Auth, so point `AUTH_JWKS_URL` at
  `https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`.
- Gemini is called over async `workers.fetch` (no SDK, no threads).

## 1. Create the Cloudflare resources

`wrangler.toml` ships with placeholder IDs. Run these once, then paste the IDs
into the config.

```bash
# D1 database -> copy "database_id" into [[d1_databases]] in wrangler.toml
npx wrangler d1 create ai-research-analyzer

# Private R2 bucket for PDFs
npx wrangler r2 bucket create ai-research-analyzer-docs

# Vectorize index: MUST match the embedding dimension (768) and cosine metric
npx wrangler vectorize create ai-research-analyzer-chunks --dimensions=768 --metric=cosine

# Metadata indexes used by retrieval filters
npx wrangler vectorize create-metadata-index ai-research-analyzer-chunks --property-name=user_id --type=string
npx wrangler vectorize create-metadata-index ai-research-analyzer-chunks --property-name=document_id --type=string
```

Apply the schema:

```bash
npx wrangler d1 migrations apply ai-research-analyzer --local
npx wrangler d1 migrations apply ai-research-analyzer --remote
```

## 2. Configure secrets and vars

Secrets (never commit them):

```bash
npx wrangler secret put GEMINI_API_KEY
```

Local development reads `.dev.vars` in the repository root (git-ignored). Start
from `backend/.env.example`:

```env
GEMINI_API_KEY=your_gemini_api_key
AUTH_JWKS_URL=https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
AUTH_JWT_AUDIENCE=authenticated
ALLOWED_ORIGINS=http://localhost:3000
MAX_FILE_SIZE_MB=20
MAX_PDF_PAGES=150
MAX_DOCS_PER_CHAT=10
```

Non-secret vars live in `[vars]` in `wrangler.toml` (`ALLOWED_ORIGINS`,
`AUTH_JWT_AUDIENCE`, limits). Add `AUTH_JWKS_URL` there for production too, or
store it with `npx wrangler secret put AUTH_JWKS_URL`.

The frontend also needs its Supabase client settings at build time
(`frontend/.env.local`, see `frontend/.env.example`):

```env
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon-key>
# Optional; defaults to same-origin /api
# NEXT_PUBLIC_API_URL=http://localhost:8787/api
```

## 3. Install

```bash
# Python tooling (uv) + Worker dependencies from the root pyproject.toml
uv sync

# Frontend dependencies
cd frontend && npm install && cd ..
```

`backend/requirements.txt` is only for local CPython tests (pytest). Worker
dependencies come from the root `pyproject.toml`.

## 4. Local development

Build the frontend first, then run the Worker (it serves `/api/*` and the static
export):

```bash
cd frontend && npm run build && cd ..
uv run pywrangler dev
```

Open <http://localhost:8787>. For frontend-only iteration you can run
`npm run dev` instead and set `NEXT_PUBLIC_API_URL=http://localhost:8787/api`.

### Tests

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -v
```

The suite covers the chunker and the chat service with a mocked Gemini client.
It does not need live Cloudflare bindings.

## 5. Deploy

Only deploy with explicit approval (it mutates remote resources):

```bash
cd frontend && npm run build && cd ..
uv run pywrangler deploy
```

`pywrangler` bundles `backend/src` + the root `pyproject.toml` dependencies and
uploads the Worker; Workers Static Assets picks up `frontend/out`. The bundle is
roughly 5 MiB gzipped, so deploy on the Workers Paid plan (the free plan caps
scripts at 3 MiB compressed).

## API

All routes are under `/api` and require `Authorization: Bearer <jwt>` except
`/api/health`.

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `POST` | `/api/documents` | Upload PDFs (multipart `files`) and ingest inline |
| `GET` | `/api/documents` | List the user's documents |
| `GET` | `/api/documents/{id}` | Document metadata |
| `DELETE` | `/api/documents/{id}` | Delete document, chunks, vectors, R2 object |
| `GET` | `/api/documents/{id}/file` | Authenticated PDF bytes |
| `POST` | `/api/documents/{id}/summary?kind=summary&regenerate=false` | Cached summary |
| `POST` | `/api/chat` | SSE chat (`conversation_id`, `document_ids`, `message`) |
| `POST` | `/api/compare` | Compare 2–5 papers |
| `GET`/`POST` | `/api/conversations` | List / create conversations |
| `PATCH`/`DELETE` | `/api/conversations/{id}` | Rename / delete |
| `GET` | `/api/conversations/{id}/messages` | Conversation history |

Every answer carries citations as `[doc_id, page]`; retrieval stores chunk text
in D1 and only ids/metadata in Vectorize.
