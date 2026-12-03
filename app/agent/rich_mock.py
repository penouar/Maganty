"""Rich mock model (phase E): the default offline "AI". No network, no API key, no cost.

It behaves like a careful interviewer built from rules:
  1. always starts with a "how do you feel" question (wording depends on the trigger and the time of day);
  2. then asks the ONE red-flag question for the symptom given, then the most relevant follow-ups, chosen from the
     question bank by the patient's data: what triggered the check-in, the reading vs their personal baseline,
     medicines and restrictions in their plan, recent alerts and outcomes, medicine adherence, time of day, and the
     previous answers. Never the same question twice in a check-in;
  3. picks a paraphrase with a seeded random choice (patient + check-in), so wording differs between people and
     check-ins but every run is reproducible;
  4. decides with a concern score (answers + data) - not a fixed script - and gives a plain-language reason.

PENDING CLINICAL REVIEW: the scoring table below and every weight in question_bank.py are placeholders, not medical
rules. The model only PROPOSES; guardrails.enforce and the approval gate decide what happens."""
import hashlib
import re
import time

from ..config import get_settings
from ..models import Outcome
from . import question_bank as qb
from .guardrails import is_emergency_answer, is_unclear_answer
from .model_interface import Facts, ModelReply, model_payload

# PENDING CLINICAL REVIEW - concern score contributions from the patient's data, and the outcome thresholds
SCORING = {
    "spo2_low": 3,            # oxygen under the SRD threshold (the guardrail also forbids dismissing it)
    "hr_extreme": 2,          # heart rate > 150 or < 35
    "far_from_baseline": 1,   # more than 40 bpm above the personal baseline
    "recent_emergency": 1,    # an emergency in the last 7 days
    "recent_concern_24h": 2,  # caregivers alerted / emergency in the last 24 hours
    "missed_med": 1,          # the medicine log says today's dose was not taken
    "max_explained": -3,      # everyday causes can lower the score by at most this much
    "notify_at": 3,           # score >= 3 -> tell the caregivers
    "doctor_at": 1,           # score >= 1 -> see a doctor
}
RISK_FLAGS = {"spo2_low", "recent_emergency", "recent_concern_24h", "missed_med"}


def stable(*parts) -> int:
    """Seeded randomness that is the same in every process (Python's hash() is salted per run)."""
    return int(hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()[:12], 16)


# ------------------------------------------------------------------ reading free-text / spoken answers
_NEG = r"(?:\bno\b|\bnot\b|\bwithout\b|\bnever\b|\bpas\b|\bsans\b|\bni\b|\bما\b|\bبلا\b|\bماشي\b|\bلا\b)"
_FEEL_WORDS = [  # order = priority: a symptom always beats "fine"
    ("chest", r"chest|pain|tight|pressure|hurt|ache|poitrine|douleur|serr|صدر|ألم|الم|وجع|كيوجع"),
    ("breathless", r"breath|souffle|essouffl|respir|تنفس|نفس|ضيق"),
    ("dizzy", r"dizz|faint|light-?headed|vertig|étourd|tourne|دوخ|دايخ|كيدور"),
    ("palpitations", r"racing|pound|palpit|flutter|emball|خفقان|كيضرب|يخفق"),
    ("tired", r"tired|weak|exhaust|fatigu|épuis|عيان|تعبان|متعب|ضعيف"),
    ("fine", r"\bfine\b|\bgood\b|\bok\b|okay|\bwell\b|great|alright|bien|ça va|مزيان|بخير|لاباس|هاني|labas|mzyan"),
]
_YES = r"\byes\b|\byeah\b|\byep\b|\byup\b|\bcorrect\b|\boui\b|\bouais\b|\bsi\b|ايه|إيه|واه|نعم|\bah\b|\beyh\b|\biyeh\b"
_NO = r"\bno\b|\bnope\b|\bnot\b|\bnever\b|n'?t\b|\bnon\b|\bpas\b|\bjamais\b|^\s*لا|\bلا\b|\bما\b|ماشي|\blla\b"


def _negated(text: str, start: int) -> bool:
    return bool(re.search(_NEG + r"[^.,;!?]{0,14}$", text[max(0, start - 18):start], re.IGNORECASE))


