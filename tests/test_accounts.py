"""Phase B: accounts - register, sign in, lockout, rate limits, refresh tokens, sign out, password change / reset,
delete account, demo accounts, onboarding, and the no-consent emergency behaviour."""
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app import i18n
from app.config import get_settings
from app.db import get_sessionmaker
from app.main import app
from app.models import (
    Action, Alert, CaregiverLink, CaregiverReply, Notification, PatientSetting, Reading, RefreshToken, Tool, User,
)
from app.providers import SimulatedProvider
from app.security import REFRESH_COOKIE, real_now
from app.seed import DEMO_PASSWORD

from .conftest import answer, notes, state, trigger

GOOD_PW = "correct-horse-7"


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/api")


def reg(role="patient", email="new@example.com", **kw):
    return {"role": role, "name": "New Person", "email": email, "phone": "+212 600 000 099", "password": GOOD_PW,
            "language": "en", "accept_terms": True, **kw}


async def replay(c: httpx.AsyncClient, token: str) -> httpx.Response:
    """Send a refresh request with exactly this refresh cookie (as a copied / stolen cookie would be)."""
    c.cookies.clear()
    return await c.post("/auth/refresh", headers={"Cookie": f"{REFRESH_COOKIE}={token}"})


def bearer(r) -> dict:
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture
def settings_patch():
    """Change settings for one test and restore them afterwards."""
    s = get_settings()
    saved = {}

    def patch(**kw):
        for k, v in kw.items():
            saved.setdefault(k, getattr(s, k))
            setattr(s, k, v)
    yield patch
    for k, v in saved.items():
        setattr(s, k, v)


async def _user(email: str) -> User:
    async with get_sessionmaker()() as s:
        return (await s.execute(select(User).where(User.email == email))).scalar_one()


# ---------------------------------------------------------------------------- register
@pytest.mark.parametrize("role", ["patient", "caregiver", "doctor"])
async def test_register_each_role(api, role):
    async with new_client() as c:
        r = await c.post("/auth/register", json=reg(role, email=f"{role}@example.com"))
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["role"] == role and body["language"] == "en"
        assert body["onboarded"] is (role != "patient")  # only patients have the safety wizard
        assert REFRESH_COOKIE in r.cookies
        me = (await c.get("/auth/me", headers=bearer(r))).json()
        assert me["email"] == f"{role}@example.com" and me["role"] == role


@pytest.mark.parametrize("patch,needle", [
    ({"password": "short1"}, "at least 10"),
    ({"password": "onlyletterslong"}, "letter and a number"),
    ({"password": "1234567890123"}, "letter and a number"),
    ({"password": "é" * 37 + "1"}, "too long"),  # > 72 bytes: bcrypt would silently truncate it
    ({"accept_terms": False}, "accept the terms"),
    ({"phone": "abc"}, "phone"),
    ({"name": "   "}, "Name is required"),
    ({"role": "admin"}, "role"),
    ({"language": "de"}, "language"),
])
async def test_register_validation(api, patch, needle):
    r = await api.http.post("/auth/register", json=reg(**patch))
    assert r.status_code == 422, r.text
    assert needle.lower() in r.text.lower()


async def test_demo_email_domain_is_reserved(api):
    assert (await api.http.post("/auth/register", json=reg(email="x@maganty.demo"))).status_code == 409


async def test_register_duplicate_email_case_insensitive(api):
    assert (await api.http.post("/auth/register", json=reg(email="Dup@Example.com"))).status_code == 201
    r = await api.http.post("/auth/register", json=reg(email="dup@example.COM"))
    assert r.status_code == 409


