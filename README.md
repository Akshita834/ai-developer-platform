# AI Developer Platform

A multi-service Python backend for AI-assisted developer workflows: identity and API keys, Gemini-powered code tools and RAG, plus usage accounting and daily rate limits—packaged with Docker Compose, PostgreSQL (pgvector), and Redis.

---

## Architecture

```
                        +------------------+
                        |    Client / UI   |
                        +--------+---------+
                                 |
         +-----------------------+-----------------------+
         |                       |                       |
         v                       v                       v
 +---------------+      +---------------+      +---------------+
 |   Identity    |      |  AI Service   |      |   Usage       |
 |   :8001       |      |  :8002        |      |   :8003       |
 |  auth, JWT,   |      |  Gemini, RAG, |      |  stats, logs, |
 |  API keys     |      |  SSE, Celery  |      |  rate limits  |
 +-------+-------+      +-------+-------+      +-------+-------+
         |                      |                      |
         |    same JWT_SECRET   |                      |
         +------------+---------+----------+-----------+
                      |                    |
                      v                    v
              +---------------+    +---------------+
              |  PostgreSQL   |    |    Redis      |
              |  + pgvector   |    |  cache, RL,   |
              |  :5432        |    |  Celery broker|
              +---------------+    +---------------+

              +---------------+
              | Celery worker |  (same image as ai-service)
              | RAG / docs    |
              +---------------+
```

Data flow (simplified): users obtain JWTs from **identity-service**; **ai-service** validates those tokens and calls Gemini, stores embeddings in pgvector, and can offload work to **Celery**; **usage-service** records token/events and enforces per-day request caps in Redis. All three app services share the same `JWT_SECRET` to validate `HS256` access tokens.

---

## Tech stack

| Area | Technology |
|------|------------|
| API | FastAPI, Pydantic v2, Uvicorn |
| DB | PostgreSQL 15, asyncpg, **pgvector** (384-dim vectors) |
| Cache / broker | Redis 7; Celery + Redis (background jobs) |
| LLM | Google **Gemini 1.5 Flash** (`google-generativeai`) |
| Embeddings | **sentence-transformers** (`all-MiniLM-L6-v2`, 384-d) |
| RAG orchestration | **LangChain** (Runnable chains) + local retrieval |
| Auth | **JWT** (python-jose), bcrypt passwords, API keys (identity) |
| Testing | **pytest**, FastAPI `TestClient`, mocks for external I/O |
| Runtime | **Docker** & **docker-compose** |

---

## Features

- **Identity (8001)**: register/login, access + refresh tokens, user tier (`free` / `pro`), UUID-based API keys, RBAC limits (exposed to usage service: 10 vs 100 requests/day by tier).
- **AI (8002)**: code review (JSON + SSE stream), SQL optimization, bug explanation, doc generation, RAG ingest/search/ask on pgvector, Celery tasks for heavy ingest and doc gen, **GET `/jobs/{id}/status`** for Celery job state.
- **Usage (8003)**: append-only `usage_log` in Postgres, Redis-backed **daily** rate limit with **`Retry-After`**, per-user stats and remaining quota (UTC day boundary).
- **Infra**: health checks, `restart: unless-stopped`, named Postgres volume, env-driven config.

---

## Quick start

```bash
git clone https://github.com/<your-username>/ai-developer-platform.git
cd ai-developer-platform
cp .env.example .env
# Edit .env: set JWT_SECRET to a long random string, and set GEMINI_API_KEY from
#   https://aistudio.google.com/apikey
docker compose up --build
```

- **Postgres** is exposed on `localhost:5432` (user `user`, database `aiplatform`—see `.env.example`).
- First-time **ai-service** image can take several minutes (PyTorch + sentence-transformers). The compose health check allows a long start period for that service.

**Minimum `.env` fields for a working stack**

- `JWT_SECRET` — shared across all three app services.  
- `GEMINI_API_KEY` — required for real Gemini calls in **ai-service**.  
- `POSTGRES_URL` / `REDIS_URL` are set for Docker networking in compose; override only if you run services on the host.

---

## API reference (example `curl` calls)

Set a base URL and token after login:

```bash
export ID_URL=http://127.0.0.1:8001
export AI_URL=http://127.0.0.1:8002
export USAGE_URL=http://127.0.0.1:8003
# After login, paste the access_token:
export ACCESS_TOKEN='<paste_access_token>'
```

### Identity service (`:8001`)

```bash
# Register
curl -sS -X POST "$ID_URL/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"email":"dev@example.com","password":"Str0ngPass1","tier":"free"}'

# Login
curl -sS -X POST "$ID_URL/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"dev@example.com","password":"Str0ngPass1"}'

# Current user
curl -sS "$ID_URL/auth/me" -H "Authorization: Bearer $ACCESS_TOKEN"

# Refresh (use refresh_token from register/login)
curl -sS -X POST "$ID_URL/auth/refresh" \
  -H "Content-Type: application/json" \
  -d '{"refresh_token":"<refresh_token>"}'

# API keys
curl -sS -X POST "$ID_URL/api-keys/generate" -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" -d '{"name":"cli"}'
curl -sS "$ID_URL/api-keys/list" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -sS -X DELETE "$ID_URL/api-keys/<key_uuid>" -H "Authorization: Bearer $ACCESS_TOKEN"
```

### AI service (`:8002`)

All routes below (except `GET /health`) expect: `Authorization: Bearer $ACCESS_TOKEN` (same JWT as identity).

