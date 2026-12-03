from datetime import datetime, timedelta, timezone

from app.agent.guardrails import contains_medical_advice, enforce, is_emergency_answer
from app.config import Settings
from app.models import Outcome, Reading
from app.rules import should_trigger

S = Settings()
NOW = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)


def rd(hr, spo2, secs_ago):
    return Reading(heart_rate=hr, oxygen=spo2, time=NOW - timedelta(seconds=secs_ago))


def test_hr_must_be_sustained_30s():
    recent = [rd(130, 97, 20), rd(131, 97, 10), rd(130, 97, 0)]
    assert not should_trigger(recent, recent[-1], NOW, S)
    recent = [rd(130, 97, 35), rd(131, 97, 20), rd(130, 97, 0)]
    assert should_trigger(recent, recent[-1], NOW, S)


def test_normal_reading_in_between_resets_the_timer():
    recent = [rd(130, 97, 40), rd(80, 97, 20), rd(130, 97, 0)]
    assert not should_trigger(recent, recent[-1], NOW, S)


def test_low_hr_and_low_oxygen():
    r = [rd(38, 97, 35), rd(38, 97, 0)]
    assert should_trigger(r, r[-1], NOW, S)
    r = [rd(80, 91, 0)]
    assert should_trigger(r, r[-1], NOW, S)  # oxygen triggers immediately
    r = [rd(80, 92, 0)]
    assert not should_trigger(r, r[-1], NOW, S)


def kw(**o):
    d = dict(uncertain=False, reason="r", answers=[], latest_spo2=97, spo2_low=92, unanswered=False)
    d.update(o)
    return d


def test_guardrails_never_reassure_when_unanswered_or_help_needed():
    assert enforce(Outcome.false_alarm, **kw(unanswered=True)).outcome == Outcome.emergency
    assert enforce(Outcome.need_doctor, **kw(answers=["cant_breathe"])).outcome == Outcome.emergency
    assert enforce(Outcome.false_alarm, **kw(answers=["I need help"])).outcome == Outcome.emergency


def test_guardrails_unclear_and_low_oxygen():
    v = enforce(Outcome.false_alarm, **kw(answers=["not_sure"]))
    assert v.outcome == Outcome.notify_caregiver and v.uncertain
    assert enforce(Outcome.need_doctor, **kw(latest_spo2=88)).outcome == Outcome.notify_caregiver


def test_no_medical_advice_text():
    assert contains_medical_advice("You are having a heart attack")
    assert contains_medical_advice("take 2 aspirin")
    assert not contains_medical_advice("Patient feels fine and just exerted themselves.")
    v = enforce(Outcome.notify_caregiver, **kw(reason="you have a heart attack"))
    assert "heart attack" not in v.reason


def test_emergency_phrases():
    for p in ["I can't breathe", "je ne peux pas respirer", "ما قادرش نتنفس", "need_help", "au secours"]:
        assert is_emergency_answer(p)
    assert not is_emergency_answer("I feel fine")


def test_clock_not_before_moves_forward_only():
    from datetime import timedelta
    from app import clock
    clock.reset()
    clock.not_before(clock.now() - timedelta(minutes=5))   # past: no change
    assert abs((clock.now() - clock.now()).total_seconds()) < 1
    future = clock.now() + timedelta(minutes=10)
    clock.not_before(future)
    assert clock.now() >= future
    clock.reset()


async def test_scheduler_keeps_going_when_one_alert_breaks(api, monkeypatch):
    """Audit fix: one broken alert must not freeze every other alert's deadlines."""
    from app.agent import orchestrator as orch
    from .conftest import state, trigger
    await trigger(api)
    real = orch._tick_one
    calls = []

    async def boom(session, aid, now):
        calls.append(aid)
        if len(calls) == 1:
            raise RuntimeError("broken alert")
        return await real(session, aid, now)
    monkeypatch.setattr(orch, "_tick_one", boom)
    await api.tick(16)   # first attempt fails and is rolled back...
    assert (await state(api))["alert"]["state"] == "asking"
    await api.tick(0)    # ...the next tick still handles it
    assert (await state(api))["alert"]["outcome"] == "emergency"


async def test_emails_are_case_insensitive(api):
    from app.seed import DEMO_PASSWORD
    r = await api.http.post("/auth/login", json={"email": "  AALIA@Maganty.Demo ", "password": DEMO_PASSWORD})
    assert r.status_code == 200
    body = {"name": "X", "password": "long-enough-1", "phone": "+212600", "accept_terms": True}
    assert (await api.http.post("/auth/register", json={**body, "email": "Case@Example.com"})).status_code == 201
    r = await api.http.post("/auth/register", json={**body, "email": "  case@example.COM"})
    assert r.status_code == 409


async def test_patient_cannot_create_caregiver_accounts(api):
    """Phase C: a patient can only INVITE an existing caregiver (or share a code); never create or claim an account."""
    assert (await api.http.post("/me/caregivers", headers=api.aalia,
                                json={"name": "Mallory", "phone": "+1", "email": "mallory@example.com"})).status_code == 405
    r = await api.http.post("/me/caregivers/invite", headers=api.aalia, json={"contact": "mallory@example.com"})
    assert r.status_code == 404
    assert (await api.http.post("/auth/login", json={"email": "mallory@example.com", "password": "x"})).status_code == 401
