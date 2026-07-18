"""Shared test fixtures.

Point the app at a throwaway SQLite file *before* any app module imports settings,
so the whole stack (engine, lifespan `init_db`, routers) runs against it.
"""
import os
import tempfile

# Must run before `app.config` is imported anywhere. Env vars take precedence
# over the repo `.env`, so this also *neutralizes* any real API keys — tests stay
# fully offline and free (no accidental Adzuna/Anthropic calls).
_TMP_DB = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["ADZUNA_APP_ID"] = ""
os.environ["ADZUNA_APP_KEY"] = ""
os.environ["EMAIL_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def client():
    from app.database import Base, engine
    from app.main import app  # imported lazily so the env override above applies

    # Fresh schema per test for isolation (the SQLite file is shared for the session).
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:  # triggers lifespan -> init_db (recreates tables)
        yield c
