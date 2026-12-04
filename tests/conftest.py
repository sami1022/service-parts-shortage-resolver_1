"""Shared pytest fixtures for isolated SQLite database and FastAPI TestClient."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import backend.database as db_module
import backend.models  # noqa: F401
from data.seed_data import seed_database


@pytest.fixture()
def test_db_session(tmp_path):
    """Create an isolated SQLite database per test and seed synthetic demo data."""
    db_file = tmp_path / "test_resolver.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    eng = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _conn_rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    db_module.Base.metadata.create_all(bind=eng)

    session = TestingSessionLocal()
    seed_database(session, force=False)
    try:
        yield session, TestingSessionLocal, eng
    finally:
        session.close()
        eng.dispose()


@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    """FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "api_test_resolver.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("RESOLVER_DATABASE_URL", db_url)

    eng = db_module._create_engine(db_url)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    monkeypatch.setattr(db_module, "engine", eng)
    monkeypatch.setattr(db_module, "SessionLocal", TestingSessionLocal)

    db_module.init_db(eng)
    db = TestingSessionLocal()
    seed_database(db, force=False)
    db.close()

    from backend.main import app

    with TestClient(app) as client:
        yield client, TestingSessionLocal

    eng.dispose()
