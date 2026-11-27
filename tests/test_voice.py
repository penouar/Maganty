"""Phase 2: voice answers. Same answer endpoint as taps, emergency words first, cautious mapping, capped pause."""
import pytest

from app.agent.guardrails import is_emergency_answer
from app.agent.orchestrator import resolve_answer
from app.config import get_settings
from app.voice import match_choice

from .conftest import state, trigger

HOW_FEEL = [{"value": v, "label": l} for v, l in (("fine", "I feel fine"), ("chest", "Chest discomfort"), ("dizzy", "Dizzy"),
                                                   ("not_sure", "I'm not sure"), ("cant_breathe", "I can't breathe"),
                                                   ("need_help", "I need help"))]
YES_NO = [{"value": "yes", "label": "Yes"}, {"value": "no", "label": "No"}, {"value": "not_sure", "label": "Not sure"}]


@pytest.mark.parametrize("text", [
    # English (incl. speech-to-text spellings)
    "I can't breathe", "i cant breath", "I cannot breathe", "I can not breathe", "I can’t breathe", "I'm choking",
    "I can't speak", "unable to talk", "help me", "I need help", "call an ambulance",
    # French
    "je ne peux pas respirer", "je n'arrive plus à respirer", "j'étouffe", "je suffoque", "aidez-moi",
    "au secours", "appelez le 15", "je ne peux pas parler",
    # Darija, Arabic script
    "ما قادرش نتنفس", "ما قادراش نتنفس", "ما كنقدرش نتنفس", "ما قادرش نهضر", "مخنوقة", "عتقوني", "عاونوني", "عيطو للإسعاف",
    # Darija, Arabizi
    "ma9adrach ntnfs", "ma qadrch ntnefs", "ma kan9derch ntnfs", "ma 9adrach nhder", "m5no9", "3t9ouni", "3awnouni",
    "jibo l is3af",
])
def test_emergency_phrases(text):
    assert is_emergency_answer(text)


@pytest.mark.parametrize("text", ["I can breathe fine", "je respire bien", "labas", "مزيان", "I feel fine", "no",
                                  "my chest feels tight", "ma 3ndi walo"])
def test_not_emergency(text):
    assert not is_emergency_answer(text)


@pytest.mark.parametrize("text,choices,expected", [
    ("yes", YES_NO, "yes"), ("Yeah I did", YES_NO, "yes"), ("oui", YES_NO, "yes"), ("إيه", YES_NO, "yes"), ("ih", YES_NO, "yes"),
    ("no", YES_NO, "no"), ("non", YES_NO, "no"), ("لا", YES_NO, "no"), ("lala", YES_NO, "no"), ("No I didn't", YES_NO, "no"),
    ("I don't know", YES_NO, "not_sure"), ("je sais pas", YES_NO, "not_sure"), ("ما عرفتش", YES_NO, "not_sure"),
    ("ma3reftch", YES_NO, "not_sure"), ("yes maybe", YES_NO, "not_sure"),  # any doubt wins
    ("I feel fine", HOW_FEEL, "fine"), ("ça va", HOW_FEEL, "fine"), ("مزيان", HOW_FEEL, "fine"), ("labas", HOW_FEEL, "fine"),
    ("my chest is tight", HOW_FEEL, "chest"), ("ألم فالصدر", HOW_FEEL, "chest"), ("j'ai des vertiges", HOW_FEEL, "dizzy"),
    ("dizzy", HOW_FEEL, "dizzy"), ("Chest discomfort", HOW_FEEL, "chest"),
])
def test_spoken_answer_maps_to_a_choice(text, choices, expected):
    assert match_choice(text, choices) == expected


@pytest.mark.parametrize("text", ["I'm not fine", "pas bien", "ماشي مزيان", "no chest pain", "dizzy and my chest hurts",
                                  "the weather is nice", ""])
def test_unclear_or_negated_speech_is_not_a_choice(text):
    assert match_choice(text, HOW_FEEL) is None


