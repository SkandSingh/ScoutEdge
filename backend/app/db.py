from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from fastapi import HTTPException

from app.config import DATABASE_URL

engine = (
    create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        # Neon (serverless Postgres) can silently drop idle connections without
        # a clean TCP close -- pool_pre_ping's own probe can then hang instead
        # of failing fast. Recycle connections proactively so we never reuse
        # one old enough to have gone stale, and bound how long establishing a
        # new connection is allowed to hang. (Neon's pooled endpoint rejects
        # statement_timeout as a startup parameter, so it's set per-session
        # below instead.)
        pool_recycle=280,
        connect_args={"connect_timeout": 10},
    )
    if DATABASE_URL
    else None
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False) if engine else None

if engine is not None:

    @event.listens_for(engine, "connect")
    def _set_statement_timeout(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("SET statement_timeout = 30000")
        cursor.close()


class Base(DeclarativeBase):
    pass


def get_db():
    if SessionLocal is None:
        raise HTTPException(status_code=503, detail="Database is not configured")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