async def test_legacy_placeholder_caregiver_can_register_once_but_link_stays_pending(api):
    """Before Phase C a patient could type in a caregiver who had no account. That person can still register with
    the email, but they only get a PENDING invitation: nothing is shared until they accept."""
    from app.models import Role
    aid = (await api.http.get("/auth/me", headers=api.aalia)).json()["user_id"]
    async with get_sessionmaker()() as s:
        ph = User(name="Nadia", role=Role.caregiver, phone="+212611", email="nadia@example.com", password_hash=None)
        s.add(ph)
        await s.flush()
        s.add(CaregiverLink(patient_id=aid, caregiver_id=ph.user_id, status="pending"))
        await s.commit()
    r = await api.http.post("/auth/register", json=reg("caregiver", email="nadia@example.com", name="Nadia B"))
    assert r.status_code == 201, r.text
    inv = (await api.http.get("/caregiver/invitations", headers=bearer(r))).json()
    assert [i["patient"]["name"] for i in inv] == ["Aalia"]
    assert (await api.http.post("/auth/register", json=reg("caregiver", email="nadia@example.com"))).status_code == 409


async def test_register_rate_limit(api, settings_patch):
    settings_patch(rate_register_per_ip=2)
    for i in range(2):
        assert (await api.http.post("/auth/register", json=reg(email=f"r{i}@example.com"))).status_code == 201
    r = await api.http.post("/auth/register", json=reg(email="r9@example.com"))
    assert r.status_code == 429 and "Retry-After" in r.headers