def test_resolve_answer_is_cautious():
    assert resolve_answer("I feel fine", "voice", 0.9, HOW_FEEL) == "fine"
    assert resolve_answer("I feel fine", "voice", 0.3, HOW_FEEL) == "not_sure"  # low confidence -> not sure
    assert resolve_answer("I'm not fine", "voice", 0.95, HOW_FEEL) == "not_sure"  # never reassurance
    assert resolve_answer("blah blah", "voice", 0.9, HOW_FEEL) == "not_sure"
    assert resolve_answer("I can't breathe", "voice", 0.2, HOW_FEEL) == "I can't breathe"  # emergency beats confidence
    assert resolve_answer("my chest hurts a bit", "text", None, YES_NO) == "my chest hurts a bit"  # typed: kept for the model
    assert resolve_answer("fine", "tap", None, HOW_FEEL) == "fine"


# ---------------------------------------------------------------------------- end to end
async def _answer(api, text, source="voice", confidence=0.9):
    st = await state(api)
    r = await api.http.post(f"/alerts/{st['alert']['alert_id']}/answer", headers=api.aalia, json={
        "qa_id": st["alert"]["question"]["qa_id"], "answer": text, "source": source, "confidence": confidence})
    assert r.status_code == 200, r.text
    return r.json()


async def test_voice_goes_through_the_same_answer_endpoint(api):
    await trigger(api)
    await _answer(api, "I'm fine thanks")
    st = await _answer(api, "yes I just climbed the stairs")
    assert st["alert"]["outcome"] == "false_alarm"
    aid = st["alert"]["alert_id"]
    from sqlalchemy import select
    from app.db import get_sessionmaker
    from app.models import QuestionAnswer
    async with get_sessionmaker()() as s:
        qs = (await s.execute(select(QuestionAnswer).where(QuestionAnswer.alert_id == aid).order_by(QuestionAnswer.qa_id))).scalars().all()
    assert [(q.answer, q.answer_source, q.transcript) for q in qs] == [
        ("fine", "voice", "I'm fine thanks"), ("yes", "voice", "yes I just climbed the stairs")]


async def test_spoken_emergency_and_unclear_speech(api):
    await trigger(api)
    assert (await _answer(api, "3awnouni", confidence=0.4))["alert"]["outcome"] == "emergency"
    await api.http.post("/simulator/reset", headers=api.aalia)
    await trigger(api)
    st = await _answer(api, "mmm the radio is loud")
    assert st["alert"]["outcome"] == "notify_caregiver" and st["alert"]["uncertain"]  # unclear -> not sure -> cautious


# ---------------------------------------------------------------------------- the capped speaking pause
async def _speak(api, active):
    st = await state(api)
    return await api.http.post(f"/alerts/{st['alert']['alert_id']}/speaking", json={"active": active}, headers=api.aalia)


async def test_countdown_pauses_only_while_speaking(api):
    await trigger(api)                 # question asked at t=0, 15 s to answer
    await api.tick(5)
    assert (await _speak(api, True)).json()["alert"]["speaking"] is True
    await api.tick(7)                  # t=12: spoke for 7 s
    await _speak(api, False)           # countdown resumes with 10 s left
    await api.tick(9)                  # t=21
    assert (await state(api))["alert"]["state"] == "asking"
    await api.tick(2)                  # t=23 > 22
    assert (await state(api))["alert"]["outcome"] == "emergency"


async def test_pause_is_capped_at_30_seconds_even_if_the_app_never_stops(api):
    cap = get_settings().speech_pause_max_seconds
    await trigger(api)
    await api.tick(5)
    await _speak(api, True)            # never stopped (app crashed, or still "listening")
    await api.tick(10 + cap - 1)       # t=44: 10 s left + 30 s budget - 1
    assert (await state(api))["alert"]["state"] == "asking"
    await api.tick(2)                  # t=46 > 45
    assert (await state(api))["alert"]["outcome"] == "emergency"


async def test_pause_budget_is_per_check_in(api):
    await trigger(api)
    await _speak(api, True)
    await api.tick(25)
    st = (await _speak(api, False)).json()
    assert st["alert"]["pause_left_seconds"] == 5
    await _speak(api, True)            # only 5 s of budget left
    await api.tick(14)                 # 15 + 5 = 20 s from the restart
    assert (await state(api))["alert"]["state"] == "asking"
    await api.tick(7)
    assert (await state(api))["alert"]["outcome"] == "emergency"


async def test_answering_ends_the_pause_and_speaking_needs_a_question(api):
    await trigger(api)
    await _speak(api, True)
    st = await _answer(api, "I don't know")
    assert st["alert"]["state"] != "asking"
    r = await _speak(api, True)
    assert r.status_code == 409
