"""Developer tools (DEV_TOOLS=true, never in production): watch simulator, skip waiting, reset, and the log of
what the system sent. Every endpoint answers 404 when the tools are off."""
import asyncio
import json
import os
from typing import Literal

from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import clock, notify
from ..config import get_settings
from ..db import get_session
from ..agent import orchestrator as orch, question_bank, rich_mock
from ..models import ModelCall, Notification, User
from ..providers import SimulatedProvider
from ..schemas import AnswerIn, SimReadingIn
from ..security import current_patient, current_user
from .patient import ingest_reading
from ..seed import reset_demo




def dev_tools_on():
    if not get_settings().dev_tools_enabled:
        raise HTTPException(404, "Not found")


router = APIRouter(prefix="/dev", tags=["developer tools"], dependencies=[Depends(dev_tools_on)])


@router.post("/reading", status_code=201)
async def sim_reading(body: SimReadingIn, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Watch simulator. fast_forward=true pretends the abnormal heart rate already lasted 30+ s."""
    bf = get_settings().hr_sustain_seconds + 5 if body.fast_forward else 0
    return await ingest_reading(session, user, body, backfill_seconds=bf)


@router.post("/skip")
async def sim_skip(seconds: int = 15, user: User = Depends(current_patient)):
    """Demo helper: skip waiting (15 s no-answer, 10 s cancel window, 2 min caregiver confirmation)."""
    clock.advance(min(seconds, 600))
    return {"advanced": seconds}


@router.get("/outbox")
async def outbox(user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Demo log: simulated emergency calls + in-app notifications with their confirmed status."""
    rows = (await session.execute(select(Notification, User.name).join(User, User.user_id == Notification.user_id)
                                  .order_by(Notification.notification_id.desc()).limit(30))).all()
    notes = [{"type": "in_app", "to": name, "title": n.title, "body": n.body, "priority": n.priority,
              "status": notify.recipient_status(n), "at": clock.aware(n.created_at).isoformat()} for n, name in reversed(rows)]
    return notes + SimulatedProvider.outbox[-30:]


_reset_lock = asyncio.Lock()


@router.post("/reset")
async def sim_reset(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Demo helper: start a fresh demo. Deletes all alerts, readings and messages; keeps the accounts
    and restores the demo patient's caregivers, medical plan and settings."""
    async with _reset_lock:  # two resets at once would both re-insert the caregiver links
        await reset_demo(session)
    return {"reset": True}


# ------------------------------------------------------------------ phase E: "answer for me" + AI status
_CLASSIC = {  # the scripted mock's questions (reassuring, concerning)
    "how_feel": ("fine", "chest"), "exertion": ("yes", "no"), "persists_at_rest": ("no", "yes"), "medicine": ("yes", "no"),
}


class AutoAnswerIn(BaseModel):
    intent: Literal["reassuring", "concerning", "unsure", "emergency"]


@router.post("/autoanswer")
async def autoanswer(body: AutoAnswerIn, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Demo / test helper: answer the pending question with a reassuring, concerning, unsure or emergency answer,
    whatever the question is (the rich mock's questions vary per patient)."""
    alert = await orch.active_alert_for(session, user.user_id)
    q = orch._pending(alert) if alert else None
    if q is None:
        raise HTTPException(409, "No question is waiting for an answer")
    if body.intent == "unsure":
        value = "not_sure"
    elif body.intent == "emergency":
        value = "need_help"
    else:
        parsed = question_bank.parse_key(q.key)
        pair = (parsed[0].reassuring, parsed[0].concerning) if parsed else _CLASSIC.get(q.key, ("no", "yes"))
        value = pair[0] if body.intent == "reassuring" else pair[1]
    from .patient import answer
    return await answer(alert.alert_id, AnswerIn(qa_id=q.qa_id, answer=value), user, session)


@router.get("/ai-status")
async def ai_status(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """AI status (developer / admin page): which model runs, the question bank, and the latest model calls with the
    exact inputs they received (minimum data: no name, phone or exact location)."""
    s = get_settings()
    model = orch.get_model()
    rows = (await session.execute(select(ModelCall).order_by(ModelCall.model_call_id.desc()).limit(30))).scalars().all()

    def js(x):
        try:
            return json.loads(x) if x else None
        except ValueError:
            return x
    topics: dict[str, int] = {}
    for bq in question_bank.BANK:
        topics[bq.topic] = topics.get(bq.topic, 0) + 1
    return {
        "provider": s.model_provider, "active_model": getattr(model, "name", type(model).__name__),
        "model_name": s.model_name, "api_key_present": bool(s.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")),
        "real_model_enabled": s.model_provider == "anthropic",
        "bank": {"questions": len(question_bank.BANK), "topics": topics, "languages": list(question_bank.LANGS),
                 "paraphrases_per_question": 2},
        "scoring": rich_mock.SCORING, "scoring_status": "pending clinical review",
        "how_to_switch": [
            "The default is MODEL_PROVIDER=mock: the rule-based mock above, offline and free.",
            "MODEL_PROVIDER=scripted: the fixed 4-question script (used by the state-machine tests).",
            "MODEL_PROVIDER=anthropic + ANTHROPIC_API_KEY (environment variable only, never in the repo): the real model, "
            f"{s.model_name}. Every reply is still validated, logged in model_calls and checked by the guardrails.",
            "Run scripts/eval_srd.py first (it asks before spending anything) and review scripts/sample_questions.py output.",
        ],
        "recent_calls": [{"model_call_id": c.model_call_id, "alert_id": c.alert_id, "step": c.step, "provider": c.provider,
                          "model": c.model, "valid": c.valid, "error": c.error, "latency_ms": c.latency_ms,
                          "request": js(c.request), "response": js(c.response),
                          "at": clock.aware(c.created_at).isoformat() if c.created_at else None} for c in rows],
    }
