# Project Rules — AI Research Assistant

- Monorepo: /frontend (Next.js 15 App Router, TS, Tailwind), /backend (FastAPI, Python 3.11)
- Never hardcode secrets. Use .env + .env.example
- Backend: async, Pydantic v2, SQLAlchemy 2.0 async + asyncpg
- DB schema via single backend/schema.sql (run manually in Supabase SQL editor). No Alembic
- Gemini SDK: google-genai. Embeddings: gemini-embedding-001 (output_dimensionality=768). LLM: gemini-2.5-flash (summaries/chat), gemini-2.5-pro (compare)
- PDF parse: PyMuPDF, per page. Keep page number metadata always
- Every answer must carry citations: [doc_id, page]
- Every DB query scoped by user_id (auth). No cross-user access
- Type hints everywhere. Small commits
- Tests only for chunker + chat (mocked Gemini)
- Keep it simple. No extra abstraction layers, no rate limiter, no Docker
- Verify each phase: run server/tests/browser before marking done
