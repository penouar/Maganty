"""Phase C: caregiver invitations (search / link / code), only ACCEPTED caregivers get alerts or data, per-caregiver
sharing, priority, max 5, caregiver leaves, several patients, doctor linking, reachability."""
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.db import get_sessionmaker
from app.main import app
from app.models import CaregiverLink, Notification
from app.security import real_now

from .conftest import answer, notes, state, trigger
from .test_flows import approve, to_caregiver_question

PW = "caregiver-pass-1"


def reg(role="caregiver", email="nadia@example.com", **kw):
    return {"role": role, "name": "Nadia", "email": email, "phone": "+212 611 111 111", "password": PW,
            "language": "en", "accept_terms": True, **kw}


def bearer(r) -> dict:
    return {"Authorization": "Bearer " + r.json()["access_token"]}


async def new_caregiver(api, email="nadia@example.com", phone="+212 611 111 111") -> dict:
    r = await api.http.post("/auth/register", json=reg(email=email, phone=phone))
    assert r.status_code == 201, r.text
    return bearer(r)


async def links_of(api, h=None):
    return (await api.http.get("/me/caregivers", headers=h or api.aalia)).json()


async def notify_caregivers(api):
    await to_caregiver_question(api)
    await approve(api, True)


# ---------------------------------------------------------------------------- search invitations
async def test_invite_by_email_pending_until_accepted(api):
    nadia = await new_caregiver(api)
    r = await api.http.post("/me/caregivers/invite", json={"contact": "NADIA@example.com", "relationship": "friend"}, headers=api.aalia)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending" and r.json()["relationship"] == "friend"
    # she gets an in-app invitation
    inbox = (await api.http.get("/notifications", headers=nadia)).json()["items"]
    assert inbox[0]["kind"] == "invitation" and inbox[0]["data"]["patient"] == "Aalia"
    # pending: no alert, no patient, no data
    await notify_caregivers(api)
    async with get_sessionmaker()() as s:
        nid = (await api.http.get("/auth/me", headers=nadia)).json()["user_id"]
        got = (await s.execute(select(Notification).where(Notification.user_id == nid, Notification.kind != "invitation"))).scalars().all()
        assert got == []
    assert (await api.http.get("/caregiver/patients", headers=nadia)).json() == []
    # accept
    inv = (await api.http.get("/caregiver/invitations", headers=nadia)).json()
    assert len(inv) == 1 and inv[0]["patient"]["name"] == "Aalia"
    assert (await api.http.post(f"/caregiver/invitations/{inv[0]['link_id']}/accept", headers=nadia)).json()["status"] == "accepted"
    assert [p["name"] for p in (await api.http.get("/caregiver/patients", headers=nadia)).json()] == ["Aalia"]
    assert "Nadia" in (await state(api))["caregivers"]


async def test_invite_by_phone_and_errors(api):
    await new_caregiver(api, phone="+212 (0) 611-22-33-44")
    r = await api.http.post("/me/caregivers/invite", json={"contact": "+212 0 611 22 33 44"}, headers=api.aalia)
    assert r.status_code == 201, r.text
    assert (await api.http.post("/me/caregivers/invite", json={"contact": "+21206112233 44"}, headers=api.aalia)).status_code == 409
    # unknown, or not a caregiver (a patient's email) -> same 404
    for contact in ("ghost@example.com", "youssef@maganty.demo", "+1 555 000"):
        assert (await api.http.post("/me/caregivers/invite", json={"contact": contact}, headers=api.aalia)).status_code == 404
    # already accepted
    assert (await api.http.post("/me/caregivers/invite", json={"contact": "samira@maganty.demo"}, headers=api.aalia)).status_code == 409