def interpret(answer: str | None, choice_set: str, key: str | None = None) -> str:
    """Map a tap value, a label, or spoken / typed free text to one of the choice values.
    Anything unclear becomes "not_sure" (cautious: it can never end in reassurance)."""
    a = (answer or "").strip()
    values = [v for v, _ in qb.CHOICE_SETS[choice_set]]
    if a in values:
        return a
    if is_emergency_answer(a):
        return "need_help"
    if is_unclear_answer(a):
        return "not_sure"
    low = a.lower()
    for v, labels in qb.CHOICE_SETS[choice_set]:  # a spoken answer that is exactly a label
        if any(low == lab.lower() for lab in labels.values()):
            return v
    if choice_set == "feel":
        for value, rx in _FEEL_WORDS:
            for m in re.finditer(rx, low, re.IGNORECASE):
                if not _negated(low, m.start()):
                    return value
        return "not_sure"
    if choice_set == "yn":
        y, n = re.search(_YES, low, re.IGNORECASE), re.search(_NO, low, re.IGNORECASE)
        if y and (not n or y.start() < n.start()):
            return "yes"
        if n:
            return "no"
        return "not_sure"
    keywords = {
        "stand": [("cant_stand", r"can'?t|cannot|unable|pas|ما"), ("can_stand", r"\bcan\b|yes|oui|نقدر|أستطيع")],
        "fall_kind": [("no_warning", r"warning|collapse|sudden|prévenir|فجأة|بلا ما"), ("tripped", r"trip|slip|trébuch|تعثر|زلق")],
        "stress": [("very_stressed", r"very|really|très|بزاف|جدا"), ("stressed", r"stress|upset|worr|nerv|انزعج|متقلق|متوتر"),
                   ("calm", r"calm|fine|relax|calme|هاني|هادئ")],
        "food": [("coffee_tea", r"coffee|tea|café|thé|قهوة|أتاي|شاي"), ("big_meal", r"meal|ate|eat|repas|mang|ماكلة|كليت|وجبة"),
                 ("alcohol", r"alcohol|beer|wine|alcool|بيرة|شراب|كحول"), ("nothing", r"nothing|rien|والو|لا شيء")],
        "where": [("arm_jaw_back", r"arm|jaw|back|bras|mâchoire|dos|دراع|ذراع|حنك|فك|ظهر"),
                  ("chest_center", r"middle|center|centre|chest|milieu|poitrine|وسط|صدر"), ("elsewhere", r"else|ailleurs|أخرى|آخر")],
    }[choice_set]
    for value, rx in keywords:
        if re.search(rx, low, re.IGNORECASE):
            return value
    return "not_sure"


# ------------------------------------------------------------------ the model
_MORNING = re.compile(r"morning|matin|صباح|الصباح|breakfast", re.I)
_EVENING = re.compile(r"evening|night|soir|nuit|عشية|الليل|مساء|bedtime", re.I)
_EXERCISE = re.compile(r"exercis|effort|sport|exert|stairs|مجهود|رياضة|escalier", re.I)
_COFFEE = re.compile(r"coffee|caf[eé]|قهوة|caffeine|energy drink", re.I)
_SLEEP = re.compile(r"sleep|insomn|sommeil|نعاس|نوم", re.I)
_PALP = re.compile(r"palpit|racing heart|خفقان|arrhythm", re.I)