```bash
# Code review
curl -sS -X POST "$AI_URL/ai/code-review" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"code":"def f(): return 1","language":"python"}'

# SQL optimize
curl -sS -X POST "$AI_URL/ai/sql-optimize" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"query":"SELECT * FROM t","explain":"full scan"}'

# Bug explain
curl -sS -X POST "$AI_URL/ai/bug-explain" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"error_log":"Traceback...","code_context":"..."}'

# Generate docs
curl -sS -X POST "$AI_URL/ai/generate-docs" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"code":"def f(): pass","language":"python"}'

# Stream code review (SSE) — -G + --data-urlencode avoids manual URL escaping
curl -sS -N -G "$AI_URL/ai/stream/code-review" \
  --data-urlencode "code=a=1" \
  --data-urlencode "language=python" \
  -H "Authorization: Bearer $ACCESS_TOKEN"

# RAG — ingest, search, ask (user_id in metadata is enforced server-side from JWT for isolation)
curl -sS -X POST "$AI_URL/rag/ingest" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"title":"Note","content":"Our service uses Redis for rate limits.","metadata":{}}'
curl -sS -X POST "$AI_URL/rag/search" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"query":"Redis","top_k":5}'
curl -sS -X POST "$AI_URL/rag/ask" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"question":"What is Redis used for?","top_k":3}'

# Celery job status (after a task is queued with a real task id)
curl -sS "$AI_URL/jobs/<job_id>/status" -H "Authorization: Bearer $ACCESS_TOKEN"
```

### Usage service (`:8003`)

**User id in the path must match the JWT `sub`.** The middleware applies a daily request budget to most `/usage/*` calls; `GET /usage/remaining/{user_id}` does **not** consume a unit (so you can check quota without spending it), but it still requires a valid token.

Replace `<USER_UUID>` with the UUID string from your JWT `sub`.

```bash
export USER_ID='<USER_UUID>'

curl -sS "$USAGE_URL/usage/stats/$USER_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -sS "$USAGE_URL/usage/tokens/$USER_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -sS "$USAGE_URL/usage/remaining/$USER_ID" -H "Authorization: Bearer $ACCESS_TOKEN"

curl -sS -X POST "$USAGE_URL/usage/log" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d "{\"user_id\":\"$USER_ID\",\"route\":\"/ai/code-review\",\"tokens\":120,\"metadata\":{}}"
```

On **HTTP 429**, responses include a **`Retry-After`** header (seconds until the next UTC midnight for the limiter).

---

## How the RAG pipeline works

1. **Ingest** — For each document, the service concatenates title and body, runs **sentence-transformers** (`all-MiniLM-L6-v2`) to get a **384-dimensional** vector, and inserts a row into the **`documents`** table with a **pgvector** column.
2. **Search** — The query string is embedded the same way; the database returns the **nearest** rows (L2 / `<->` ordering) for that user (scoped by `metadata.user_id` merged from the JWT).
3. **Ask** — A **LangChain** `Runnable` chain assembles the top‑`k` chunks as context, then **Gemini** answers the user question with the retrieved text as grounding; the response includes an **answer** and **source** metadata.

Local embeddings keep costs low; only the final generation call hits the Gemini API.

---

## Project structure

```
ai-developer-platform/
├── docker-compose.yml
├── .env.example
├── README.md
├── identity-service/
│   ├── main.py
│   ├── models.py
│   ├── database.py
│   ├── config.py
│   ├── deps.py
│   ├── exceptions.py
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   └── api_keys.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── jwt_service.py
│   │   ├── rbac_service.py
│   │   └── password_service.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── fakes.py
│       └── test_auth.py
├── ai-service/
│   ├── main.py
│   ├── models.py
│   ├── database.py
│   ├── config.py
│   ├── deps.py
│   ├── exceptions.py
│   ├── celery_entry.py
│   ├── tasks.py
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── code_review.py
│   │   ├── sql_optimizer.py
│   │   ├── bug_explainer.py
│   │   ├── doc_generator.py
│   │   ├── rag.py
│   │   └── jobs.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── jwt_decode.py
│   │   ├── gemini_service.py
│   │   ├── vector_service.py
│   │   ├── rag_service.py
│   │   └── streaming_service.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── fakes.py
│       └── test_ai.py
└── usage-service/
    ├── main.py
    ├── models.py
    ├── database.py
    ├── config.py
    ├── deps.py
    ├── exceptions.py
    ├── requirements.txt
    ├── Dockerfile
    ├── middleware/
    │   ├── __init__.py
    │   └── usage_rate_limit.py
    ├── routes/
    │   ├── __init__.py
    │   └── usage.py
    ├── services/
    │   ├── __init__.py
    │   ├── jwt_decode.py
    │   ├── rate_limiter.py
    │   └── token_tracker.py
    └── tests/
        ├── __init__.py
        ├── conftest.py
        ├── fakes.py
        └── test_usage.py
```

### Running tests (per service)

```bash
cd identity-service && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && pytest tests/ -v
cd ../ai-service      && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && pytest tests/ -v
cd ../usage-service   && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && pytest tests/ -v
```

The AI and usage test suites use mocked Gemini/Redis/Postgres or in-memory fakes so you do not need a live API key to run `pytest` locally (integration against real Gemini is optional by calling the running container).

---

## License

Use and adapt for your portfolio as needed. Add a `LICENSE` file if you open-source the repository.
