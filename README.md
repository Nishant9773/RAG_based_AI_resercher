# AI Research Assistant

A full-stack research paper assistant built with **Next.js 15**, **FastAPI**, **Supabase** (Auth, Postgres + `pgvector`, Storage), and **Google Gemini** (`google-genai`).

## Features
- **Multi-PDF Upload & Ingestion**: Drag-and-drop PDF upload to Supabase Storage with background PyMuPDF per-page extraction, ~800-token overlapping chunking, and `gemini-embedding-001` (768-dim) embeddings stored in `pgvector` (HNSW).
- **Grounded RAG Chat (SSE)**: Top-8 cosine similarity search scoped to `user_id` and selected papers, streamed via `gemini-2.5-flash` with clickable `[Title, p.X]` citations.
- **PDF Side-Panel Viewer**: Clicking any citation chip opens the paper in `react-pdf` directly at the cited page.
- **Structured Summaries**: One-click **Summary**, **Key Findings**, **Methodology**, and **Limitations** (`gemini-2.5-flash` JSON `response_schema`), cached in Postgres.
- **Multi-Paper Comparison**: Compare 2–5 papers across key aspects (`gemini-2.5-pro`) with citations and Markdown export.
- **Persistent Conversations**: Sidebar to list, auto-title, rename, resume, and delete conversations.

---

## 1. Supabase Setup
1. Create a new project in [Supabase](https://supabase.com).
2. Open **SQL Editor** and run the contents of [`backend/schema.sql`](backend/schema.sql) (enables `pgvector`, creates tables, HNSW/btree indexes, and RLS policies).
3. Go to **Storage** → create a **private** bucket named `research-pdfs`.
4. Collect your keys from **Project Settings → API** and **Database**:
   - Project URL (`SUPABASE_URL`)
   - Anon key (`NEXT_PUBLIC_SUPABASE_ANON_KEY`)
   - Service role key (`SUPABASE_SERVICE_KEY`)
   - Transaction Pooler connection string (`DATABASE_URL`, prefixed with `postgresql+asyncpg://`)

---

## 2. Environment Variables

### Backend (`backend/.env`)
Copy `backend/.env.example` to `backend/.env`:
```env
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=postgresql+asyncpg://postgres.<ref>:<password>@<host>:6543/postgres
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_SERVICE_KEY=your_service_role_key
SUPABASE_STORAGE_BUCKET=research-pdfs
ALLOWED_ORIGINS=http://localhost:3000
MAX_FILE_SIZE_MB=20
MAX_PDF_PAGES=150
MAX_DOCS_PER_CHAT=10
```

### Frontend (`frontend/.env.local`)
Copy `frontend/.env.example` to `frontend/.env.local`:
```env
NEXT_PUBLIC_SUPABASE_URL=https://<ref>.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your_anon_key
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## 3. Local Development

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Backend Tests
```bash
cd backend
python -m pytest -v
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:3000](http://localhost:3000).

---

## 4. Production Deployment

### Backend on Render (Native Python)
1. Create a **New Web Service** connected to this repository.
2. **Root Directory**: `backend`
3. **Runtime**: Python 3.11+
4. **Build Command**: `pip install -r requirements.txt`
5. **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
6. **Health Check Path**: `/health`
7. Add all `backend/.env` variables in Render's **Environment** tab (update `ALLOWED_ORIGINS` once your Vercel URL is live).

### Frontend on Vercel
1. Import this repository in **Vercel**.
2. **Root Directory**: `frontend`
3. Add `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `NEXT_PUBLIC_API_URL` (your Render service URL).
4. Deploy, then add the Vercel domain to `ALLOWED_ORIGINS` on Render.
