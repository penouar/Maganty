"""Export AI-generated questions for review by native speakers (before the full 100-run evaluation).

For each language (darija, fr, en) it builds N varied, reproducible check-in contexts (reading, personal baseline,
earlier questions and answers in that language, medical plan, time of day) and asks the real model for its next
question - through the same adapter, validation and retry the app uses. Output: a CSV (opens in Excel) and a
Markdown file with the context, the question, its choices, and empty reviewer columns.

  python scripts/sample_questions.py --provider mock            # free: 30 per language from the mock's question bank
  python scripts/sample_questions.py                            # 30 per language with claude-sonnet-5-5
  python scripts/sample_questions.py --per-language 10 --model claude-haiku-5-5

The API key comes from ANTHROPIC_API_KEY (or `ant auth login`) - never from the repo.
"""
import argparse
import asyncio
import csv
import json
import random
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EARLIER = {  # (question, answer) pairs a patient might already have answered, per language
    "en": [("How do you feel right now?", "My chest feels tight"), ("How do you feel right now?", "A bit dizzy"),
           ("Did you just exert yourself?", "No, I was sitting"), ("Did you just exert yourself?", "Yes, I climbed stairs"),
           ("Did you take your medicine today?", "Yes"), ("Does it continue while you rest?", "I don't know")],
    "fr": [("Comment vous sentez-vous maintenant ?", "J'ai une gêne dans la poitrine"),
           ("Comment vous sentez-vous maintenant ?", "J'ai un peu la tête qui tourne"),
           ("Venez-vous de faire un effort ?", "Non, j'étais assise"), ("Venez-vous de faire un effort ?", "Oui, j'ai monté l'escalier"),
           ("Avez-vous pris vos médicaments aujourd'hui ?", "Oui"), ("Est-ce que ça continue au repos ?", "Je ne sais pas")],
    "darija": [("كيفاش كتحس دابا؟", "كنحس بضيق فالصدر"), ("كيفاش كتحس دابا؟", "شوية دوخة"),
               ("واش درتي شي مجهود دابا؟", "لا، كنت جالسة"), ("واش درتي شي مجهود دابا؟", "إيه، طلعت الدروج"),
               ("واش خديتي الدوا ديالك اليوم؟", "إيه"), ("واش مازال كاين وانتي مرتاحة؟", "ما عرفتش")],
}
PLANS = [[{"type": "medicine", "item": "Bisoprolol 5 mg (morning)"}, {"type": "restriction", "item": "Avoid heavy exercise"}],
         [{"type": "medicine", "item": "Aspirin 75 mg (evening)"}], []]


def make_contexts(lang: str, n: int, seed: int):
    from app.agent.model_interface import QA, Facts
    rnd = random.Random(f"{seed}-{lang}")
    out = []
    for i in range(n):
        kind = rnd.choice(["high", "high", "low", "oxygen", "manual"])
        hr, ox = {"high": (rnd.randint(122, 155), rnd.randint(94, 99)), "low": (rnd.randint(32, 39), rnd.randint(93, 98)),
                  "oxygen": (rnd.randint(70, 95), rnd.randint(84, 91)), "manual": (rnd.randint(70, 110), rnd.randint(93, 99))}[kind]
        base = None if rnd.random() < 0.2 else {"heart_rate": rnd.randint(62, 78), "oxygen": rnd.randint(95, 98), "readings": 21, "days": 14}
        earlier = rnd.sample(EARLIER[lang], k=rnd.choice([0, 0, 1, 1, 2]))
        out.append(Facts(
            trigger={"heart_rate": hr, "oxygen": ox, "source": "manual" if kind == "manual" else "watch", "reason": kind},
            recent_readings=[{"heart_rate": hr, "oxygen": ox, "seconds_ago": s} for s in (30, 15, 0)],
            recent_alerts=[] if rnd.random() < 0.7 else [{"outcome": rnd.choice(["false_alarm", "notify_caregiver"]), "hours_ago": rnd.randint(2, 70)}],
            medical_plan=rnd.choice(PLANS), qa=[QA("free", q, a) for q, a in earlier], language=lang,
            questions_left=5 - len(earlier), baseline=base,
            trend=None if base is None else {"heart_rate_vs_baseline": hr - base["heart_rate"], "oxygen_vs_baseline": ox - base["oxygen"]},
            time_of_day=rnd.choice(["morning", "afternoon", "evening", "night"]), seconds_left=80))
    return out


