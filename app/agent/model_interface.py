"""Model interface (System Design: "sends minimum data, checks the reply").
The orchestrator only ever talks to `AgentModel`. Swap MockModel for a real LLM via
MODEL_PROVIDER without touching anything else."""
import json
from dataclasses import dataclass, field
from typing import Protocol

from ..config import Settings
from ..models import Outcome
from .guardrails import contains_medical_advice, is_unclear_answer


@dataclass
class QA:
    key: str
    question: str
    answer: str | None


@dataclass
class Facts:
    """Minimum data sent to the model (no name, phone or exact location)."""
    trigger: dict  # {heart_rate, oxygen, source}
    recent_readings: list[dict]
    recent_alerts: list[dict]  # {outcome, hours_ago}
    medical_plan: list[dict]  # {type, item}
    qa: list[QA]
    language: str
    questions_left: int


@dataclass
class ModelReply:
    kind: str  # "question" | "decision"
    # question
    key: str | None = None  # catalog key (mock) - or None for free text
    text: str | None = None  # free-text question (LLM)
    choices: list[dict] | None = None
    # decision
    outcome: Outcome | None = None
    reason: str = ""
    uncertain: bool = False


class AgentModel(Protocol):
    async def next(self, facts: Facts) -> ModelReply: ...


def _ans(facts: Facts, key: str) -> str | None:
    for q in facts.qa:
        if q.key == key:
            return q.answer
    return None


class MockModel:
    """Deterministic, offline stand-in for the LLM. Covers the three SRD test cases."""

    async def next(self, facts: Facts) -> ModelReply:
        feel = _ans(facts, "how_feel")
        if feel is None:
            return ModelReply("question", key="how_feel")
        # unclear answers: stop asking and take the cautious action (never reassure)
        if any(is_unclear_answer(q.answer) for q in facts.qa):
            return ModelReply("decision", outcome=Outcome.notify_caregiver, uncertain=True,
                              reason="Patient was not sure about their symptoms.")

        exertion = _ans(facts, "exertion")
        if exertion is None:
            return ModelReply("question", key="exertion")

        symptomatic = feel != "fine"
        rest = _ans(facts, "persists_at_rest")
        if symptomatic and rest is None and facts.questions_left > 0:
            return ModelReply("question", key="persists_at_rest")

        if symptomatic and facts.medical_plan and any(p["type"] == "medicine" for p in facts.medical_plan):
            if _ans(facts, "medicine") is None and facts.questions_left > 0:
                return ModelReply("question", key="medicine")

        answers = [feel, exertion, rest, _ans(facts, "medicine")]
        if any(is_unclear_answer(a) for a in answers if a):
            return ModelReply("decision", outcome=Outcome.notify_caregiver, uncertain=True,
                              reason="Patient was not sure about their symptoms.")

        recent_bad = any(a["outcome"] in ("notify_caregiver", "emergency") and a["hours_ago"] < 24
                         for a in facts.recent_alerts)

        if not symptomatic and exertion == "yes":
            return ModelReply("decision", outcome=Outcome.false_alarm,
                              reason="Patient feels fine and just exerted themselves.")
        if not symptomatic and exertion == "no":
            if recent_bad:
                return ModelReply("decision", outcome=Outcome.notify_caregiver,
                                  reason="Feels fine now, but an alert was raised in the last 24 hours.")
            return ModelReply("decision", outcome=Outcome.need_doctor,
                              reason="Reading was abnormal without a clear cause; history shows nothing urgent.")
        # symptomatic (chest / dizzy)
        if exertion == "yes" and rest == "no" and not recent_bad:
            return ModelReply("decision", outcome=Outcome.need_doctor,
                              reason="Symptoms settled with rest after exertion; history shows nothing urgent.")
        return ModelReply("decision", outcome=Outcome.notify_caregiver,
                          reason="Patient has symptoms that persist or have no clear cause.")


SYSTEM_PROMPT = """You are the decision component of Maganty, a heart-alert system for adults at cardiac risk.
You receive a minimal set of facts and must either ask ONE short question or give ONE decision.
Rules (never break them):
- Never diagnose and never give medication or treatment advice. You only choose an action.
- Outcomes: false_alarm | need_doctor | notify_caregiver | emergency.
- If the patient cannot breathe, cannot speak, or needs help -> emergency.
- If answers are missing, unclear or conflicting -> notify_caregiver with uncertain=true. Never reassure.
- Ask at most the number of questions left. Questions: one sentence, 15 words or fewer, simple everyday words,
  in the patient's language (darija in Arabic script, fr, or en), answerable by yes/no or short choice.
Always respond by calling exactly one tool."""

_TOOLS = [
    {
        "name": "ask_question",
        "description": "Ask the patient one short question.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The question, <= 15 words, in the patient's language."},
                "choices": {
                    "type": "array",
                    "description": "Optional answer buttons.",
                    "items": {"type": "object", "properties": {"value": {"type": "string"}, "label": {"type": "string"}},
                              "required": ["value", "label"]},
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "decide",
        "description": "Give the final decision.",
        "input_schema": {
            "type": "object",
            "properties": {
                "outcome": {"type": "string", "enum": [o.value for o in Outcome]},
                "reason": {"type": "string", "description": "One factual sentence. No diagnosis, no medication advice."},
                "uncertain": {"type": "boolean"},
            },
            "required": ["outcome", "reason", "uncertain"],
        },
    },
]


class AnthropicModel:
    """Real LLM adapter (tool calling). Not exercised by the offline test-suite."""

    def __init__(self, settings: Settings):
        import anthropic

        self.client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model = settings.model_name

    async def next(self, facts: Facts) -> ModelReply:
        payload = {
            "trigger": facts.trigger,
            "recent_readings": facts.recent_readings,
            "recent_alerts": facts.recent_alerts,
            "medical_plan": facts.medical_plan,
            "conversation": [{"question": q.question, "answer": q.answer} for q in facts.qa],
            "language": facts.language,
            "questions_left": facts.questions_left,
        }
        resp = await self.client.messages.create(
            model=self.model,
            max_tokens=400,
            system=SYSTEM_PROMPT,
            tools=_TOOLS,
            tool_choice={"type": "any"},
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        for block in resp.content:
            if block.type != "tool_use":
                continue
            args = block.input
            if block.name == "ask_question" and facts.questions_left > 0:
                text = str(args.get("text", "")).strip()
                if text and not contains_medical_advice(text):
                    return ModelReply("question", text=text, choices=args.get("choices"))
            if block.name == "decide":
                try:
                    return ModelReply("decision", outcome=Outcome(args["outcome"]),
                                      reason=str(args.get("reason", "")), uncertain=bool(args.get("uncertain")))
                except (KeyError, ValueError):
                    pass
        # invalid / empty reply -> cautious default (the guardrails also run on top of this)
        return ModelReply("decision", outcome=Outcome.notify_caregiver, uncertain=True,
                          reason="The model reply was invalid; choosing the cautious action.")


def build_model(settings: Settings) -> AgentModel:
    if settings.model_provider == "anthropic" and settings.anthropic_api_key:
        return AnthropicModel(settings)
    return MockModel()
