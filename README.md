# ScoutEdge

Upload resumes for a role and get candidates ranked using resume content plus
verified external signal (GitHub, Codeforces, Codewars, LeetCode) pulled from
links embedded in the PDF.

See [the build plan](.) for the full phase-by-phase roadmap, or
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for system diagrams (architecture,
ranking pipeline, database schema, endpoint map).

## Backend (FastAPI)

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # then fill in DATABASE_URL (Neon), GITHUB_TOKEN, GEMINI_API_KEY
.venv/bin/uvicorn app.main:app --reload --port 8000
```

`GET /health` reports `{"status": "ok", "database": "connected"}` once
`DATABASE_URL` is set to a valid Neon Postgres connection string.

## Frontend (Next.js)

```bash
cd frontend
npm install
npm run dev
```

Runs on http://localhost:3000.
