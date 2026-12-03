"""Phase A: the app shell, developer-tool gating, PWA files, security headers, fall trigger, Arabic."""
import pytest

from app import main
from app.config import get_settings

from .conftest import state


@pytest.fixture
def dist(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>Maganty</title><div id=root></div>")
    (tmp_path / "sw.js").write_text("self.addEventListener('fetch',()=>{})")
    (tmp_path / "manifest.webmanifest").write_text('{"name":"Maganty"}')
    (tmp_path / "icons").mkdir()
    (tmp_path / "icons" / "icon-192.png").write_bytes(b"\x89PNG\r\n")
    monkeypatch.setattr(main, "_DIST", tmp_path.resolve())
    return tmp_path


async def test_spa_and_deep_links(api, dist):
    for path in ("/", "/login", "/patient", "/patient/watch", "/caregiver/alerts/12", "/dev"):
        r = await api.http.get("http://test" + path)
        assert r.status_code == 200 and "Maganty" in r.text and r.headers["cache-control"] == "no-cache", path


async def test_pwa_files_have_the_right_types(api, dist):
    r = await api.http.get("http://test/manifest.webmanifest")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/manifest+json")
    r = await api.http.get("http://test/sw.js")
    assert r.headers["content-type"].startswith("text/javascript") and r.headers["service-worker-allowed"] == "/"
    assert (await api.http.get("http://test/icons/icon-192.png")).headers["content-type"] == "image/png"


async def test_no_path_traversal_and_api_404s(api, dist):
    r = await api.http.get("http://test/..%2f..%2fapp%2fconfig.py")
    assert "BaseSettings" not in r.text
    r = await api.http.get("http://test/api/nope")
    assert r.status_code == 404 and r.json()["detail"] == "Not found"


async def test_unbuilt_app_says_how_to_build(api, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_DIST", tmp_path.resolve())
    r = await api.http.get("http://test/")
    assert r.status_code == 503 and "npm run build" in r.text


async def test_security_headers(api):
    r = await api.http.get("/health")
    for h in ("x-content-type-options", "referrer-policy", "x-frame-options", "content-security-policy"):
        assert h in r.headers
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


async def test_dev_tools_gating(api, monkeypatch):
    s = get_settings()
    cfg = (await api.http.get("/config")).json()
    assert cfg["dev_tools"] is True and "ar" in cfg["languages"] and cfg["model_provider"] == "mock"
    monkeypatch.setattr(s, "dev_tools", False)
    for method, path in (("post", "/dev/reading"), ("post", "/dev/skip"), ("post", "/dev/reset"), ("get", "/dev/outbox")):
        r = await getattr(api.http, method)(path, headers=api.aalia, **({"json": {"heart_rate": 70, "oxygen": 97}} if method == "post" else {}))
        assert r.status_code == 404, path
    monkeypatch.setattr(s, "dev_tools", True)
    monkeypatch.setattr(s, "app_env", "production")  # production always wins
    assert (await api.http.post("/dev/reset", headers=api.aalia)).status_code == 404
    cfg = (await api.http.get("/config")).json()
    assert cfg["dev_tools"] is False and cfg["demo_accounts"] is False


async def test_a_fall_starts_a_check_in_unless_paused(api):
    r = await api.http.post("/readings", headers=api.aalia, json={"heart_rate": 85, "oxygen": 97, "event": "fall"})
    assert r.json()["triggered"] is True
    st = await state(api)
    assert st["alert"]["trigger_source"] == "fall" and st["alert"]["state"] == "asking"
    await api.http.post(f"/alerts/{st['alert']['alert_id']}/stop", headers=api.aalia)
    await api.http.put("/me/monitoring", json={"paused": True}, headers=api.aalia)
    r = await api.http.post("/readings", headers=api.aalia, json={"heart_rate": 85, "oxygen": 97, "event": "fall"})
    assert r.json()["triggered"] is False


async def test_arabic_is_a_full_language(api):
    assert (await api.http.put("/me/settings", json={"language": "ar"}, headers=api.aalia)).status_code == 200
    await api.http.post("/dev/reading", headers=api.aalia, json={"heart_rate": 130, "oxygen": 97})
    q = (await state(api))["alert"]["question"]
    assert q["text"] == "كيف تشعر الآن؟" and q["choices"][0]["label"] == "أنا بخير"
