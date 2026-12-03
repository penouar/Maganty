"""Phase G: authorization on every endpoint, access log without query strings, docs off in production, health."""
import logging

import pytest

from app.config import get_settings
from app.main import app

PUBLIC = {"/api/health", "/api/config", "/api/auth/register", "/api/auth/login", "/api/auth/refresh", "/api/auth/logout",
          "/api/auth/forgot", "/api/auth/reset", "/api/auth/demo-accounts", "/api/auth/demo-login", "/api/invites/{code}",
          "/api/notifications/stream"}


def api_routes():
    for r in app.routes:
        path = getattr(r, "path", "")
        if path.startswith("/api/") and path not in PUBLIC and not path.startswith("/api/docs") and path != "/api/openapi.json":
            for m in sorted(getattr(r, "methods", set()) - {"HEAD", "OPTIONS"}):
                yield m, path


@pytest.mark.parametrize("method,path", sorted(set(api_routes())))
async def test_every_private_endpoint_needs_a_session(api, method, path):
    url = path.replace("{", "").replace("}", "").replace("alert_id", "1").replace("patient_id", "1")
    import re
    url = re.sub(r"[a-z_]+_id|code|notification_id", "1", url)
    r = await api.http.request(method, url.removeprefix("/api"), json={})
    assert r.status_code in (401, 404), (method, path, r.status_code)  # 404 = dev tools off for that route


@pytest.mark.parametrize("who,path,expected", [
    ("samira", "/alerts/state", 403), ("samira", "/me/settings", 403), ("aalia", "/caregiver/patients", 403),
    ("aalia", "/doctor/patients", 403), ("samira", "/doctor/patients", 403),
])
async def test_wrong_role_is_refused(api, who, path, expected):
    assert (await api.http.get(path, headers=getattr(api, who))).status_code == expected


async def test_access_log_never_contains_query_strings(api, caplog):
    caplog.set_level(logging.INFO, logger="maganty.access")
    await api.http.get("/config?token=SECRET-RESET-TOKEN")
    ours = " ".join(r.getMessage() for r in caplog.records if r.name == "maganty.access")  # not the test client's log
    assert "/api/config" in ours and "SECRET-RESET-TOKEN" not in ours


async def test_docs_hidden_in_production(api):
    s = get_settings()
    assert (await api.http.get("/openapi.json")).status_code == 200
    saved, s.app_env = s.app_env, "production"
    try:
        assert (await api.http.get("/openapi.json")).status_code == 404
        assert (await api.http.get("/docs")).status_code == 404
    finally:
        s.app_env = saved


async def test_health_checks_the_database(api):
    r = (await api.http.get("/health")).json()
    assert r["db"] == "ok"


async def test_no_cors_for_other_sites(api):
    r = await api.http.options("/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers
