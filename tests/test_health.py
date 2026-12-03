"""Phase F: richer plan, appointments, reminders (taken / later / missed -> caregivers), adherence in the model's
facts, re-measure of implausible readings, offline readings, emergency contact, "I'm on my way", "why?"."""
from datetime import timedelta

from sqlalchemy import select

from app import clock, reminders
from app.agent import tools
from app.db import get_sessionmaker
from app.models import Alert, Notification, Reading, Reminder, User
from app.providers import SimulatedProvider

from .conftest import answer, notes, state, trigger
from .test_flows import approve, to_caregiver_question


def go_to(hhmm: str, plus_minutes: int = 0):
    """Move the demo clock to the next local hh:mm (+ minutes)."""
    now = clock.now()
    target = reminders.at_local(reminders.local_date(now), hhmm) + timedelta(minutes=plus_minutes)
    while target <= now:
        target += timedelta(days=1)
    clock.advance((target - now).total_seconds())


async def sweep():
    async with get_sessionmaker()() as s:
        await reminders.sweep(s)


async def uid(api, h):
    return (await api.http.get("/auth/me", headers=h)).json()["user_id"]


# ---------------------------------------------------------------------------- plan + appointments
async def test_richer_plan_items(api):
    r = await api.http.post("/me/medical-plan", json={"item_type": "medicine", "item": "Furosemide", "dose": "40 mg",
                                                       "times": ["20:00", "08:00", "08:00"]}, headers=api.aalia)
    assert r.status_code == 201 and r.json()["times"] == ["08:00", "20:00"] and r.json()["dose"] == "40 mg"
    for t in ("food_eat", "food_avoid", "activity_avoid"):
        r = await api.http.post("/me/medical-plan", json={"item_type": t, "item": "x", "times": ["09:00"]}, headers=api.aalia)
        assert r.status_code == 201 and r.json()["times"] == []  # reminder times are for medicines only
    assert (await api.http.post("/me/medical-plan", json={"item_type": "medicine", "item": "y", "times": ["25:00"]},
                                headers=api.aalia)).status_code == 422
    plan = (await api.http.get("/me/medical-plan", headers=api.aalia)).json()
    assert {p["item_type"] for p in plan} >= {"medicine", "food_eat", "food_avoid", "activity_avoid", "restriction"}


async def test_appointments_patient_and_doctor(api):
    at = (clock.now() + timedelta(days=2)).isoformat()
    r = await api.http.post("/me/appointments", json={"title": "Cardiologist", "at": at, "place": "Clinic"}, headers=api.aalia)
    assert r.status_code == 201
    karim = await api.login("karim@maganty.demo")
    pid = await uid(api, api.aalia)
    r = await api.http.post(f"/doctor/patients/{pid}/appointments", json={"title": "ECG", "at": at}, headers=karim)
    assert r.status_code == 201
    got = (await api.http.get(f"/doctor/patients/{pid}/plan", headers=karim)).json()
    assert {a["title"] for a in got["appointments"]} == {"Cardiologist", "ECG"}
    y = await api.login("youssef@maganty.demo")  # Karim is only pending for Youssef
    yid = await uid(api, y)
    assert (await api.http.post(f"/doctor/patients/{yid}/appointments", json={"title": "x", "at": at}, headers=karim)).status_code == 404


# ---------------------------------------------------------------------------- reminders
async def test_medicine_reminder_taken(api):
    go_to("08:00", 5)  # Aalia takes Bisoprolol at 08:00
    await sweep()  # the scheduler creates due reminders every 30 s
    st = await state(api)
    rem = [r for r in st["reminders"] if r["kind"] == "medicine"]
    assert len(rem) == 1 and "Bisoprolol" in rem[0]["title"] and rem[0]["actions"] == ["later", "taken"]
    r = await api.http.post(f"/me/reminders/{rem[0]['reminder_id']}", json={"action": "taken"}, headers=api.aalia)
    assert r.json()["status"] == "taken"
    assert not [r for r in (await state(api))["reminders"] if r["kind"] == "medicine"]
    async with get_sessionmaker()() as s:
        assert await reminders.medicine_taken_today(s, await uid(api, api.aalia)) is True
    # a second answer is refused
    assert (await api.http.post(f"/me/reminders/{rem[0]['reminder_id']}", json={"action": "later"}, headers=api.aalia)).status_code == 409
    y = await api.login("youssef@maganty.demo")
    assert (await api.http.post(f"/me/reminders/{rem[0]['reminder_id']}", json={"action": "taken"}, headers=y)).status_code == 404


