from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import DATABASE_URL
from app.db import Base, engine
from app.routers import candidates, enrichment, pipeline, ranking, scoring

app = FastAPI(title="Resume Classifier")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(candidates.router)
app.include_router(enrichment.router)
app.include_router(scoring.router)
app.include_router(pipeline.router)
app.include_router(ranking.router)


@app.on_event("startup")
def on_startup():
    if engine is not None:
        Base.metadata.create_all(bind=engine)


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
