import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.core.rate_limit import reset_auth_rate_limiter
from app.db.base import Base
from app.db import session as session_module
from app.db.session import get_db
from app.main import app
from app.services.chat_realtime import chat_manager, ws_tickets
from app.services.notification_realtime import (
    notification_manager,
    notification_ws_tickets,
)

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    # Every test uses the same TestClient IP, so clear the in-memory auth
    # rate-limit counters or attempts would accumulate across tests.
    reset_auth_rate_limiter()
    # In-memory sockets/tickets keyed by user/conversation ids,
    # which SQLite reuses after drop_all: never leak them (a stale
    # chat socket would suppress chat notifications) across tests.
    chat_manager._rooms.clear()
    ws_tickets.reset()
    notification_manager.reset()
    notification_ws_tickets.reset()
    app.dependency_overrides[get_db] = override_get_db
    # Lifespan startup (RBAC seed / env admin / demo seed) opens
    # SessionLocal directly; point it at the test database too.
    original_session_local = session_module.SessionLocal
    session_module.SessionLocal = TestingSessionLocal
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        session_module.SessionLocal = original_session_local
    app.dependency_overrides.clear()
    reset_auth_rate_limiter()
    chat_manager._rooms.clear()
    ws_tickets.reset()
    notification_manager.reset()
    notification_ws_tickets.reset()
