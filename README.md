# dl-be — DriveLegal backend (FastAPI + Python + Postgres)

Frontend: **dl-fe**. Serves `/api/*`, `/auth/*`; if a `../frontend/dist` exists it also serves the app at `/`.

## Run
    python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
    cp .env.example .env            # LLM + translator + secrets (see below)
    uvicorn api:app --host 0.0.0.0 --port 8003
Health: `GET /api/health` → `llm_ok`, `translator_ok`.

## Databases
| Store | What | Where |
|---|---|---|
| Law graph | audited fines/sections, **read-only** | `database/law_graph/drivelegal.db` (SQLite, in the repo) |
| Chats + accounts | sessions, messages, users | **Postgres** via `DL_DATABASE_URL` (falls back to SQLite in `data/` if unset) |

**DB config = `config/db.config`** (committed, current server space, no password) overlaid by `config/db.config.local` (git-ignored, holds the real URL), overlaid by environment variables.
**Server team:** `cp config/db.config.production.example config/db.config.local`, fill the `CHANGE_ME` values, run `database/load.sh`.
Dump: `database/dump/schema.sql` (committed). Refresh from a live DB: `DB_URL=... [WITH_DATA=1] bash database/dump.sh`.

## External services (only these are allowed)
- Org Ollama `llama3.1:8b` → `OLLAMA_URL`, `OLLAMA_MODEL`
- Bhashini/OneMT translator → `DL_TRANSLATOR_URL`, `DL_TRANSLATOR_USER`, `DL_TRANSLATOR_PASSWORD`
- Secrets: `JWT_SECRET`, `SESSION_SECRET`. Everything is in `.env.example`; real values only in `.env` (never committed).

## Deploy
`Dockerfile` (uvicorn on 8003) · `deploy/dl-be.service` (systemd template) · `.github/workflows/ci.yml` (compile + tests).
