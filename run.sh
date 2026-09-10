#!/usr/bin/env bash
# Runs both the backend (FastAPI) and frontend (Next.js) dev servers together.
# Ctrl+C stops both.
set -e
cd "$(dirname "$0")"

trap 'kill 0' EXIT

(cd backend && .venv/bin/uvicorn app.main:app --reload --port 8001) &
(cd frontend && npm run dev) &

wait
