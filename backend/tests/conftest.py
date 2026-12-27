import os
import smtplib

# Set before the app is imported, so tests can never touch the real database, keys or .env values.
os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://jobpilot:jobpilot@localhost:5433/jobpilot_test"),
    ALLOWED_EMAIL="me@example.com", SESSION_SECRET="t" * 40, FRONTEND_URL="http://localhost:3000",
    GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="", LLM_API_KEY="", DRY_RUN="true",
    SMTP_USER="me@gmail.com", SMTP_PASSWORD="fake",  # noqa: S106
)

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from alembic import command
from app.auth import COOKIE, _signer
from app.db import get_engine
from app.main import app
from app.models import Base
from app.sources.base import RawJob


@pytest.fixture(scope="session")
def _tables():
    assert get_engine().url.database.endswith("_test")
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("A test tried to use the internet")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(smtplib, "SMTP_SSL", blocked)


@pytest.fixture
def db(_tables):
    with get_engine().begin() as c:
        c.execute(text("TRUNCATE " + ", ".join(t.name for t in Base.metadata.sorted_tables) + " RESTART IDENTITY CASCADE"))
    with Session(get_engine()) as session:
        yield session


@pytest.fixture
def anon(db):
    return TestClient(app, headers={"Origin": "http://localhost:3000"}, follow_redirects=False)


@pytest.fixture
def client(anon):
    anon.cookies.set(COOKIE, _signer("session").dumps("me@example.com"))
    return anon


@pytest.fixture
def make_raw():
    def make(**changes) -> RawJob:
        values = {"source": "greenhouse", "external_id": "1", "url": "https://example.com/1", "company_name": "Acme",
                  "title": "Backend Intern", "location": "Remote - India", "description": "Build APIs with Python."}
        return RawJob(**(values | changes))
    return make


class FakeLLM:
    """Gives back queued answers. An Exception in the queue is raised."""
    model = "fake"

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def complete_json(self, system, user, schema):
        self.calls.append((system, user))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate(answer)


@pytest.fixture
def fake_llm():
    return FakeLLM