async def test_later_snoozes_then_missed_then_caregivers_told_once(api):
    go_to("08:00", 1)
    await sweep()
    rid = [r for r in (await state(api))["reminders"] if r["kind"] == "medicine"][0]["reminder_id"]
    await api.http.post(f"/me/reminders/{rid}", json={"action": "later"}, headers=api.aalia)
    assert not [r for r in (await state(api))["reminders"] if r["kind"] == "medicine"]  # snoozed
    clock.advance(31 * 60)
    assert [r for r in (await state(api))["reminders"] if r["kind"] == "medicine"]  # back after 30 min
    clock.advance(61 * 60)
    await sweep()
    async with get_sessionmaker()() as s:
        r = await s.get(Reminder, rid)
        assert r.status == "missed"
        assert await reminders.medicine_taken_today(s, r.user_id) is False
    assert not [n for n in await notes("missed_medicine") if n["data"]["patient"] == "Aalia"]  # one miss: nobody is told
    go_to("08:00", 1)  # the next day: missed again
    await sweep()
    clock.advance(61 * 60)
    await sweep()
    aalia = lambda: [n for n in await_notes if n["data"]["patient"] == "Aalia"]
    await_notes = await notes("missed_medicine")
    told = aalia()
    assert len(told) == 2 and all(n["priority"] == "normal" for n in told)  # Samira and Samir, accepted
    await sweep()
    await_notes = await notes("missed_medicine")
    assert len(aalia()) == 2  # not twice


async def test_missed_dose_reaches_the_model(api):
    go_to("08:00", 1)
    await sweep()
    clock.advance(61 * 60)
    await sweep()
    await trigger(api, hr=130)
    async with get_sessionmaker()() as s:
        from app.agent import orchestrator as orch
        alert = (await s.execute(orch._alert_query().order_by(Alert.alert_id.desc()).limit(1))).scalar_one()
        facts = await tools.build_facts(s, alert, "en", 5)
        assert facts.medicine_taken_today is False
        from app.agent.rich_mock import RichMockModel
        assert "missed_med" in RichMockModel().data_flags(facts)


async def test_restriction_reminder_once_a_day(api):
    go_to("09:00", 1)
    await sweep()
    rem = [r for r in (await state(api))["reminders"] if r["kind"] == "restriction"]
    assert {r["title"] for r in rem} == {"Avoid heavy exercise", "Salty food"}
    await api.http.post(f"/me/reminders/{rem[0]['reminder_id']}", json={"action": "seen"}, headers=api.aalia)
    assert len([r for r in (await state(api))["reminders"] if r["kind"] == "restriction"]) == 1


async def test_appointment_reminders_and_attended_question(api):
    at = clock.now() + timedelta(hours=20)
    r = await api.http.post("/me/appointments", json={"title": "Cardiologist", "at": at.isoformat()}, headers=api.aalia)
    aid = r.json()["appointment_id"]
    await sweep()
    assert [x for x in (await state(api))["reminders"] if x["kind"] == "appointment"]  # 24 h before
    clock.advance(21 * 3600 + 60)  # 1 h after the appointment
    await sweep()
    q = [x for x in (await state(api))["reminders"] if x["kind"] == "attended"]
    assert q and q[0]["actions"] == ["no", "yes"]
    await api.http.post(f"/me/reminders/{q[0]['reminder_id']}", json={"action": "yes"}, headers=api.aalia)
    appts = (await api.http.get("/me/appointments", headers=api.aalia)).json()
    assert next(a for a in appts if a["appointment_id"] == aid)["attended"] is True
    async with get_sessionmaker()() as s:
        assert await reminders.appointment_attended(s, await uid(api, api.aalia)) is True


# ---------------------------------------------------------------------------- re-measure
async def _reading(api, hr, ox=97, **kw):
    r = await api.http.post("/readings", json={"heart_rate": hr, "oxygen": ox, **kw}, headers=api.aalia)
    assert r.status_code == 201, r.text
    return r.json()


async def test_implausible_value_is_measured_again(api):
    r = await _reading(api, 235)
    assert r["remeasure"] and not r["triggered"]
    assert (await state(api))["remeasure"] is True
    clock.advance(5)
    r = await _reading(api, 74)
    assert not r["remeasure"] and not r["triggered"]
    assert (await state(api))["remeasure"] is False


async def test_two_odd_values_in_a_row_start_the_check_in(api):
    assert (await _reading(api, 25))["remeasure"]
    clock.advance(5)
    r = await _reading(api, 26)
    assert r["triggered"]  # never ignored twice
    assert (await state(api))["alert"]["state"] == "asking"


async def test_sudden_jump_is_measured_again(api):
    await _reading(api, 72)
    clock.advance(5)
    assert (await _reading(api, 150))["remeasure"]