async def test_declined_invitation_can_be_sent_again(api):
    nadia = await new_caregiver(api)
    await api.http.post("/me/caregivers/invite", json={"contact": "nadia@example.com"}, headers=api.aalia)
    lid = (await api.http.get("/caregiver/invitations", headers=nadia)).json()[0]["link_id"]
    assert (await api.http.post(f"/caregiver/invitations/{lid}/decline", headers=nadia)).status_code == 200
    assert [x["status"] for x in await links_of(api) if x["caregiver"] and x["caregiver"]["name"] == "Nadia"] == ["declined"]
    assert (await api.http.post(f"/caregiver/invitations/{lid}/accept", headers=nadia)).status_code == 404  # too late
    r = await api.http.post("/me/caregivers/invite", json={"contact": "nadia@example.com"}, headers=api.aalia)
    assert r.status_code == 201 and r.json()["link_id"] == lid  # one link per pair, re-used


async def test_someone_elses_invitation_cannot_be_answered(api):
    await new_caregiver(api)
    await api.http.post("/me/caregivers/invite", json={"contact": "nadia@example.com"}, headers=api.aalia)
    lid = [x for x in await links_of(api) if x["status"] == "pending"][0]["link_id"]
    assert (await api.http.post(f"/caregiver/invitations/{lid}/accept", headers=api.samira)).status_code == 404
    assert (await api.http.post(f"/caregiver/invitations/{lid}/accept", headers=api.aalia)).status_code == 403


# ---------------------------------------------------------------------------- code / link / QR invitations
async def test_code_invite_register_and_accept_in_one_flow(api):
    r = await api.http.post("/me/caregivers/code", json={"relationship": "grandchild"}, headers=api.aalia)
    assert r.status_code == 201
    inv = r.json()["invite"]
    code = inv["code"]
    assert len(code) == 9 and code[4] == "-" and inv["url"].endswith("/invite/" + code.replace("-", ""))
    # public preview (first name only), case / dash insensitive
    info = (await api.http.get(f"/invites/{code.lower()}")).json()
    assert info["patient_name"] == "Aalia" and info["relationship"] == "grandchild"
    # a patient or doctor account cannot use it at registration
    assert (await api.http.post("/auth/register", json=reg("patient", email="p2@example.com", invite_code=code))).status_code == 422
    # register = accept
    r = await api.http.post("/auth/register", json=reg(email="omar@example.com", invite_code=code))
    assert r.status_code == 201, r.text
    assert [p["name"] for p in (await api.http.get("/caregiver/patients", headers=bearer(r))).json()] == ["Aalia"]
    # single use
    assert (await api.http.get(f"/invites/{code}")).status_code == 404
    assert (await api.http.post("/auth/register", json=reg(email="eve@example.com", invite_code=code))).status_code == 404
    assert (await api.http.get("/auth/me", headers=bearer(r))).status_code == 200


async def test_code_invite_accept_when_signed_in_and_decline(api):
    nadia = await new_caregiver(api)
    c1 = (await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)).json()["invite"]["code"]
    c2 = (await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)).json()["invite"]["code"]
    assert (await api.http.post(f"/invites/{c1}/accept", headers=api.aalia)).status_code == 403  # patients cannot
    assert (await api.http.post(f"/invites/{c2}/decline", headers=nadia)).json()["status"] == "declined"
    r = await api.http.post(f"/invites/{c1}/accept", headers=nadia)
    assert r.status_code == 200 and r.json()["patient"]["name"] == "Aalia"


async def test_code_from_a_caregiver_already_linked_reuses_the_link(api):
    code = (await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)).json()["invite"]["code"]
    assert (await api.http.post(f"/invites/{code}/accept", headers=api.samira)).status_code == 200
    accepted = [x for x in await links_of(api) if x["status"] == "accepted"]
    assert sorted(x["caregiver"]["name"] for x in accepted) == ["Samir", "Samira"]  # no duplicate Samira


async def test_code_expires_after_7_days(api):
    code = (await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)).json()["invite"]["code"]
    async with get_sessionmaker()() as s:
        for link in (await s.execute(select(CaregiverLink).where(CaregiverLink.invite_code.is_not(None)))).scalars():
            link.invite_expires_at = real_now() - timedelta(seconds=1)
        await s.commit()
    assert (await api.http.get(f"/invites/{code}")).status_code == 404
    assert [x["status"] for x in await links_of(api) if x["caregiver"] is None] == ["expired"]


