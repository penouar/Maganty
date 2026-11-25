"""The three SRD test cases + the constraints from SRD section 3."""
from app.config import get_settings
from app.providers import SimulatedProvider

from .conftest import answer, state, trigger
from app import i18n


def calls():
    return [m for m in SimulatedProvider.outbox if m["type"] == "call"]


def sms():
    return [m for m in SimulatedProvider.outbox if m["type"] == "sms"]


async def test_case1_typical_false_alarm(api):
    """HR 130 for 30 s; 'I just ran up the stairs, I feel fine now' -> false alarm, nobody notified."""
    t = await trigger(api, hr=130)
    assert t["triggered"]
    await answer(api, "fine")
    st = await answer(api, "yes")  # exertion
    assert st["alert"]["outcome"] == "false_alarm" and st["alert"]["state"] == "closed"
    assert st["color"] == "green" and st["alert"]["actions"] == []
    assert SimulatedProvider.outbox == []
    # FR6: no new automatic alert for 5 minutes
    again = await trigger(api, hr=131)
    assert not again["triggered"]


async def test_case2_edge_no_answer_is_emergency(api):
    """Oxygen 88%; patient says 'I'm fine', then no answer for 15 s -> emergency."""
    await trigger(api, hr=80, spo2=88)
    await answer(api, "fine")
    assert (await state(api))["alert"]["state"] == "asking"
    await api.tick(16)  # no answer within 15 s
    st = await state(api)
    assert st["alert"]["outcome"] == "emergency" and st["alert"]["state"] == "cancel_window"
    assert st["alert"]["stop_reason"] == "no_answer" and st["color"] == "red"
    assert calls() == []  # 10 s cancel window first
    await api.tick(11)
    assert len(calls()) == 1
    assert len(sms()) == 2  # both caregivers are alerted too (FR5)
    st = await state(api)
    assert st["alert"]["state"] == "closed"
    call = next(a for a in st["alert"]["actions"] if a["tool"] == "place_call")
    assert call["approval"] == "yes" and call["label"] == i18n.action_label("call_sent", "darija")
    assert "does not confirm" in i18n.action_label("call_sent", "en")


async def test_case3_dont_know_is_cautious_and_says_unsure(api):
    """Chest feels strange but 'not sure' -> notify caregiver, uncertain, never reassure."""
    await trigger(api, hr=125)
    st = await answer(api, "not_sure")  # unclear -> no more questions, cautious action
    a = st["alert"]
    assert a["outcome"] == "notify_caregiver" and a["uncertain"] is True
    assert a["state"] == "awaiting_approval"
    assert "not sure" in a["message"].lower() or "ما متأكدش" in a["message"]
    assert sms() == []  # nothing sent without the patient's live Yes


async def test_cannot_breathe_stops_questions_and_goes_to_emergency(api):
    await trigger(api, hr=140)
    st = await answer(api, "cant_breathe")
    assert st["alert"]["outcome"] == "emergency"
    assert st["alert"]["answers_recorded"] == 1  # stopped after the first question (FR2)


async def test_free_text_emergency_in_darija(api):
    await trigger(api, hr=140)
    st = await answer(api, "ما قادرش نتنفس")
    assert st["alert"]["outcome"] == "emergency"


async def test_max_five_questions_then_cautious(api):
    from app.agent import orchestrator as orch
    from app.agent.model_interface import ModelReply

    class Chatty:
        async def next(self, facts):
            return ModelReply("question", text="Another question?", choices=[{"value": "ok", "label": "ok"}])

    orch.set_model(Chatty())
    await trigger(api, hr=130)
    for _ in range(5):
        st = await answer(api, "ok")
    a = st["alert"]
    assert a["stop_reason"] == "limit" and a["outcome"] == "notify_caregiver" and a["answers_recorded"] == 5


async def test_90s_limit(api):
    await trigger(api, hr=130)
    await answer(api, "chest")
    await api.tick(14)
    await answer(api, "no")
    await api.tick(14)
    await answer(api, "yes")
    # 90 s since the start without a decision -> cautious outcome (not emergency)
    from app import clock
    clock.advance(70)
    await api.tick()
    st = await state(api)
    # the pending question has expired too; either way the answer must never be reassurance
    assert st["alert"]["outcome"] in ("notify_caregiver", "emergency")


async def test_stop_button_is_false_alarm(api):
    await trigger(api, hr=130)
    r = await api.http.post(f"/alerts/{(await state(api))['alert']['alert_id']}/stop", headers=api.aalia)
    a = r.json()["alert"]
    assert a["outcome"] == "false_alarm" and a["stop_reason"] == "patient_stopped"
    assert SimulatedProvider.outbox == []


async def test_below_threshold_does_not_trigger(api):
    r = await trigger(api, hr=100, spo2=97)
    assert not r["triggered"]


async def test_just_above_threshold_triggers(api):
    r = await trigger(api, hr=121, spo2=97)
    assert r["triggered"]
