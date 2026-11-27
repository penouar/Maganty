"""Caregiver alert flow, escalation, cancel window, retries, privacy."""
import pytest
from sqlalchemy import select

from app.agent import gate, tools
from app.db import get_sessionmaker
from app.models import Action, Approval
from app.providers import SimulatedProvider

from .conftest import answer, state, trigger
from app import i18n


def calls():
    return [m for m in SimulatedProvider.outbox if m["type"] == "call"]


def sms():
    return [m for m in SimulatedProvider.outbox if m["type"] == "sms"]


async def to_caregiver_question(api):
    await trigger(api, hr=125)
    await answer(api, "chest")
    await answer(api, "no")  # exertion
    st = await answer(api, "yes")  # persists at rest
    st = await answer(api, "yes")  # medicine taken
    return st


async def approve(api, yes=True):
    st = await state(api)
    r = await api.http.post(f"/alerts/{st['alert']['alert_id']}/approve", json={"approve": yes}, headers=api.aalia)
    assert r.status_code == 200, r.text
    return r.json()


async def test_caregiver_flow_delivery_seen_acknowledged(api):
    st = await to_caregiver_question(api)
    assert st["alert"]["outcome"] == "notify_caregiver" and st["alert"]["state"] == "awaiting_approval"
    st = await approve(api, True)
    assert st["alert"]["state"] == "awaiting_caregiver"
    assert len(sms()) == 2
    body = sms()[0]["body"]
    assert "125 bpm" in body and "maps.google.com" in body and "Bisoprolol" in body  # usability F05 + F07
    # delivery is not confirmed at first
    act = (await state(api))["alert"]["actions"][0]
    # honest wording, shown in the patient's language (default darija)
    assert act["status"] == "sent" and act["label"] == i18n.action_label("sent", "darija")
    assert "not confirmed" in i18n.action_label("sent", "en")
    await api.tick(4)  # simulated delivery receipt
    assert (await state(api))["alert"]["actions"][0]["status"] == "delivered"

    # caregiver opens the alert -> seen
    aid = st["alert"]["alert_id"]
    lst = (await api.http.get("/caregiver/alerts", headers=api.samira)).json()
    assert len(lst) == 1 and "maps" not in lst[0]["preview"]  # preview has no sensitive detail
    d = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).json()
    assert d["location"]["map_url"] and d["medical_context"] and d["next_step"]
    assert (await state(api))["alert"]["actions"][0]["status"] == "seen"
    # ... and confirms -> acknowledged, patient informed, countdown stops
    await api.http.post(f"/caregiver/alerts/{aid}/confirm", headers=api.samira)
    st = await state(api)
    assert st["alert"]["actions"][0]["status"] == "acknowledged" and st["alert"]["state"] == "closed"
    await api.tick(200)
    assert calls() == []  # nobody called 15 because a caregiver confirmed


async def test_no_caregiver_confirmation_escalates_to_call(api):
    await to_caregiver_question(api)
    await approve(api, True)
    await api.tick(121)  # nobody confirms within 2 minutes
    st = await state(api)
    assert st["alert"]["state"] == "cancel_window" and st["alert"]["escalated"] and st["color"] == "red"
    await api.tick(11)
    assert len(calls()) == 1


async def test_patient_declines_caregiver_alert(api):
    await to_caregiver_question(api)
    st = await approve(api, False)
    assert st["alert"]["state"] == "closed"
    assert st["alert"]["actions"][0]["status"] == "declined" and sms() == []


async def test_no_yes_no_answer_escalates(api):
    await to_caregiver_question(api)
    await api.tick(16)
    assert (await state(api))["alert"]["state"] == "cancel_window"


async def test_cancel_window(api):
    await trigger(api, hr=140)
    await answer(api, "cant_breathe")
    aid = (await state(api))["alert"]["alert_id"]
    r = await api.http.post(f"/alerts/{aid}/cancel", headers=api.aalia)
    a = r.json()["alert"]
    assert a["outcome"] == "false_alarm" and a["state"] == "closed"  # FR7: cancelled = false alarm
    await api.tick(30)
    assert SimulatedProvider.outbox == []
    assert {x["approval"] for x in a["actions"]} == {"cancelled"}


