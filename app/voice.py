"""Voice answers (phase 2): map a spoken transcript to one of the question's choices.

Cautious by design: a transcript that matches no choice, matches several, or negates a reassuring answer
("I'm not fine") returns None, and the caller turns a None *spoken* answer into "not_sure".
The emergency check (guardrails.is_emergency_answer) always runs on the raw transcript BEFORE this."""
import re
import unicodedata

# canonical value -> phrases (Darija in Arabic script + Arabizi, French, English)
LEXICON: dict[str, list[str]] = {
    "yes": ["yes", "yeah", "yep", "yup", "sure", "i did", "i have", "correct", "right",
            "oui", "ouais", "si", "exact", "exactement", "bien sûr",
            "إيه", "اه", "آه", "واه", "نعم", "ايه", "إييه",
            "ih", "iyeh", "iyah", "wah", "ah", "naam", "na3am"],
    "no": ["no", "nope", "not really", "i didn't", "i did not", "i haven't", "i have not", "never",
           "non", "pas du tout", "jamais",
           "لا", "لالا", "لا لا", "عمري",
           "la", "lala", "la la"],
    "not_sure": ["not sure", "unsure", "don't know", "dont know", "do not know", "dunno", "maybe", "no idea",
                 "je sais pas", "je ne sais pas", "sais pas", "peut-être", "peut etre", "pas sûr", "pas sur",
                 "ما عرفتش", "ما عارفش", "ما عارفاش", "معرفتش", "يمكن", "ماشي متأكد", "ماشي متأكدة",
                 "ma3reftch", "ma3rftch", "ma3arfch", "ma3arfach", "ymkn", "imken"],
    "fine": ["fine", "good", "okay", "ok", "all right", "alright", "well", "great",
             "bien", "ça va", "ca va", "très bien", "tres bien",
             "مزيان", "مزيانة", "لاباس", "بخير", "الحمد لله",
             "mzyan", "mezyan", "mzyana", "labas", "bikhir", "hamdullah", "lhamdullah"],
    "chest": ["chest", "tight", "tightness", "pressure", "chest pain",
              "poitrine", "oppression", "serré", "serre",
              "صدر", "الصدر", "فالصدر", "ألم فالصدر", "كيضرني صدري",
              "sder", "sdri", "f sder"],
    "dizzy": ["dizzy", "dizziness", "faint", "light headed", "lightheaded", "spinning",
              "vertige", "vertiges", "étourdi", "etourdi", "étourdie", "tête qui tourne", "tete qui tourne",
              "دوخة", "دايخ", "دايخة", "كندوخ",
              "dokha", "dayekh", "daykha", "kandokh"],
    "cant_breathe": ["can't breathe", "cannot breathe", "can not breathe", "je ne peux pas respirer",
                     "ما قادرش نتنفس", "ما قادراش نتنفس"],
    "need_help": ["help", "need help", "aide", "au secours", "المساعدة", "عاوني"],
}
ALIASES = {"chest_pain": "chest", "dizziness": "dizzy", "unsure": "not_sure", "dont_know": "not_sure",
           "help": "need_help", "ok": "fine", "good": "fine"}
_NEGATION = re.compile(r"\b(not|no|n't|never|pas|ne|jamais|ماشي|مشي|ما)\b|n't|\bما\s?\S+ش\b|ماشي", re.IGNORECASE)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").lower().replace("’", "'").replace("`", "'")
    t = re.sub(r"[ً-ْـ]", "", t)  # Arabic diacritics + tatweel
    t = re.sub(r"[^\w\s'\-]", " ", t)
    return " ".join(t.split())


def _has(phrase: str, text: str) -> bool:
    p = normalize(phrase)
    return bool(p) and re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", text) is not None


def match_choice(transcript: str, choices: list[dict]) -> str | None:
    """Return the value of the single choice the transcript clearly means, else None."""
    text = normalize(transcript)
    if not text or not choices:
        return None
    for c in choices:  # exact label or value said out loud
        if text in (normalize(c.get("label", "")), normalize(c.get("value", "").replace("_", " "))):
            return c["value"]
    hits = []
    for c in choices:
        v = c.get("value", "")
        canon = ALIASES.get(v, v)
        phrases = LEXICON.get(canon, []) + [c.get("label", ""), v.replace("_", " ")]
        if any(_has(p, text) for p in phrases if p):
            hits.append((v, canon))
    if not hits:
        return None
    canons = {canon for _, canon in hits}
    if "not_sure" in canons:  # any doubt wins
        return next(v for v, canon in hits if canon == "not_sure")
    if len(hits) != 1:
        # "no" + a symptom ("no chest pain") or two symptoms: ambiguous
        return None
    v, canon = hits[0]
    if canon not in ("no", "not_sure") and _NEGATION.search(text):
        return None  # "I'm not fine", "pas bien", "ماشي مزيان", "no chest pain": negated -> not a clear choice
    return v