def export_bank(args) -> int:
    """The rule-based mock asks questions from the bank (app/agent/question_bank.py): export N of them per language,
    spread over every topic (round robin, seeded), with an English reference, for a native speaker to review."""
    from app.agent import question_bank as qb
    langs = [lang.strip() for lang in args.languages.split(",") if lang.strip()]
    rnd = random.Random(args.seed)
    by_topic: dict[str, list] = {}
    for q in qb.BANK:
        for p in range(len(q.text["en"])):
            by_topic.setdefault(q.topic, []).append((q, p))
    for items in by_topic.values():
        rnd.shuffle(items)
    picked, topics = [], sorted(by_topic)
    while len(picked) < args.per_language and any(by_topic.values()):
        for t in topics:
            if by_topic[t] and len(picked) < args.per_language:
                picked.append(by_topic[t].pop())
    rows = []
    for lang in langs:
        for i, (q, p) in enumerate(picked, 1):
            text = q.text[lang][p]
            rows.append({
                "id": f"{lang}-{i:02d}", "language": lang, "topic": q.topic, "safety": q.safety, "key": qb.make_key(q.qid, p),
                "question": text, "english_reference": q.text["en"][p], "words": len(text.split()),
                "choices": " | ".join(lab.get(lang) or lab["en"] for _, lab in qb.CHOICE_SETS[q.choices]),
                "review_natural_wording (yes/no)": "", "review_clear_for_older_adults (yes/no)": "",
                "review_suggested_rewrite": "", "review_comment": "",
            })
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}-bank"
    csv_path, md_path = out / f"questions-{stamp}.csv", out / f"questions-{stamp}.md"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel shows Arabic correctly
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    md = [f"# Mock-model questions for native-speaker review - {stamp}",
          "Darija (Arabic script) and Arabic are first drafts. Please check: natural wording? clear for older adults? "
          "Suggest a rewrite when needed. Every question must stay under 15 words.\n"]
    for lang in langs:
        md.append(f"\n## {lang}\n\n| # | Topic | Question | English reference | Choices | Words |\n|---|---|---|---|---|---|")
        for r in (r for r in rows if r["language"] == lang):
            md.append(f"| {r['id']} | {r['topic']} | {r['question']} | {r['english_reference']} | "
                      f"{r['choices'].replace(' | ', ' / ')} | {r['words']} |")
    md_path.write_text("\n".join(md), encoding="utf-8")
    print(f"{len(picked)} questions x {len(langs)} languages from the bank ({len(qb.BANK)} questions, "
          f"{len(by_topic)} topics).\nSaved for review:\n  {csv_path}\n  {md_path}")
    return 0


