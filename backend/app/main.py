from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import (
    ALLOWED_ORIGINS,
    DATABASE_URL,
    READ_REQUESTS_PER_MINUTE,
    WRITE_REQUESTS_PER_MINUTE,
)
from app.db import Base, engine
from app.processing import candidate_processor
from app.rate_limit import SlidingWindowRateLimiter, client_key
from app.routers import candidates, enrichment, pipeline, ranking, scoring

app = FastAPI(title="Resume Classifier")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(candidates.router)
app.include_router(enrichment.router)
app.include_router(scoring.router)
app.include_router(pipeline.router)
app.include_router(ranking.router)

rate_limiter = SlidingWindowRateLimiter()
_RATE_LIMIT_EXEMPT_PATHS = {"/", "/health", "/docs", "/openapi.json", "/redoc"}


@app.middleware("http")
async def enforce_rate_limit(request: Request, call_next):
    """Limit public API bursts without interfering with CORS preflights."""
    if request.method == "OPTIONS" or request.url.path in _RATE_LIMIT_EXEMPT_PATHS:
        return await call_next(request)

    limit = WRITE_REQUESTS_PER_MINUTE if request.method in {"POST", "PUT", "PATCH", "DELETE"} else READ_REQUESTS_PER_MINUTE
    key = client_key(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    if not await rate_limiter.allow(f"{request.method}:{key}", limit):
        headers = {"Retry-After": "60"}
        origin = request.headers.get("origin")
        # This middleware sits outside CORS, so carry the allow-origin header
        # onto its short-circuit response for browser clients.
        if origin in ALLOWED_ORIGINS:
            headers.update({"Access-Control-Allow-Origin": origin, "Vary": "Origin"})
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Please try again shortly."},
            headers=headers,
        )
    return await call_next(request)


@app.on_event("startup")
async def on_startup():
    if engine is None:
        return
    Base.metadata.create_all(bind=engine)
    # create_all only creates missing tables -- these columns were added to an
    # already-existing assessments table, so they need an explicit backfill.
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE assessments ADD COLUMN IF NOT EXISTS hire_recommendation VARCHAR(20)"))
        conn.execute(text("ALTER TABLE assessments ADD COLUMN IF NOT EXISTS hire_reason TEXT"))
        conn.execute(
            text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_status VARCHAR(20) NOT NULL DEFAULT 'queued'")
        )
        conn.execute(text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_stage VARCHAR(30)"))
        conn.execute(text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_error TEXT"))
        conn.execute(
            text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_started_at TIMESTAMP WITH TIME ZONE")
        )
        conn.execute(
            text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_claim_token VARCHAR(64)")
        )
        conn.execute(
            text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_heartbeat_at TIMESTAMP WITH TIME ZONE")
        )
        conn.execute(
            text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS processing_completed_at TIMESTAMP WITH TIME ZONE")
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_candidates_processing_recovery "
                "ON candidates (processing_status, processing_heartbeat_at)"
            )
        )
        # Historical candidates with an assessment are already complete.  Do
        # not re-run their paid LLM scoring merely because these columns are
        # new in a deployed database.
        conn.execute(
            text(
                """
                UPDATE candidates
                SET processing_status = 'completed', processing_stage = 'completed'
                WHERE processing_status = 'queued'
                  AND processing_stage IS NULL
                  AND EXISTS (
                      SELECT 1 FROM assessments WHERE assessments.candidate_id = candidates.id
                  )
                """
            )
        )
        # Older versions allowed duplicate platform rows. Clean them once
        # before enforcing the new uniqueness rule.
        conn.execute(
            text(
                """
                DELETE FROM enrichments AS older
                USING enrichments AS newer
                WHERE older.candidate_id = newer.candidate_id
                  AND older.platform = newer.platform
                  AND older.id < newer.id
                """
            )
        )
        conn.execute(
            text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'uq_enrichments_candidate_platform'
                    ) THEN
                        ALTER TABLE enrichments
                        ADD CONSTRAINT uq_enrichments_candidate_platform
                        UNIQUE (candidate_id, platform);
                    END IF;
                END $$;
                """
            )
        )
    await candidate_processor.resume_incomplete()
    await candidate_processor.start_recovery_loop()


@app.on_event("shutdown")
async def on_shutdown():
    await candidate_processor.shutdown()


@app.get("/")
def root():
    return {"status": "ok", "service": "resume-classifier", "health": "/health"}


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
