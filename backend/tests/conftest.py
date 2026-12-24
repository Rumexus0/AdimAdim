"""Shared pytest fixtures: isolated temp SQLite DB, TestClient with internal token."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db.session import get_session_factory, init_engine
from app.main import create_app
from app.security_middleware import reset_security_shield_state


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test.db"
    return Settings(
        env="test",
        llm_provider="mock",
        database_url=f"sqlite:///{db_file.as_posix()}",
        data_dir=tmp_path / "data",
        internal_token="test-internal-token",
        ip_hmac_secret="test-ip-secret",
        mock_delay_ms=0,
        guest_daily_limit=5,
        user_daily_limit=50,
        daily_budget_usd=5.0,
        budget_warn_ratio=0.8,
        admin_emails="admin@test.local",
    )


@pytest.fixture()
def db_session(test_settings: Settings):
    init_engine(test_settings.database_url)
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(test_settings: Settings):
    reset_security_shield_state()
    init_engine(test_settings.database_url)
    test_settings.data_dir.mkdir(parents=True, exist_ok=True)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers() -> dict[str, str]:
    return {"X-Internal-Token": "test-internal-token"}