class RichMockModel:
    name = "rich-mock"

    async def next(self, facts: Facts) -> ModelReply:
        t0 = time.perf_counter()
        reply = self.decide(facts)
        reply.calls = [{"provider": "mock", "model": self.name, "attempt": 1, "valid": True, "error": None,
                        "latency_ms": int((time.perf_counter() - t0) * 1000), "request": model_payload(facts),
                        "response": {"kind": reply.kind, "key": reply.key, "outcome": reply.outcome.value if reply.outcome else None,
                                     "reason": reply.reason or None, "uncertain": reply.uncertain},
                        "input_tokens": None, "output_tokens": None, "stop_reason": None}]
        return reply

    # ---------------------------------------------------------------- data flags
    def data_flags(self, facts: Facts) -> set[str]:
        s = get_settings()
        hr, o2 = facts.trigger["heart_rate"], facts.trigger["oxygen"]
        f: set[str] = {facts.trigger.get("source") or "watch"}
        if hr > s.hr_high:
            f.add("hr_high")
        if hr < s.hr_low or (facts.baseline and hr < facts.baseline["heart_rate"] - 15 and hr < 55):
            f.add("hr_low")
        if o2 < s.spo2_low:
            f.add("spo2_low")
        if facts.time_of_day:
            f.add(facts.time_of_day)
        meds = [p for p in facts.medical_plan if p["type"] == "medicine"]
        rules = " ".join(p["item"] for p in facts.medical_plan if p["type"] in ("restriction", "activity_avoid", "food_avoid"))
        if meds:
            f.add("has_med")
            hours = [int(t[:2]) for p in meds for t in p.get("times", [])]
            if any(_MORNING.search(p["item"]) for p in meds) or any(h < 12 for h in hours):
                f.add("morning_med")
            if any(_EVENING.search(p["item"]) for p in meds) or any(h >= 17 for h in hours):
                f.add("evening_med")
        if _EXERCISE.search(rules):
            f.add("restrict_exercise")
        if _COFFEE.search(rules):
            f.add("restrict_coffee")
        if _SLEEP.search(rules):
            f.add("insomnia")
        if _PALP.search(rules):
            f.add("palp_history")
        week = [a for a in facts.recent_alerts if a["hours_ago"] <= 168]
        if week:
            f.add("recent_alert")
        if any(a["outcome"] == "emergency" for a in week):
            f.add("recent_emergency")
        if any(a["outcome"] in ("notify_caregiver", "emergency") and a["hours_ago"] <= 24 for a in facts.recent_alerts):
            f.add("recent_concern_24h")
        if sum(a["outcome"] == "false_alarm" for a in week) >= 2:
            f.add("anxious")
        if facts.baseline and facts.baseline["heart_rate"] < 58:
            f.update({"low_baseline", "athlete"})
        if facts.medicine_taken_today is False:
            f.add("missed_med")
        return f

    # ---------------------------------------------------------------- answers
    def answers(self, facts: Facts) -> list[tuple[qb.BankQuestion | None, str, str]]:
        """(question, interpreted value, raw answer) for every answered question."""
        out = []
        for qa in facts.qa:
            if qa.answer is None:
                continue
            parsed = qb.parse_key(qa.key)
            q = parsed[0] if parsed else None
            out.append((q, interpret(qa.answer, q.choices if q else "yn", qa.key), qa.answer))
        return out

    def next_question(self, facts: Facts, flags: set[str], asked: set[str]) -> qb.BankQuestion | None:
        best, best_score = None, -1e9
        asked_topics = {qb.BY_ID[a].topic for a in asked if a in qb.BY_ID}
        for q in qb.BANK:
            if q.qid in asked or not q.needs <= flags:
                continue
            if "first" not in flags and "first" in q.needs:
                continue
            score = q.prio + sum(v for k, v in q.boost.items() if k in flags)
            if q.safety == "context" and q.topic in asked_topics:
                score -= 8  # one cause question per topic: the next question should learn something new
            score += (stable(facts.patient_seed, facts.seed, q.qid) % 1000) / 1000  # seeded tie-break among equals
            if score > best_score:
                best, best_score = q, score
        return best

    def decide(self, facts: Facts) -> ModelReply:
        flags = self.data_flags(facts)
        given = self.answers(facts)
        asked = {qb.parse_key(q.key)[0].qid for q in facts.qa if qb.parse_key(q.key)}
        if not given:
            flags.add("first")
            return self._ask(facts, self.next_question(facts, flags, asked))

        values = [v for _, v, _ in given]
        if any(v == "need_help" for v in values) or any(is_emergency_answer(raw) for _, _, raw in given):
            return ModelReply("decision", outcome=Outcome.emergency, reason="The patient asked for help or cannot breathe.")
        for q, v, _ in given:
            if q is not None and q.weights.get(v) == qb.EMERGENCY:
                return ModelReply("decision", outcome=Outcome.emergency,
                                  reason=f"Red-flag answer ({q.topic.replace('_', ' ')}: {q.qid.replace('_', ' ')} = {v}).")
        if any(v == "not_sure" for v in values) or any(is_unclear_answer(raw) for _, _, raw in given):
            return ModelReply("decision", outcome=Outcome.notify_caregiver, uncertain=True,
                              reason="The patient was not sure about their symptoms.")
        for q, v, _ in given:
            if q is not None and q.weights.get(v) == qb.CONTRADICTION:
                return ModelReply("decision", outcome=Outcome.notify_caregiver, uncertain=True,
                                  reason="The patient first said they felt fine, then reported chest discomfort.")

        feel = next((v for q, v, _ in given if q is not None and q.topic == "feel"), "fine")
        explained = any(q is not None and q.weights.get(v) == qb.EXPLAINS for q, v, _ in given)
        flags.add(feel)
        if feel in qb.FEEL_SYMPTOMS:
            flags.add("symptomatic")
        flags.add("explained" if explained else "unexplained")

        risky = bool(flags & RISK_FLAGS)
        budget = 4 if (feel in qb.FEEL_SYMPTOMS or "fall" in flags or "spo2_low" in flags) else (3 if risky or not explained else 2)
        if feel == "fine" and not explained and len(given) >= 2:
            flags.add("decide_doctor")  # an appointment question can help the doctor decision
        if len(given) < budget and facts.questions_left > 0 and not (feel == "fine" and explained and not risky):
            nq = self.next_question(facts, flags, asked)
            if nq is not None:
                return self._ask(facts, nq)
        return self._score(facts, flags, given, feel, explained)

    def _ask(self, facts: Facts, q: qb.BankQuestion | None) -> ModelReply:
        if q is None:  # cannot happen with the bank's "feel" questions; be cautious anyway
            return ModelReply("decision", outcome=Outcome.notify_caregiver, uncertain=True, reason="No question available.")
        p = stable(facts.patient_seed, facts.seed, q.qid, "p") % len(q.text["en"])
        return ModelReply("question", key=qb.make_key(q.qid, p))

    def _score(self, facts: Facts, flags: set[str], given, feel: str, explained: bool) -> ModelReply:
        score, explain, parts = 0, 0, []
        for q, v, _ in given:
            if q is None:
                continue
            w = q.weights.get(v, 0)
            if w == qb.EXPLAINS:
                explain += qb.EXPLAIN_WEIGHT
                parts.append(f"everyday cause: {q.qid.replace('_', ' ')}")
            elif isinstance(w, int) and w:
                score += w
                if w > 0:
                    parts.append(f"{q.qid.replace('_', ' ')} = {v}")
        score += max(SCORING["max_explained"], explain)
        hr, o2 = facts.trigger["heart_rate"], facts.trigger["oxygen"]
        data = []
        if "spo2_low" in flags:
            score += SCORING["spo2_low"]; data.append(f"oxygen {o2}%")
        if hr > 150 or hr < 35:
            score += SCORING["hr_extreme"]; data.append(f"heart rate {hr}")
        if facts.trend and facts.trend.get("heart_rate_vs_baseline", 0) > 40:
            score += SCORING["far_from_baseline"]; data.append("far above the usual heart rate")
        for k in ("recent_emergency", "recent_concern_24h", "missed_med"):
            if k in flags:
                score += SCORING[k]; data.append(k.replace("_", " "))
        why = "; ".join(parts + data) or "no concerning answer"
        reason = f"Concern score {score} (pending clinical review): {why}."
        if score >= SCORING["notify_at"]:
            return ModelReply("decision", outcome=Outcome.notify_caregiver, reason=reason)
        if score >= SCORING["doctor_at"] or feel in qb.FEEL_SYMPTOMS or "fall" in flags:
            return ModelReply("decision", outcome=Outcome.need_doctor, reason=reason)
        if explained:
            return ModelReply("decision", outcome=Outcome.false_alarm, reason=reason)
        return ModelReply("decision", outcome=Outcome.need_doctor, reason=reason + " No clear cause found.")