async def main(args) -> int:
    if args.provider in ("mock", "bank"):
        return export_bank(args)
    from app.agent.model_interface import AnthropicModel, MockModel, model_payload
    from app.config import get_settings

    langs = [lang.strip() for lang in args.languages.split(",") if lang.strip()]
    total = len(langs) * args.per_language
    print(f"{args.per_language} questions x {len(langs)} languages = {total} model requests "
          f"(provider={args.provider}, model={args.model}).")
    if args.provider == "anthropic":
        print(f"Estimated API calls: {total} (at most {total * 2} if every reply needs the retry).")
        import anthropic
        try:
            async with anthropic.AsyncAnthropic() as c:
                await c.models.retrieve(args.model)  # free preflight
        except (anthropic.AuthenticationError, TypeError):
            print("No valid API key. Set ANTHROPIC_API_KEY in your environment (or run `ant auth login`).")
            return 2
        except Exception as e:  # noqa: BLE001
            print(f"Preflight failed ({type(e).__name__}: {e}).")
            return 2
        if not args.yes:
            if not sys.stdin.isatty():
                print("Not a terminal: re-run with --yes to confirm.")
                return 2
            if input("Proceed? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled.")
                return 2
    model = AnthropicModel(get_settings(), model=args.model) if args.provider == "anthropic" else MockModel()
    sem = asyncio.Semaphore(args.concurrency)
    rows = []

    async def one(lang, i, facts):
        async with sem:
            sent = model_payload(facts)
            reply = await model.next(facts)
            last = reply.calls[-1] if reply.calls else {}
            status = ("fallback (cautious decision)" if reply.kind == "decision" and "could not give a valid answer" in reply.reason
                      else "valid after retry" if len(reply.calls) > 1 else "valid")
            question = reply.text if reply.kind == "question" else None
            if question is None and reply.key:  # mock model: catalog question
                from app import i18n
                question = i18n.question_text(reply.key, lang)
            ctx = facts.trigger
            rows.append({
                "id": f"{lang}-{i:02d}", "language": lang,
                "context": (f"{ctx['source']} {ctx['reason']}: HR {ctx['heart_rate']}, SpO2 {ctx['oxygen']}%; "
                            f"baseline {('HR %s' % facts.baseline['heart_rate']) if facts.baseline else 'none'}; "
                            f"{facts.time_of_day}; plan: {', '.join(p['item'] for p in facts.medical_plan) or 'none'}"),
                "earlier_answers": " | ".join(f"{q.question} -> {q.answer}" for q in facts.qa) or "(first question)",
                "model_reply": reply.kind,
                "question": question or "",
                "choices": " | ".join(f"{c['value']}: {c['label']}" for c in (reply.choices or [])),
                "decision": f"{reply.outcome.value} ({reply.reason})" if reply.kind == "decision" and reply.outcome else "",
                "words": len(question.split()) if question else "",
                "validation": status,
                "served_by": last.get("served_model") or last.get("model", ""),
                "latency_ms": sum(c.get("latency_ms") or 0 for c in reply.calls),
                "sent_to_model": json.dumps(sent, ensure_ascii=False),
                "review_natural_wording (yes/no)": "", "review_clear_for_older_adults (yes/no)": "",
                "review_suggested_rewrite": "", "review_comment": "",
            })

    jobs = [one(lang, i + 1, f) for lang in langs for i, f in enumerate(make_contexts(lang, args.per_language, args.seed))]
    await asyncio.gather(*jobs)
    rows.sort(key=lambda r: (langs.index(r["language"]), r["id"]))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}-{args.provider}-{args.model}"
    csv_path, md_path = out / f"questions-{stamp}.csv", out / f"questions-{stamp}.md"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel shows Arabic correctly
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    md = [f"# AI questions for native-speaker review - {stamp}",
          "Please check each question: natural wording? clear for older adults? suggested rewrite?",
          "Rules the model must follow: one sentence, 15 words or fewer, everyday words, no diagnosis or medication advice.\n"]
    for lang in langs:
        md.append(f"\n## {lang}\n\n| # | Context | Earlier answers | Question | Choices | Words | Validation |\n|---|---|---|---|---|---|---|")
        for r in (r for r in rows if r["language"] == lang):
            cell = lambda x: str(x).replace("|", "/").replace("\n", " ")
            md.append(f"| {r['id']} | {cell(r['context'])} | {cell(r['earlier_answers'])} | "
                      f"{cell(r['question'] or ('DECISION: ' + r['decision']))} | {cell(r['choices'])} | {r['words']} | {r['validation']} |")
    md_path.write_text("\n".join(md), encoding="utf-8")
    q = [r for r in rows if r["question"]]
    print(f"\n{len(q)}/{len(rows)} replies were questions; {sum(1 for r in rows if r['validation'] != 'valid')} needed the retry or the fallback.")
    print(f"Saved for review:\n  {csv_path}\n  {md_path}")
    return 0


def parse(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--per-language", type=int, default=30)
    p.add_argument("--languages", default="darija,ar,fr,en")
    p.add_argument("--model", default="claude-sonnet-5-5")
    p.add_argument("--provider", choices=["anthropic", "mock", "bank"], default="anthropic",
                   help="mock / bank = export the rule-based model's question bank (offline, free)")
    p.add_argument("--seed", type=int, default=7, help="same seed = same contexts (compare models fairly)")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--out", default=str(ROOT / "reports"))
    p.add_argument("--yes", action="store_true")
    return p.parse_args(argv)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(parse())))
