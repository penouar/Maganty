"""Phase D: data behind the new tabs - history with "why", "this was wrong" feedback, heart-rate trend,
"who saw my data", data export, test notification, caregiver quiet hours."""
from .conftest import answer, state, trigger
from .test_flows import approve, to_caregiver_question


async def _false_alarm(api):
    await trigger(api, hr=135)
    await answer(api, "fine")
    await answer(api, "yes")
    return (await state(api))["alert"]["alert_id"]


async def test_history_explains_why(api):
    aid = await _false_alarm(api)
    h = (await api.http.get("/alerts/history", headers=api.aalia)).json()
    item = next(x for x in h if x["alert_id"] == aid)
    assert item["outcome"] == "false_alarm" and item["readings"]["heart_rate"] == 135
    assert "unusual_heart_rate" in item["reasons"]
    assert [q["answer"] for q in item["questions"]] == ["fine", "yes"]
    assert item["feedback"] is None and item["message"]


async def test_feedback_only_on_finished_own_alerts(api):
    await trigger(api, hr=135)
    running = (await state(api))["alert"]["alert_id"]
    r = await api.http.post(f"/alerts/{running}/feedback", json={"verdict": "wrong"}, headers=api.aalia)
    assert r.status_code == 409
    await answer(api, "fine")
    await answer(api, "yes")
    r = await api.http.post(f"/alerts/{running}/feedback", json={"verdict": "wrong", "comment": "I was cycling"}, headers=api.aalia)
    assert r.status_code == 200
    r = await api.http.post(f"/alerts/{running}/feedback", json={"verdict": "right"}, headers=api.aalia)  # can change it
    assert r.json() == {"verdict": "right", "comment": None}
    h = (await api.http.get("/alerts/history", headers=api.aalia)).json()
    assert h[0]["feedback"]["verdict"] == "right"
    y = await api.login("youssef@maganty.demo")
    assert (await api.http.post(f"/alerts/{running}/feedback", json={"verdict": "wrong"}, headers=y)).status_code == 404
    assert (await api.http.post(f"/alerts/{running}/feedback", json={"verdict": "maybe"}, headers=api.aalia)).status_code == 422


async def test_feedback_never_changes_the_decision(api):
    aid = await _false_alarm(api)
    await api.http.post(f"/alerts/{aid}/feedback", json={"verdict": "wrong"}, headers=api.aalia)
    h = (await api.http.get("/alerts/history", headers=api.aalia)).json()
    assert next(x for x in h if x["alert_id"] == aid)["outcome"] == "false_alarm"


async def test_trend(api):
    r = (await api.http.get("/readings/trend?days=7", headers=api.aalia)).json()
    assert len(r["days"]) >= 6  # a week of seeded readings
    d = r["days"][0]
    assert d["hr_min"] <= d["hr_avg"] <= d["hr_max"] and d["count"] >= 1
    assert r["baseline"]["heart_rate"] > 0 and r["limits"]["hr_high"] == 120
    assert (await api.http.get("/readings/trend", headers=api.samira)).status_code == 403


async def test_who_saw_my_data(api):
    await to_caregiver_question(api)
    await approve(api, True)
    aid = (await api.http.get("/notifications", headers=api.samira)).json()["items"][0]["alert_id"]
    await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)
    karim = await api.login("karim@maganty.demo")
    pid = (await api.http.get("/auth/me", headers=api.aalia)).json()["user_id"]
    await api.http.get(f"/doctor/patients/{pid}", headers=karim)
    await api.http.post(f"/doctor/patients/{pid}/plan", json={"item_type": "medicine", "item": "X 1 mg"}, headers=karim)
    log = (await api.http.get("/me/access-log", headers=api.aalia)).json()
    seen = [(x["who"], x["what"]) for x in log]
    assert ("Samira", "alert_details") in seen and ("Dr. Karim", "record") in seen and ("Dr. Karim", "plan_change") in seen
    # nobody else's log
    y = await api.login("youssef@maganty.demo")
    assert (await api.http.get("/me/access-log", headers=y)).json() == []
    assert (await api.http.get("/me/access-log", headers=api.samira)).status_code == 403


async def test_export_my_data(api):
    await _false_alarm(api)
    e = (await api.http.get("/me/export", headers=api.aalia)).json()
    assert e["account"]["email"] == "aalia@maganty.demo"
    assert len(e["readings"]) > 20 and e["alerts"][0]["outcome"] == "false_alarm"
    assert {c["caregiver"]["name"] for c in e["caregivers"]} == {"Samira", "Samir"}
    assert e["medical_plan"] and "access_log" in e
    assert "password" not in str(e).lower()


async def test_test_notification(api):
    r = await api.http.post("/notifications/test", headers=api.samira)
    assert r.status_code == 201 and r.json()["kind"] == "test"
    items = (await api.http.get("/notifications", headers=api.samira)).json()["items"]
    assert items[0]["kind"] == "test"
    assert (await api.http.get("/notifications", headers=api.samir)).json()["items"] == []


async def test_quiet_hours(api):
    r = await api.http.put("/auth/me", json={"quiet_start": "22:00", "quiet_end": "07:00"}, headers=api.samira)
    assert r.status_code == 200 and r.json()["quiet_start"] == "22:00"
    assert (await api.http.put("/auth/me", json={"quiet_start": "25:00"}, headers=api.samira)).status_code == 422
    r = await api.http.put("/auth/me", json={"quiet_start": "", "quiet_end": ""}, headers=api.samira)
    assert r.json()["quiet_start"] is None