async def test_call_retries_three_times_then_sms_fallback(api):
    from app.config import get_settings
    get_settings().sim_call_failures = 3
    await trigger(api, hr=140)
    await answer(api, "cant_breathe")
    await api.tick(11)  # window ends -> try 1 fails
    assert (await state(api))["alert"]["state"] == "calling"
    await api.tick(10)  # try 2
    await api.tick(10)  # try 3
    st = await state(api)
    assert st["alert"]["state"] == "closed"
    call = next(a for a in st["alert"]["actions"] if a["tool"] == "place_call")
    assert call["status"] == "failed" and call["attempts"] == 3
    assert any("FAILED" in m["body"] for m in sms())  # NFR2 fallback


async def test_call_succeeds_on_retry(api):
    from app.config import get_settings
    get_settings().sim_call_failures = 1
    await trigger(api, hr=140)
    await answer(api, "need_help")
    await api.tick(11)
    await api.tick(10)
    st = await state(api)
    call = next(a for a in st["alert"]["actions"] if a["tool"] == "place_call")
    assert call["status"] == "sent" and call["attempts"] == 2


async def test_action_cannot_run_without_approval(api):
    await to_caregiver_question(api)
    async with get_sessionmaker()() as s:
        from app.agent import orchestrator as orch
        st = await state(api)
        alert = await orch.load_alert(s, st["alert"]["alert_id"])
        action = alert.actions[0]
        with pytest.raises(gate.NotApproved):
            await tools.send_caregiver_alert(s, alert, action, emergency=False)
    assert sms() == []


async def test_every_action_has_exactly_one_approval(api):
    await trigger(api, hr=140)
    await answer(api, "cant_breathe")
    await api.tick(11)
    async with get_sessionmaker()() as s:
        actions = (await s.execute(select(Action))).scalars().all()
        approvals = (await s.execute(select(Approval))).scalars().all()
        assert len(actions) == len(approvals) == 2
        assert {a.action_id for a in approvals} == {a.action_id for a in actions}


async def test_privacy_and_roles(api):
    await to_caregiver_question(api)
    await approve(api, True)
    aid = (await state(api))["alert"]["alert_id"]
    # patient endpoints are patient-only, caregiver endpoints caregiver-only
    assert (await api.http.get("/alerts/state", headers=api.samira)).status_code == 403
    assert (await api.http.get("/caregiver/alerts", headers=api.aalia)).status_code == 403
    assert (await api.http.get("/alerts/state")).status_code == 401
    # location/medical context are only shared when the patient allows it
    await api.http.put("/me/settings", json={"share_location": False, "share_medical_context": False}, headers=api.aalia)
    d = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).json()
    assert d["location"] is None and d["medical_context"] is None


async def test_unnotified_caregiver_cannot_see_alert(api):
    # a caregiver who was not notified (e.g. declined case) gets a 404
    await to_caregiver_question(api)
    aid = (await state(api))["alert"]["alert_id"]
    assert (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).status_code == 404


async def test_manual_help_button(api):
    await api.http.post("/readings", json={"heart_rate": 80, "oxygen": 97}, headers=api.aalia)
    r = await api.http.post("/alerts/manual", headers=api.aalia)
    assert r.status_code == 201
    assert (await state(api))["alert"]["question"]["text"]


