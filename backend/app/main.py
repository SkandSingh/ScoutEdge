from fastapi import FastAPI
from sqlalchemy import text

from app.config import DATABASE_URL
from app.db import engine

app = FastAPI(title="Resume Classifier")


@app.get("/health")
def health():
    if not DATABASE_URL or engine is None:
        return {"status": "ok", "database": "not_configured"}

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        return {"status": "ok", "database": "error", "detail": str(exc)}