async def test_wrong_codes_are_rate_limited(api):
    from app.config import get_settings
    s = get_settings()
    saved, s.rate_login_per_ip = s.rate_login_per_ip, 3
    try:
        codes = [(await api.http.get(f"/invites/ABCD-EFG{i}")).status_code for i in range(4)]
    finally:
        s.rate_login_per_ip = saved
    assert codes == [404, 404, 404, 429]


# ---------------------------------------------------------------------------- limits, order, edits, removal
async def test_max_five_caregivers(api):
    for _ in range(3):  # Aalia already has 2 accepted
        assert (await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)).status_code == 201
    r = await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)
    assert r.status_code == 409 and "at most 5" in r.text
    # removing one frees a place
    lid = [x for x in await links_of(api) if x["status"] == "pending"][0]["link_id"]
    assert (await api.http.delete(f"/me/caregivers/{lid}", headers=api.aalia)).status_code == 204
    assert (await api.http.post("/me/caregivers/code", json={}, headers=api.aalia)).status_code == 201


async def test_priority_order_is_the_notification_order_but_everyone_is_alerted(api):
    ls = await links_of(api)
    assert [x["caregiver"]["name"] for x in ls] == ["Samira", "Samir"]
    r = await api.http.put("/me/caregivers/order", json={"link_ids": [ls[1]["link_id"], ls[0]["link_id"]]}, headers=api.aalia)
    assert [x["caregiver"]["name"] for x in r.json()] == ["Samir", "Samira"]
    await notify_caregivers(api)
    got = await notes("caregiver_alert")
    assert len(got) == 2  # all at once, never one after the other
    assert (await state(api))["caregivers"] == ["Samir", "Samira"]
    assert (await api.http.put("/me/caregivers/order", json={"link_ids": [999]}, headers=api.aalia)).status_code == 404


async def test_removed_caregiver_loses_access_immediately(api):
    await notify_caregivers(api)
    aid = (await api.http.get("/notifications", headers=api.samira)).json()["items"][0]["alert_id"]
    assert (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).status_code == 200
    lid = [x for x in await links_of(api) if x["caregiver"]["name"] == "Samira"][0]["link_id"]
    assert (await api.http.delete(f"/me/caregivers/{lid}", headers=api.aalia)).status_code == 204
    assert (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).status_code == 404
    assert (await api.http.post(f"/caregiver/alerts/{aid}/confirm", headers=api.samira)).status_code == 404
    assert (await api.http.get("/caregiver/alerts", headers=api.samira)).json() == []
    assert (await api.http.get("/caregiver/patients", headers=api.samira)).json()[0]["name"] == "Youssef"
    # Samir still works, and the next alert only goes to him
    assert (await api.http.post(f"/caregiver/alerts/{aid}/confirm", headers=api.samir)).status_code == 200
    await api.tick(1)
    await api.http.post("/dev/skip?seconds=301", headers=api.aalia)
    await notify_caregivers(api)
    latest = (await notes("caregiver_alert"))[-1]
    sid = (await api.http.get("/auth/me", headers=api.samir)).json()["user_id"]
    async with get_sessionmaker()() as s:
        n = await s.get(Notification, latest["notification_id"])
        assert n.user_id == sid


async def test_only_accepted_caregivers_count_for_emergencies(api):
    """A patient whose only caregiver has not accepted yet is treated like a patient without caregivers."""
    r = await api.http.post("/auth/register", json=reg("patient", email="solo@example.com"))
    h = bearer(r)
    await new_caregiver(api, email="late@example.com", phone="+212 699 999 999")
    await api.http.post("/me/caregivers/invite", json={"contact": "late@example.com"}, headers=h)
    await api.http.put("/me/settings", json={"call_consent": False}, headers=h)
    await api.http.post("/readings", json={"heart_rate": 72, "oxygen": 97}, headers=h)
    await api.http.post("/alerts/sos", headers=h)
    a = (await api.http.get("/alerts/state", headers=h)).json()["alert"]
    assert a["state"] == "closed" and a["actions"] == []  # nobody to alert, told to call 15 (no_setup)