async def test_demo_reset_clears_alerts_and_keeps_demo_setup(api):
    st = await to_caregiver_question(api)
    await api.http.put("/me/settings", json={"language": "en"}, headers=api.aalia)
    r = await api.http.post("/simulator/reset", headers=api.aalia)
    assert r.status_code == 200, r.text
    st = await state(api)
    assert st["alert"] is None and st["language"] == "darija"
    assert st["latest_reading"]["heart_rate"] == 72  # the seeded normal reading is back
    assert SimulatedProvider.outbox == []
    assert (await api.http.get("/caregiver/alerts", headers=api.samira)).json() == []
    assert len((await api.http.get("/me/caregivers", headers=api.aalia)).json()) == 2  # caregivers kept
    # tokens still work and a new check-in starts right away (no cool-down left over)
    assert (await trigger(api))["triggered"] is True


async def test_demo_normal_then_abnormal_reading_triggers(api):
    # demo flow: the presenter first sends a normal value, then an abnormal one (fast-forward)
    assert (await trigger(api, hr=72))["triggered"] is False
    r = await trigger(api, hr=130)
    assert r["triggered"] is True
    assert (await state(api))["alert"]["state"] == "asking"


async def test_emergency_button_from_idle_question_and_waiting(api):
    # from idle: straight to the cancel window, the cancel still works
    st = (await api.http.post("/alerts/sos", headers=api.aalia)).json()
    assert st["alert"]["state"] == "cancel_window" and st["alert"]["trigger_source"] == "sos"
    st = (await api.http.post(f"/alerts/{st['alert']['alert_id']}/cancel", headers=api.aalia)).json()
    assert st["alert"]["state"] == "closed"
    # during a question
    await trigger(api, hr=130)
    st = (await api.http.post("/alerts/sos", headers=api.aalia)).json()
    assert st["alert"]["state"] == "cancel_window" and st["alert"]["outcome"] == "emergency"
    await api.tick(11)
    assert len(calls()) == 1
    # while waiting for a caregiver: adds the call, does not alert the caregivers twice
    SimulatedProvider.reset()
    await api.http.post("/simulator/reset", headers=api.aalia)
    await to_caregiver_question(api)
    a = (await state(api))["alert"]["alert_id"]
    await api.http.post(f"/alerts/{a}/approve", json={"approve": True}, headers=api.aalia)
    assert len(sms()) == 2
    cg = (await api.http.get(f"/caregiver/alerts/{a}", headers=api.samira)).json()
    assert cg["seconds_left"] and cg["seconds_left"] > 100
    st = (await api.http.post("/alerts/sos", headers=api.aalia)).json()
    assert st["alert"]["state"] == "cancel_window"
    await api.tick(11)
    assert len(calls()) == 1 and len(sms()) == 2
    cg = (await api.http.get(f"/caregiver/alerts/{a}", headers=api.samira)).json()
    assert cg["call_status"] == "sent" and cg["outcome"] == "emergency"


async def test_pause_monitoring_blocks_watch_but_not_manual(api):
    r = await api.http.put("/me/monitoring", json={"paused": True}, headers=api.aalia)
    assert r.status_code == 200
    assert (await state(api))["paused"] is True
    pts = (await api.http.get("/caregiver/patients", headers=api.samira)).json()
    assert pts[0]["name"] == "Aalia" and pts[0]["paused"] is True and pts[0]["latest_reading"]
    r = await trigger(api, hr=130)
    assert r["triggered"] is False and r["paused"] is True
    assert (await api.http.post("/alerts/manual", headers=api.aalia)).status_code == 201  # manual still works
    await api.http.post(f"/alerts/{(await state(api))['alert']['alert_id']}/stop", headers=api.aalia)
    await api.http.put("/me/monitoring", json={"paused": False}, headers=api.aalia)
    await api.tick(301)
    assert (await trigger(api, hr=130))["triggered"] is True


async def test_patient_sees_who_acknowledged(api):
    await to_caregiver_question(api)
    a = (await state(api))["alert"]["alert_id"]
    await api.http.post(f"/alerts/{a}/approve", json={"approve": True}, headers=api.aalia)
    await api.http.post(f"/caregiver/alerts/{a}/confirm", headers=api.samira)
    st = await state(api)
    assert st["alert"]["acknowledged_by"] == ["Samira"] and st["caregivers"] == ["Samira", "Samir"]
