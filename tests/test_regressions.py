"""Regressions found in the final pass (each test reproduced the bug before the fix)."""


async def _new_patient(api):
    r = await api.http.post("/auth/register", json={"name": "New", "email": "new.patient@example.com",
                                                    "password": "secret123", "phone": "+212600000099"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_check_in_works_before_the_first_watch_reading(api):
    """Bug: 'Start a check-in' showed a red error (409 'No reading yet') for every new patient."""
    h = await _new_patient(api)
    r = await api.http.post("/alerts/manual", headers=h)
    assert r.status_code == 201, r.text
    st = (await api.http.get("/alerts/state", headers=h)).json()
    q = st["alert"]["question"]
    assert st["alert"]["state"] == "asking" and q
    r = await api.http.post(f"/alerts/{st['alert']['alert_id']}/answer", json={"qa_id": q["qa_id"], "answer": "fine"}, headers=h)
    assert r.status_code == 200, r.text


async def test_emergency_button_is_never_blocked_by_a_missing_reading(api):
    h = await _new_patient(api)
    r = await api.http.post("/alerts/sos", headers=h)
    assert r.status_code == 201, r.text
    st = (await api.http.get("/alerts/state", headers=h)).json()
    assert st["alert"]["outcome"] == "emergency"


async def _speak(api, active):
    from .conftest import state
    st = await state(api)
    return await api.http.post(f"/alerts/{st['alert']['alert_id']}/speaking", json={"active": active}, headers=api.aalia)


async def test_voice_answer_is_not_lost_to_the_15_second_timer(api):
    """Bug: speaking + confirming a voice answer took longer than 15 s, the check-in escalated and the answer got a
    red 409. The countdown now pauses while the microphone listens (max 30 s per check-in)."""
    from .conftest import answer, state, trigger
    await trigger(api)
    assert (await _speak(api, True)).status_code == 200
    await api.tick(20)                       # 20 s of speaking: would have expired without the pause
    assert (await state(api))["alert"]["state"] == "asking"
    await _speak(api, False)
    await answer(api, "fine")                # the spoken answer is accepted


async def test_speaking_pause_is_capped_and_silence_still_escalates(api):
    from .conftest import state, trigger
    await trigger(api)
    await _speak(api, True)                  # the app never says "stopped"
    await api.tick(15 + 30 + 2)
    assert (await state(api))["alert"]["outcome"] == "emergency"