async def test_per_caregiver_sharing(api):
    await notify_caregivers(api)
    aid = (await api.http.get("/notifications", headers=api.samira)).json()["items"][0]["alert_id"]
    d = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).json()
    assert d["location"] is not None and d["medical_context"] is not None
    lid = [x for x in await links_of(api) if x["caregiver"]["name"] == "Samira"][0]["link_id"]
    r = await api.http.put(f"/me/caregivers/{lid}", json={"share_location": False, "share_medical_context": False,
                                                          "relationship": "spouse"}, headers=api.aalia)
    assert r.status_code == 200 and r.json()["relationship"] == "spouse"
    d = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).json()
    assert d["location"] is None and d["medical_context"] is None
    d2 = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samir)).json()
    assert d2["location"] is not None  # Samir still allowed


async def test_history_only_when_shared_and_only_closed_alerts(api):
    await trigger(api, hr=135)
    # Samira: history shared (demo), Samir: not shared
    aalia_id = (await api.http.get("/auth/me", headers=api.aalia)).json()["user_id"]
    assert (await api.http.get(f"/caregiver/patients/{aalia_id}/history", headers=api.samira)).json() == []  # still running
    assert (await api.http.get(f"/caregiver/patients/{aalia_id}/history", headers=api.samir)).status_code == 403
    await answer(api, "fine")
    await answer(api, "yes")
    h = (await api.http.get(f"/caregiver/patients/{aalia_id}/history", headers=api.samira)).json()
    assert len(h) == 1 and h[0]["outcome"] == "false_alarm" and h[0]["readings"]["heart_rate"] == 135
    youssef = [p for p in (await api.http.get("/caregiver/patients", headers=api.samira)).json() if p["name"] == "Youssef"][0]
    assert (await api.http.get(f"/caregiver/patients/{youssef['user_id'] + 1000}/history", headers=api.samira)).status_code == 404


async def test_caregiver_follows_several_patients_and_can_leave(api):
    pats = (await api.http.get("/caregiver/patients", headers=api.samira)).json()
    assert sorted(p["name"] for p in pats) == ["Aalia", "Youssef"]
    assert {p["relationship"] for p in pats} == {"child", "neighbour"}
    yid = [p for p in pats if p["name"] == "Youssef"][0]["user_id"]
    assert (await api.http.post(f"/caregiver/patients/{yid}/leave", headers=api.samira)).status_code == 204
    assert [p["name"] for p in (await api.http.get("/caregiver/patients", headers=api.samira)).json()] == ["Aalia"]
    y = await api.login("youssef@maganty.demo")
    assert (await api.http.get("/alerts/state", headers=y)).json()["caregivers"] == []


async def test_other_patients_links_are_not_reachable(api):
    y = await api.login("youssef@maganty.demo")
    aalia_link = (await links_of(api))[0]["link_id"]
    assert (await api.http.put(f"/me/caregivers/{aalia_link}", json={"share_history": True}, headers=y)).status_code == 404
    assert (await api.http.delete(f"/me/caregivers/{aalia_link}", headers=y)).status_code == 404


async def test_reachability_is_reported(api):
    await api.http.post("/notifications/presence", json={"notifications": "denied"}, headers=api.samir)
    await api.http.get("/caregiver/patients", headers=api.samira)  # opens the app
    st = await state(api)
    by = {c["name"]: c for c in st["caregiver_status"]}
    assert by["Samira"]["reachable"] is True and by["Samira"]["last_seen"]
    assert by["Samir"]["notifications"] == "denied" and by["Samir"]["reachable"] is False
    ls = {x["caregiver"]["name"]: x for x in await links_of(api)}
    assert ls["Samira"]["reachability"]["last_seen"]
    assert (await api.http.post("/notifications/presence", json={"notifications": "maybe"}, headers=api.samir)).status_code == 422


async def test_onboarding_counts_pending_invitations(api):
    r = await api.http.post("/auth/register", json=reg("patient", email="onb2@example.com"))
    h = bearer(r)
    await api.http.post("/me/caregivers/code", json={}, headers=h)
    assert (await api.http.get("/me/onboarding", headers=h)).json()["caregivers"] == 1