# ---------------------------------------------------------------------------- sign in, lockout, rate limit
async def test_wrong_password_and_unknown_email_look_the_same(api):
    a = await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": "nope"})
    b = await api.http.post("/auth/login", json={"email": "nobody@example.com", "password": "nope"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


async def test_lockout_after_five_failures_then_unlocks(api):
    for _ in range(5):
        assert (await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": "bad"})).status_code == 401
    r = await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": DEMO_PASSWORD})
    assert r.status_code == 423 and "Retry-After" in r.headers  # locked even with the right password
    async with get_sessionmaker()() as s:  # 15 minutes later
        u = (await s.execute(select(User).where(User.email == "aalia@maganty.demo"))).scalar_one()
        u.locked_until = real_now() - timedelta(seconds=1)
        await s.commit()
    assert (await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": DEMO_PASSWORD})).status_code == 200
    assert (await _user("aalia@maganty.demo")).failed_logins == 0


async def test_login_rate_limit_per_ip(api, settings_patch):
    settings_patch(rate_login_per_ip=3)
    for _ in range(3):
        await api.http.post("/auth/login", json={"email": "nobody@example.com", "password": "x"})
    r = await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": DEMO_PASSWORD})
    assert r.status_code == 429


# ---------------------------------------------------------------------------- refresh / sign out
async def test_refresh_rotates_and_detects_reuse(api, settings_patch):
    settings_patch(refresh_reuse_grace_seconds=0)
    async with new_client() as c:
        r = await c.post("/auth/login", json={"email": "samira@maganty.demo", "password": DEMO_PASSWORD})
        first = r.cookies[REFRESH_COOKIE]
        r2 = await c.post("/auth/refresh")
        assert r2.status_code == 200 and r2.json()["role"] == "caregiver"
        second = r2.cookies[REFRESH_COOKIE]
        assert second != first
        assert (await c.get("/auth/me", headers=bearer(r2))).status_code == 200
        # someone replays the OLD token: the whole sign-in is revoked, including the newest token
        assert (await replay(c, first)).status_code == 401
        assert (await replay(c, second)).status_code == 401


async def test_two_tabs_refreshing_at_once_are_not_an_attack(api):
    async with new_client() as c:
        await c.post("/auth/login", json={"email": "samira@maganty.demo", "password": DEMO_PASSWORD})
        old = c.cookies[REFRESH_COOKIE]
        assert (await c.post("/auth/refresh")).status_code == 200
        r = await replay(c, old)  # the other tab, same moment
        assert r.status_code == 200  # within the grace period
        assert (await replay(c, r.cookies[REFRESH_COOKIE])).status_code == 200  # and the family lives on


async def test_refresh_cookie_is_httponly_strict_and_scoped(api):
    async with new_client() as c:
        r = await c.post("/auth/login", json={"email": "samira@maganty.demo", "password": DEMO_PASSWORD})
        sc = r.headers["set-cookie"].lower()
        assert "httponly" in sc and "samesite=strict" in sc and "path=/api/auth" in sc
        assert "access_token" in r.json() and REFRESH_COOKIE not in r.text  # the refresh token never reaches JS


async def test_no_cookie_no_refresh(api):
    async with new_client() as c:
        assert (await c.post("/auth/refresh")).status_code == 401


async def test_logout_revokes_this_device(api):
    async with new_client() as c:
        await c.post("/auth/login", json={"email": "samira@maganty.demo", "password": DEMO_PASSWORD})
        token = c.cookies[REFRESH_COOKIE]
        assert (await c.post("/auth/logout")).status_code == 204
        assert (await replay(c, token)).status_code == 401


async def test_logout_everywhere_kills_access_tokens_too(api):
    assert (await api.http.get("/auth/me", headers=api.samira)).status_code == 200
    assert (await api.http.post("/auth/logout-all", headers=api.samira)).status_code == 204
    assert (await api.http.get("/auth/me", headers=api.samira)).status_code == 401
    async with get_sessionmaker()() as s:
        sid = (await _user("samira@maganty.demo")).user_id
        rows = (await s.execute(select(RefreshToken).where(RefreshToken.user_id == sid))).scalars().all()
        assert rows and all(r.revoked_at is not None for r in rows)


async def test_access_token_lasts_15_minutes():
    import jwt
    from app.security import make_token
    u = User(user_id=1, name="x", role="patient", phone="1", token_version=0)
    from app.models import Role
    u.role = Role.patient
    exp = jwt.decode(make_token(u), options={"verify_signature": False})["exp"]
    assert 14 * 60 < exp - real_now().timestamp() <= 15 * 60


# ---------------------------------------------------------------------------- password change / reset
async def test_change_password(api):
    async with new_client() as c:
        r = await c.post("/auth/register", json=reg(email="pw@example.com"))
        h = bearer(r)
        other_device = new_client()
        r_other = await other_device.post("/auth/login", json={"email": "pw@example.com", "password": GOOD_PW})
        bad = await c.put("/auth/password", json={"current_password": "wrong", "new_password": "another-pass-8"}, headers=h)
        assert bad.status_code == 400
        weak = await c.put("/auth/password", json={"current_password": GOOD_PW, "new_password": "weak"}, headers=h)
        assert weak.status_code == 422
        ok = await c.put("/auth/password", json={"current_password": GOOD_PW, "new_password": "another-pass-8"}, headers=h)
        assert ok.status_code == 200
        assert (await c.get("/auth/me", headers=h)).status_code == 401  # old access token is dead
        assert (await c.get("/auth/me", headers=bearer(ok))).status_code == 200  # this device continues
        assert (await other_device.get("/auth/me", headers=bearer(r_other))).status_code == 401  # others signed out
        assert (await other_device.post("/auth/refresh")).status_code == 401
        await other_device.aclose()
        assert (await c.post("/auth/login", json={"email": "pw@example.com", "password": GOOD_PW})).status_code == 401
        assert (await c.post("/auth/login", json={"email": "pw@example.com", "password": "another-pass-8"})).status_code == 200


async def test_forgot_and_reset_password(api):
    await api.http.post("/auth/register", json=reg(email="forgot@example.com"))
    r = await api.http.post("/auth/forgot", json={"email": "Forgot@example.com"})
    assert r.status_code == 200
    link = r.json()["dev_reset_link"]
    assert link and "/reset-password?token=" in link  # class version: shown on screen outside production
    token = link.split("token=")[1]
    unknown = await api.http.post("/auth/forgot", json={"email": "ghost@example.com"})
    assert unknown.json()["message"] == r.json()["message"]
    assert (await api.http.post("/auth/reset", json={"token": token, "new_password": "weak"})).status_code == 422
    assert (await api.http.post("/auth/reset", json={"token": token, "new_password": "brand-new-pass-1"})).status_code == 200
    assert (await api.http.post("/auth/reset", json={"token": token, "new_password": "brand-new-pass-2"})).status_code == 400
    assert (await api.http.post("/auth/login", json={"email": "forgot@example.com", "password": "brand-new-pass-1"})).status_code == 200


async def test_reset_link_expires_and_only_newest_works(api):
    await api.http.post("/auth/register", json=reg(email="exp@example.com"))
    first = (await api.http.post("/auth/forgot", json={"email": "exp@example.com"})).json()["dev_reset_link"].split("=")[1]
    second = (await api.http.post("/auth/forgot", json={"email": "exp@example.com"})).json()["dev_reset_link"].split("=")[1]
    assert (await api.http.post("/auth/reset", json={"token": first, "new_password": "brand-new-pass-1"})).status_code == 400
    from app.models import PasswordReset
    async with get_sessionmaker()() as s:
        for row in (await s.execute(select(PasswordReset))).scalars():
            row.expires_at = real_now() - timedelta(seconds=1)
        await s.commit()
    assert (await api.http.post("/auth/reset", json={"token": second, "new_password": "brand-new-pass-1"})).status_code == 400


async def test_reset_link_never_shown_in_production(api, settings_patch):
    await api.http.post("/auth/register", json=reg(email="prod@example.com"))
    settings_patch(app_env="production")
    r = await api.http.post("/auth/forgot", json={"email": "prod@example.com"})
    assert r.status_code == 200 and r.json()["dev_reset_link"] is None


async def test_demo_accounts_cannot_reset_their_password(api):
    r = await api.http.post("/auth/forgot", json={"email": "aalia@maganty.demo"})
    assert r.json()["dev_reset_link"] is None


# ---------------------------------------------------------------------------- profile
async def test_update_profile_and_language_follows_patient(api):
    r = await api.http.put("/auth/me", json={"name": "  Aalia   B ", "language": "fr"}, headers=api.aalia)
    assert r.status_code == 200 and r.json()["name"] == "Aalia B"
    assert (await api.http.get("/me/settings", headers=api.aalia)).json()["language"] == "fr"
    assert (await api.http.put("/auth/me", json={"phone": "nope"}, headers=api.aalia)).status_code == 422
    assert (await api.http.put("/auth/me", json={"name": "   "}, headers=api.aalia)).status_code == 422


# ---------------------------------------------------------------------------- delete account
async def test_patient_deletes_account_and_all_health_data(api):
    await trigger(api, hr=125)
    st = await state(api)
    # not during an active check-in
    r = await api.http.request("DELETE", "/auth/me", json={"password": DEMO_PASSWORD}, headers=api.aalia)
    assert r.status_code == 409
    await api.http.post(f"/alerts/{st['alert']['alert_id']}/stop", headers=api.aalia)
    assert (await api.http.request("DELETE", "/auth/me", json={"password": "wrong"}, headers=api.aalia)).status_code == 400
    r = await api.http.request("DELETE", "/auth/me", json={"password": DEMO_PASSWORD}, headers=api.aalia)
    assert r.status_code == 204
    assert (await api.http.get("/alerts/state", headers=api.aalia)).status_code == 401
    async with get_sessionmaker()() as s:
        u = (await s.execute(select(User).where(User.name == "Deleted user"))).scalar_one()
        assert u.email is None and u.phone == "" and u.password_hash is None and u.deleted_at is not None
        for model, col in ((Reading, Reading.user_id), (Alert, Alert.user_id), (PatientSetting, PatientSetting.patient_id),
                           (CaregiverLink, CaregiverLink.patient_id)):
            assert (await s.execute(select(model).where(col == u.user_id))).first() is None
    # the caregivers' copies of her alerts are gone too, and the email can be used again
    assert (await api.http.get("/notifications", headers=api.samira)).json()["items"] == []
    assert (await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": DEMO_PASSWORD})).status_code == 401


async def test_caregiver_deletes_account_patient_history_stays(api):
    from .test_flows import approve, to_caregiver_question
    await to_caregiver_question(api)
    await approve(api, True)
    inbox = (await api.http.get("/notifications", headers=api.samira)).json()["items"]
    aid = inbox[0]["alert_id"]
    assert (await api.http.post(f"/caregiver/alerts/{aid}/confirm", headers=api.samira)).status_code == 200
    r = await api.http.request("DELETE", "/auth/me", json={"password": DEMO_PASSWORD}, headers=api.samira)
    assert r.status_code == 204
    async with get_sessionmaker()() as s:
        assert len((await s.execute(select(CaregiverReply))).scalars().all()) >= 1  # Aalia's record keeps the reply
    cgs = [c["caregiver"]["name"] for c in (await api.http.get("/me/caregivers", headers=api.aalia)).json()]
    assert cgs == ["Samir"]  # no longer linked
    hist = (await api.http.get("/alerts/history", headers=api.aalia))
    assert hist.status_code == 200 and "Deleted user" in hist.text


# ---------------------------------------------------------------------------- demo accounts
async def test_demo_accounts_listed_and_one_tap_login(api):
    accounts = (await api.http.get("/auth/demo-accounts")).json()
    roles = {a["role"] for a in accounts}
    assert roles == {"patient", "caregiver", "doctor"} and len([a for a in accounts if a["role"] == "patient"]) >= 2
    assert all("password" not in a for a in accounts)
    r = await api.http.post("/auth/demo-login", json={"email": "karim@maganty.demo"})
    assert r.status_code == 200 and r.json()["role"] == "doctor"
    # only demo accounts
    await api.http.post("/auth/register", json=reg(email="real@example.com"))
    assert (await api.http.post("/auth/demo-login", json={"email": "real@example.com"})).status_code == 404


async def test_no_demo_accounts_in_production(api, settings_patch):
    settings_patch(app_env="production")
    assert (await api.http.get("/auth/demo-accounts")).status_code == 404
    assert (await api.http.post("/auth/demo-login", json={"email": "aalia@maganty.demo"})).status_code == 404
    # even with the published password, a demo account left in the database cannot sign in
    r = await api.http.post("/auth/login", json={"email": "aalia@maganty.demo", "password": DEMO_PASSWORD})
    assert r.status_code == 403
    assert (await api.http.get("/config")).json()["demo_accounts"] is False


async def test_demo_accounts_off_when_seed_disabled(api, settings_patch):
    settings_patch(seed_demo_data=False)
    assert (await api.http.get("/auth/demo-accounts")).status_code == 404


async def test_doctor_cannot_use_patient_or_caregiver_endpoints(api):
    d = bearer(await api.http.post("/auth/demo-login", json={"email": "karim@maganty.demo"}))
    for method, path in (("GET", "/alerts/state"), ("POST", "/readings"), ("GET", "/me/settings"),
                         ("GET", "/caregiver/patients"), ("POST", "/alerts/sos")):
        r = await api.http.request(method, path, headers=d, json={"heart_rate": 70, "oxygen": 98})
        assert r.status_code == 403, (method, path, r.status_code)


# ---------------------------------------------------------------------------- onboarding
async def test_onboarding_cannot_finish_without_the_consent_answer(api):
    r = await api.http.post("/auth/register", json=reg(email="onb@example.com"))
    h = bearer(r)
    st = (await api.http.get("/me/onboarding", headers=h)).json()
    assert st == {"onboarded": False, "consent_answered": False, "call_consent": False, "caregivers": 0,
                  "plan_items": 0, "language": "en"}
    assert (await api.http.post("/me/onboarding/complete", headers=h)).status_code == 409
    # "No" is a valid answer
    s = (await api.http.put("/me/settings", json={"call_consent": False}, headers=h)).json()
    assert s["consent_answered"] and not s["call_consent"] and s["consent_date"] is None
    assert (await api.http.post("/me/onboarding/complete", headers=h)).status_code == 200
    assert (await api.http.get("/auth/me", headers=h)).json()["onboarded"] is True


async def test_revoking_consent_clears_the_consent_date(api):
    s = (await api.http.put("/me/settings", json={"call_consent": False}, headers=api.aalia)).json()
    assert s["call_consent"] is False and s["consent_date"] is None
    s = (await api.http.put("/me/settings", json={"call_consent": True}, headers=api.aalia)).json()
    assert s["consent_date"] is not None


# ---------------------------------------------------------------------------- no call consent
async def _youssef(api):
    return await api.login("youssef@maganty.demo")


async def test_home_shows_call_consent_flag(api):
    y = await _youssef(api)
    assert (await api.http.get("/alerts/state", headers=y)).json()["call_consent"] is False
    assert (await state(api))["call_consent"] is True


async def test_no_consent_emergency_alerts_caregivers_without_a_call(api):
    y = await _youssef(api)
    r = await api.http.post("/alerts/sos", headers=y)
    assert r.status_code in (200, 201), r.text
    st = (await api.http.get("/alerts/state", headers=y)).json()
    a = st["alert"]
    assert a["state"] == "cancel_window"
    assert [x["tool"] for x in a["actions"]] == ["send_caregiver_alert"]  # no place_call at all
    await api.tick(11)
    st = (await api.http.get("/alerts/state", headers=y)).json()
    a = st["alert"]
    assert a["state"] == "closed" and a["outcome"] == "emergency"
    assert a["message"] == i18n.t("emergency_no_call", "fr")
    assert not [m for m in SimulatedProvider.outbox if m["type"] == "call"]
    em = await notes("emergency_alert")
    assert len(em) == 1 and em[0]["priority"] == "emergency"
    async with get_sessionmaker()() as s:  # every action still has exactly one approval
        acts = (await s.execute(select(Action))).scalars().all()
        assert all(x.tool == Tool.send_caregiver_alert for x in acts)


async def test_no_consent_escalation_sends_an_emergency_alert_not_a_call(api):
    """Caregiver alerted, nobody confirms in 2 minutes: without call consent the escalation is an
    EMERGENCY-priority alert to the caregivers (before Phase B it closed with 'nobody set up')."""
    y = await _youssef(api)
    await api.http.put("/me/settings", json={"language": "en"}, headers=y)
    from .test_flows import to_caregiver_question
    orig = api.aalia
    api.aalia = y  # the shared helpers act as "the patient"
    try:
        await to_caregiver_question(api)
        st = await state(api)
        await api.http.post(f"/alerts/{st['alert']['alert_id']}/approve", json={"approve": True}, headers=y)
        assert (await state(api))["alert"]["state"] == "awaiting_caregiver"
        await api.tick(121)
        st = await state(api)
        assert st["alert"]["state"] == "cancel_window" and st["alert"]["escalated"]
        await api.tick(11)
        st = await state(api)
    finally:
        api.aalia = orig
    assert st["alert"]["state"] == "closed" and st["alert"]["message"] == i18n.t("emergency_no_call", "en")
    assert len(await notes("caregiver_alert")) == 1 and len(await notes("emergency_alert")) == 1
    assert not [m for m in SimulatedProvider.outbox if m["type"] == "call"]


async def test_no_consent_and_no_caregivers_tells_patient_to_call(api):
    r = await api.http.post("/auth/register", json=reg(email="alone@example.com"))
    h = bearer(r)
    await api.http.put("/me/settings", json={"call_consent": False}, headers=h)
    await api.http.post("/readings", json={"heart_rate": 72, "oxygen": 97}, headers=h)
    assert (await api.http.post("/alerts/sos", headers=h)).status_code == 201
    a = (await api.http.get("/alerts/state", headers=h)).json()["alert"]
    assert a["state"] == "closed" and a["message"] == i18n.t("no_setup", "en")
    assert a["actions"] == []
