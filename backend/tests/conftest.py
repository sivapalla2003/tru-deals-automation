"""Shared pytest fixtures with isolated temporary SQLite database per test."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure backend package is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-min-16-chars"
os.environ["TELEGRAM_WEBHOOK_SECRET"] = "test-webhook-secret-123"
os.environ["AUTO_POST_ENABLED"] = "false"
os.environ["SOURCE_PERMISSION_CONFIRMED"] = "false"
os.environ["DESTINATION_APPROVAL_CONFIRMED"] = "false"

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_session_factory, override_engine  # noqa: E402
from app.core.seed import seed_initial_data  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security.auth import rate_limiter  # noqa: E402


@pytest.fixture()
def db_session(tmp_path: Path):
    get_settings.cache_clear()
    rate_limiter.reset()
    db_file = tmp_path / "test_trudeals.db"
    engine = override_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    session = get_session_factory()()
    seed_initial_data(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    app = create_app()
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def authed_client(client: TestClient):
    """TestClient initialized with an authenticated owner session and CSRF helper."""
    res = client.post(
        "/api/auth/setup",
        json={
            "email": "owner@example.com",
            "full_name": "Test Owner",
            "password": "StrongPassword123",
        },
    )
    assert res.status_code == 201, res.text
    csrf = client.cookies.get("trudeals_csrf", "")
    client.headers.update({"X-CSRF-Token": csrf})
    return client
