"""Database engine, session, and dev-friendly bootstrap."""
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

# SQLite needs a special connect arg; Postgres does not.
_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables (and, best-effort, the pgvector extension on Postgres).

    Dev-only convenience — replace with Alembic migrations later. Embeddings are
    currently stored as JSON and recall runs in numpy, so pgvector is NOT
    required: enabling it is a forward-looking nicety, and a provider that
    forbids it (some free Postgres tiers) must not break startup.
    """
    # Import models so they register on Base.metadata before create_all.
    from app import models  # noqa: F401

    if settings.database_url.startswith("postgresql"):
        try:
            with engine.connect() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                conn.commit()
        except Exception as exc:  # noqa: BLE001 - extension is optional
            import logging

            logging.getLogger(__name__).info(
                "pgvector extension not enabled (%s) — continuing; not required.", exc
            )

    Base.metadata.create_all(bind=engine)
