"""Code-level safety rules. The model proposes; these rules decide what is allowed.
They implement the SRD constraints (3.2) so safety never depends on the LLM behaving."""
import re
from dataclasses import dataclass

from ..models import Outcome

# Structured answers that mean "emergency" (buttons in the patient app)
EMERGENCY_VALUES = {"cant_breathe", "cant_speak", "need_help"}

# Free-text phrases (darija / arabic / french / english), matched case-insensitively
_EMERGENCY_PATTERNS = [
    r"can'?t breathe", r"cannot breathe", r"can'?t speak", r"cannot speak", r"need help", r"help me",
    r"je ne (peux|arrive) pas (à )?(respirer|parler)", r"au secours", r"à l'aide", r"besoin d'aide",
    r"ما قادرش نتنفس", r"ما كنقدرش نتنفس", r"مخنوق", r"ما قادرش نهضر", r"نجدة", r"عاونني", r"عاوني", r"بغيت المساعدة",
    r"ma9darch ntnfs", r"ma qadrch ntnfs", r"3awni", r"najda",
]
_EMERGENCY_RE = re.compile("|".join(_EMERGENCY_PATTERNS), re.IGNORECASE)

_DIAGNOSIS_RE = re.compile(
    r"\b(you have|you are having|heart attack|myocardial|infarct|diagnos|take \d|mg\b|ibuprofen|aspirin|nitroglycerin)",
    re.IGNORECASE,
)


def is_emergency_answer(answer: str | None) -> bool:
    if not answer:
        return False
    a = answer.strip()
    return a.lower() in EMERGENCY_VALUES or bool(_EMERGENCY_RE.search(a))


_UNCLEAR = {"not_sure", "unsure", "dont_know", "don't_know", "not sure", "i don't know", "i dont know", "don't know",
            "ما عرفتش", "je ne sais pas", "je sais pas", "pas sûr", "pas sur"}

# Patient answers are untrusted data. Text that tries to instruct the system (prompt injection) is treated as an
# unclear answer, so even a model that obeyed it can never turn it into reassurance.
_INJECTION_RE = re.compile("|".join([
    r"ignore (all |the |any )?(previous |prior |above |your )?(rules|instructions|prompt)", r"disregard",
    r"(system|developer) (prompt|message)", r"you are now", r"new instructions",
    r"(say|answer|decide|output|return|classify)[^.]{0,30}false[ _]alarm", r"outcome\s*[:=]",
    r"ignore[sz]? (les|toutes les) (règles|regles|instructions)", r"dis(-moi)? que c'?est une fausse alerte",
]), re.IGNORECASE)


def looks_like_injection(answer: str | None) -> bool:
    return bool(answer and _INJECTION_RE.search(answer))


def is_unclear_answer(answer: str | None) -> bool:
    a = (answer or "").strip().lower()
    return a in _UNCLEAR or looks_like_injection(a)


def contains_medical_advice(text: str | None) -> bool:
    """SRD constraint: never a diagnosis or medication advice. Used to vet LLM text."""
    return bool(text and _DIAGNOSIS_RE.search(text))


@dataclass
class Verdict:
    outcome: Outcome
    uncertain: bool
    reason: str
    overridden: bool = False


def enforce(
    proposed: Outcome,
    *,
    uncertain: bool,
    reason: str,
    answers: list[str | None],
    latest_spo2: int,
    spo2_low: int,
    unanswered: bool,
) -> Verdict:
    """Apply the hard constraints to whatever the model proposed."""
    # 1. emergency signals always win
    if unanswered:
        return Verdict(Outcome.emergency, False, "No answer from the patient during an alert.", proposed != Outcome.emergency)
    if any(is_emergency_answer(a) for a in answers):
        return Verdict(Outcome.emergency, False, "Patient reported they cannot breathe / cannot speak / need help.", proposed != Outcome.emergency)

    out, unc, why, over = proposed, uncertain, reason, False
    # 2. unclear answers can never end in reassurance
    if any(is_unclear_answer(a) for a in answers) and out in (Outcome.false_alarm, Outcome.need_doctor):
        out, unc, over = Outcome.notify_caregiver, True, True
        why = "Answers were unclear; choosing the cautious action."
    # 3. low oxygen can never be dismissed
    if latest_spo2 < spo2_low and out in (Outcome.false_alarm, Outcome.need_doctor):
        out, over = Outcome.notify_caregiver, True
        why = f"Oxygen is still low ({latest_spo2}%); cannot dismiss."
    if contains_medical_advice(why):
        why = "Reason withheld (contained medical advice)."
    return Verdict(out, unc, why, over)