async def test_implausible_values_do_not_count_in_the_baseline(api):
    from app import baseline
    async with get_sessionmaker()() as s:
        before = await baseline.personal_baseline(s, await uid(api, api.aalia))
    for _ in range(3):
        await _reading(api, 240)
        clock.advance(120)
    clock.advance(900)
    async with get_sessionmaker()() as s:
        after = await baseline.personal_baseline(s, await uid(api, api.aalia))
    assert after["heart_rate"] == before["heart_rate"]


# ---------------------------------------------------------------------------- offline readings
async def test_offline_readings_keep_their_time(api):
    old = (clock.now() - timedelta(minutes=10)).isoformat()
    r = await _reading(api, 80, 85, measured_at=old)  # low oxygen, but 10 minutes ago
    assert r["stale"] and not r["triggered"]
    async with get_sessionmaker()() as s:
        row = await s.get(Reading, r["reading_id"])
        assert row.queued and abs((clock.aware(row.time) - (clock.now() - timedelta(minutes=10))).total_seconds()) < 5
    recent = (clock.now() - timedelta(seconds=30)).isoformat()
    r = await _reading(api, 80, 85, measured_at=recent)
    assert r["triggered"]  # recent enough to act on
    for bad in ((clock.now() + timedelta(minutes=5)).isoformat(), (clock.now() - timedelta(days=2)).isoformat()):
        assert (await api.http.post("/readings", json={"heart_rate": 70, "oxygen": 97, "measured_at": bad},
                                    headers=api.aalia)).status_code == 422


# ---------------------------------------------------------------------------- emergency contact, on my way, why
async def test_emergency_contact_in_the_call_and_for_caregivers(api):
    s = (await api.http.put("/me/settings", json={"emergency_contact_name": "Hajja Zineb", "emergency_contact_phone": "+212 611 22 33 44"},
                            headers=api.aalia)).json()
    assert s["emergency_contact_name"] == "Hajja Zineb"
    await trigger(api, hr=130)
    await answer(api, "cant_breathe")
    await api.tick(11)
    call = [m for m in SimulatedProvider.outbox if m["type"] == "call"][0]
    assert "Hajja Zineb" in call["body"] and "+212 611 22 33 44" in call["body"]
    aid = (await api.http.get("/notifications", headers=api.samira)).json()["items"][0]["alert_id"]
    d = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).json()
    assert d["emergency_contact"]["name"] == "Hajja Zineb"


async def test_on_my_way(api):
    await to_caregiver_question(api)
    await approve(api, True)
    aid = (await api.http.get("/notifications", headers=api.samira)).json()["items"][0]["alert_id"]
    d = (await api.http.post(f"/caregiver/alerts/{aid}/on-my-way", headers=api.samira)).json()
    assert d["status"]["acknowledged_by_me"] and d["status"]["on_my_way_by_me"]
    st = await state(api)
    assert st["alert"]["on_the_way"] == ["Samira"] and "Samira" in st["alert"]["acknowledged_by"]
    assert st["alert"]["state"] == "closed"  # the acknowledgement stopped the 2-minute countdown
    await api.http.post(f"/caregiver/alerts/{aid}/on-my-way", headers=api.samira)  # twice: still one
    async with get_sessionmaker()() as s:
        from app.models import CaregiverReply, ReplyKind
        n = (await s.execute(select(CaregiverReply).where(CaregiverReply.kind == ReplyKind.on_my_way))).scalars().all()
        assert len(n) == 1
    assert (await api.http.post(f"/caregiver/alerts/{aid}/on-my-way", headers=await api.login("karim@maganty.demo"))).status_code == 403


async def test_result_explains_why(api):
    await trigger(api, hr=135)
    await answer(api, "fine")
    await answer(api, "yes")
    assert "unusual_heart_rate" in (await state(api))["alert"]["reasons"]


async def test_reminder_times_follow_the_patient_device_offset(api):
    """'08:00' means 08:00 on the patient's phone (time-zone databases disagree, e.g. Morocco UTC+0 vs +1)."""
    from datetime import timezone
    assert (await api.http.put("/me/settings", json={"utc_offset_minutes": 60}, headers=api.aalia)).status_code == 200
    async with get_sessionmaker()() as s:
        tz = await reminders.tz_for(s, await uid(api, api.aalia))
    assert tz.utcoffset(None) == timedelta(minutes=60)
    d = reminders.local_date(clock.now(), tz)
    assert reminders.at_local(d, "08:00", tz).astimezone(timezone.utc).hour == 7
    assert (await api.http.put("/me/settings", json={"utc_offset_minutes": 5000}, headers=api.aalia)).status_code == 422
