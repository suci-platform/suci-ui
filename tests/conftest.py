# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
import pytest
from fastapi.testclient import TestClient

from app.core.app import create_app
from app.core.config import Settings
from tests.fake_server import SECRET, FakeSuciServer


@pytest.fixture
def server() -> FakeSuciServer:
    return FakeSuciServer()


@pytest.fixture
def app(server):
    settings = Settings({"backend": {"urls": "http://suci-1:19490"},
                         "auth": {"enabled": True, "token_secret": SECRET, "session_secret": "s" * 40, "secure_cookie": False, "recheck_seconds": 0}})
    return create_app(settings, transport=server.transport())


@pytest.fixture
def c(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def signed_in(app):
    def _as(user: str = "priya", password: str | None = None) -> TestClient:
        from tests.fake_server import PASSWORDS
        s = TestClient(app)
        r = s.post("/login", data={"user": user, "password": password or PASSWORDS[user], "next": "/home"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/home", r.text
        return s
    return _as