# ---------------------------------------------------------------------------- doctors
async def _doctor(api, email="dr.lina@example.com"):
    r = await api.http.post("/auth/register", json=reg("doctor", email=email))
    return bearer(r)


async def test_doctor_requests_access_patient_approves(api):
    d = await _doctor(api)
    r = await api.http.post("/doctor/requests", json={"contact": "aalia@maganty.demo"}, headers=d)
    assert r.status_code == 201
    assert (await api.http.post("/doctor/requests", json={"contact": "aalia@maganty.demo"}, headers=d)).status_code == 409
    assert (await api.http.post("/doctor/requests", json={"contact": "samira@maganty.demo"}, headers=d)).status_code == 404
    pats = (await api.http.get("/doctor/patients", headers=d)).json()
    assert pats[0]["status"] == "pending" and "phone" not in pats[0]["patient"]
    pid = pats[0]["patient"]["user_id"]
    assert (await api.http.get(f"/doctor/patients/{pid}", headers=d)).status_code == 404  # not approved yet
    assert (await state(api))["doctor_requests"] == 1
    docs = (await api.http.get("/me/doctors", headers=api.aalia)).json()
    lid = [x for x in docs if x["doctor"]["email"] == "dr.lina@example.com"][0]["link_id"]
    assert (await api.http.post(f"/me/doctors/{lid}/approve", headers=api.aalia)).status_code == 200
    det = (await api.http.get(f"/doctor/patients/{pid}", headers=d)).json()
    assert det["patient"]["name"] == "Aalia" and any("Bisoprolol" in x["item"] for x in det["plan"])


async def test_doctor_edits_plan_and_never_sees_live_alerts(api):
    karim = await api.login("karim@maganty.demo")  # approved by Aalia in the demo data
    pid = [p for p in (await api.http.get("/doctor/patients", headers=karim)).json() if p["status"] == "accepted"][0]["patient"]["user_id"]
    r = await api.http.post(f"/doctor/patients/{pid}/plan", json={"item_type": "restriction", "item": "No salt"}, headers=karim)
    assert r.status_code == 201
    assert any(x["item"] == "No salt" for x in (await api.http.get("/me/medical-plan", headers=api.aalia)).json())
    assert (await api.http.delete(f"/doctor/patients/{pid}/plan/{r.json()['plan_id']}", headers=karim)).status_code == 204
    await notify_caregivers(api)
    # a running alert: not in the doctor's history, no notification, no caregiver endpoints
    assert (await api.http.get(f"/doctor/patients/{pid}/history", headers=karim)).json() == []
    assert (await api.http.get("/notifications", headers=karim)).json()["items"] == []
    assert (await api.http.get("/caregiver/alerts", headers=karim)).status_code == 403


async def test_doctor_pending_request_gives_nothing_and_patient_can_remove(api):
    karim = await api.login("karim@maganty.demo")
    pats = {p["patient"]["name"]: p for p in (await api.http.get("/doctor/patients", headers=karim)).json()}
    assert pats["Youssef"]["status"] == "pending"
    yid = pats["Youssef"]["patient"]["user_id"]
    assert (await api.http.get(f"/doctor/patients/{yid}/history", headers=karim)).status_code == 404
    assert (await api.http.post(f"/doctor/patients/{yid}/plan", json={"item_type": "medicine", "item": "X"}, headers=karim)).status_code == 404
    lid = (await api.http.get("/me/doctors", headers=api.aalia)).json()[0]["link_id"]
    assert (await api.http.delete(f"/me/doctors/{lid}", headers=api.aalia)).status_code == 204
    aid = pats["Aalia"]["patient"]["user_id"]
    assert (await api.http.get(f"/doctor/patients/{aid}", headers=karim)).status_code == 404


async def test_doctor_link_of_another_patient_cannot_be_approved(api):
    y = await api.login("youssef@maganty.demo")
    lid = (await api.http.get("/me/doctors", headers=y)).json()[0]["link_id"]
    assert (await api.http.post(f"/me/doctors/{lid}/approve", headers=api.aalia)).status_code == 404
    assert (await api.http.post(f"/me/doctors/{lid}/approve", headers=y)).status_code == 200
