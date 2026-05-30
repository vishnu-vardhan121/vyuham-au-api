# Vyuham-ai API

FastAPI backend for Vyuham-ai (interview & communication training).

## Setup

```bash
cd vyuham-ai-api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

- `DATABASE_URL` — default `sqlite:///./vyuham_local.db` for local dev
- `SUPABASE_JWT_SECRET` — from Supabase → Project Settings → API → JWT Secret

## Database

```bash
alembic upgrade head
```

## Run (port 8001 — Django often uses 8000)

```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8001
```

Docs: http://127.0.0.1:8001/docs

## Auth APIs

All require header: `Authorization: Bearer <supabase_access_token>`

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/auth/bootstrap` | Create `users` row after Supabase login |
| GET | `/api/v1/auth/me` | Current user profile |
| PATCH | `/api/v1/auth/me` | Update profile |

## Tests

```bash
pytest
```
