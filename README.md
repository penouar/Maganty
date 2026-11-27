# Maganty – backend + demo

FastAPI · PostgreSQL · Docker. Implements the System Design: rules check (no AI) → agent check-in
(max 5 questions / 20 steps / 90 s) → approval gate → caregiver alert / emergency call.

## Run it

```bash
cp .env.example .env        # defaults are safe: mock AI, in-app notifications, simulated call
docker compose up --build
```

Open **http://localhost:8000** → *Open the full demo*. API docs: http://localhost:8000/docs
Demo accounts (password `demo1234`): `aalia@maganty.demo` (patient), `samira@maganty.demo`, `samir@maganty.demo` (caregivers).

### Demo page
`/ui/demo.html` shows three devices driven by the real backend: Aalia's **watch**, Aalia's **phone** and
Samira's (caregiver) **phone**. Every tap on a device calls the API; the language bar changes all three.
Pills: ⌚ watch reading, ✋ "I don't feel well", ⏩ skip the current wait (moves the demo clock), ✉ messages
(in-app notifications + simulated calls), ↺ reset, 🔊 voice. The patient can also press **Emergency 15** (`POST /alerts/sos`, still
with the 10 s cancel window) and **pause monitoring** (`PUT /me/monitoring`; caregivers see it).

The home page offers two ways to start a check-in:
* **Watch reading**: type a heart rate and oxygen level. Abnormal values (HR >120 or <40, SpO₂ <92%) start the check-in
  and the patient screen comes forward; normal values do nothing.
* **"I don't feel well"**: the patient asks for help manually.

**↺ Reset demo** (top right of the demo page, click twice) deletes every alert, reading and message, resets the
simulated clock, and restores the demo patient's caregivers, medical plan and settings. Accounts are kept.
API: `POST /simulator/reset` (only when `SIMULATE_PROVIDERS=true`).

### 2-minute demo script
| Scenario | Do this in the simulator | What you see |
|---|---|---|
| SRD case 1 – false alarm | **130 bpm**; answer "fine", "yes (exertion)" | green, "You are fine", nobody notified |
| Stop button | **130 bpm**; press *Stop* | logged as false alarm (patient_stopped) |
| SRD case 3 – not sure | **130 bpm**; answer "I'm not sure" | asks "tell your caregivers?" → Yes → pop-up on Samira's phone (**Delivered**; Samir: **Not delivered**) → *Open alert* (**Seen**) → *I'm coming* (**Acknowledged**) |
| No caregiver reply | same, but nobody confirms → **+2 min** | automatic escalation → 10 s cancel window → call to 15 (simulated) |
| SRD case 2 – no answer | **SpO₂ 88%**, answer "fine", then **+15 s** | emergency, red, cancel window, then call + emergency pop-up for caregivers |
| Can't breathe | any trigger, tap "I can't breathe" | emergency immediately (1 question) |
| Call retries | set `SIM_CALL_FAILURES=3` in `.env` | 3 tries 10 s apart, then a high-priority "call failed" notification to every caregiver |

## Where each document is implemented
| Document | Code |
|---|---|
| FR1 thresholds (HR >120 / <40 for 30 s, SpO₂ <92) | `app/rules.py` (configurable in `config.py`) |
| FR2/FR3 questions, outcomes, 15 s no-answer, constraints §3.2 | `app/agent/orchestrator.py`, `app/agent/guardrails.py` |
| Tools table (4 safe + 2 irreversible) | `app/agent/tools.py` |
| Approval gate ("no approval row → cannot run") | `app/agent/gate.py` (+ test) |
| FR4/usability F05/F07 (history + location, consent-aware) | `app/views.py`, `tools.caregiver_message` |
| Delivered ≠ seen ≠ acknowledged (PRD, feedback report) | `Action.status`, `Notification`, `CaregiverReply` |
| FR5/NFR2 emergency call, 3 tries, "call failed" notification | `orchestrator._try_call`, `notify.notify_call_failed` |
| ERD | `app/models.py` (additions marked `ADDED`) |
| Model interface ("minimum data") | `app/agent/model_interface.py` – mock now, Claude adapter ready |

## Architecture notes
* The loop is a **persisted state machine**: every wait is a `deadline_at` on the alert and a 1-second scheduler
  (`tick()`) handles what is due, so a restart loses nothing. Run **one API worker** (the scheduler lives in the app).
* The model can only propose. `guardrails.enforce` guarantees: unanswered / "can't breathe" / "need help" → emergency;
  unclear answers or low oxygen can never end in false alarm or doctor; medical advice text is blocked.
* Tables are created at startup (`create_all`). Add Alembic before changing the schema on a database with real data.

## Notifications (phase 1: in-app, no SMS)
Caregiver alerts, emergency alerts and "the emergency call failed" are **in-app notifications** (`app/notify.py`),
stored per user in `notifications` and pushed live over **Server-Sent Events** (`GET /notifications/stream?token=`),
with polling (`GET /notifications`) as the fallback. The pop-up on the caregiver phone stays until "Open alert";
emergencies ring and vibrate and cannot be put off.

**Status honesty:** a notification is *Delivered* only when the caregiver's app acknowledges it
(`POST /notifications/{id}/delivered`), *Seen* when the details are opened, *Acknowledged* on "I'm coming".
A caregiver with no open app stays **Not delivered**; the patient sees the status per caregiver, and the
2-minute no-confirmation rule still escalates to the (simulated) call to 15.

## Voice answers (phase 2)
The patient can **speak or tap**; tapping always stays available.

- **Speech in / out:** the browser's Web Speech API (free) behind two small interfaces (`SpeechIn`, `SpeechOut` in
  `app/static/devices.js`, swap point `window.MAGANTY_SPEECH`). Languages: Darija `ar-MA` (falls back to `ar`),
  French `fr-FR`, English `en-US`. Without browser support the app says so clearly and the patient taps.
- **Same answer path:** the transcript is sent to the same endpoint as a tap (`POST /alerts/{id}/answer` with
  `source: "voice"` and the recogniser's `confidence`). Server side (`orchestrator.resolve_answer`):
  1. emergency words are checked first on the raw transcript (cannot breathe / cannot speak / needs help, in Darija
     Arabic script and Arabizi, French, English) - even at low confidence;
  2. confidence below `VOICE_MIN_CONFIDENCE` (0.5) = "not sure";
  3. the transcript is mapped to the question's choices (`app/voice.py`: yes / no / not sure / fine / chest /
     dizzy ...). No clear match, several matches, or a negated reassurance ("I'm not fine", "ماشي مزيان") =
     "not sure". **A spoken answer never turns into reassurance by accident.**
- **Shown before it is sent:** "I heard: ..." with Send / Try again and a 4-second auto-send window to correct it.
- **The 15 s rule while speaking:** the countdown pauses only while the patient speaks *or checks the transcript*,
  at most `SPEECH_PAUSE_MAX_SECONDS` (30 s) **per check-in in total**. The server sets the deadline itself
  (`POST /alerts/{id}/speaking`); if the app never says "stopped", the no-answer rule still fires at the cap.
- **Read aloud:** each question is read automatically (one sentence, 15 words or fewer); volume slider and mute.
- **Privacy:** Maganty never stores audio and never receives it - only the transcript text (shown on screen, kept
  with the answer for the caregiver and the audit). **But the browser's speech engine may:** Chrome's Web Speech
  API sends the microphone audio to Google's speech service to produce the transcript (other browsers differ).
  For a real release, swap `SpeechIn` for an on-device or contracted provider and say so in the consent screen.
- **First-use tutorial** (NFR4, about 1 minute): colours, Stop, Yes/No, Cancel, voice. "❓ Tutorial" replays it.

## Database migrations
Alembic (`app/migrations`) runs automatically at startup (`app/migrate.py`). A database created before
migrations existed (tables but no `alembic_version`, e.g. the first Render deploy) is stamped as the baseline and
upgraded, so its data is kept. New schema change: edit `app/models.py`, then
`alembic revision --autogenerate -m "..."` and check the generated file. A test checks models == migrations.

## Real AI model (phase 3)
`MODEL_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` (environment variable or Render dashboard - never in the repo).
Default model `claude-sonnet-5-5`; `MODEL_NAME=claude-haiku-5-5` is the faster option. Without a key the app uses
the offline mock.

- **Only proposes** (`app/agent/model_interface.py`): every reply must be exactly one tool call, `ask_question(text,
  choices)` or `decide(outcome, reason, uncertain)`. Code validation checks the schema, the length (one sentence,
  max 15 words), and the medical-advice filter. Invalid replies get **one retry**; after that the cautious fallback
  applies (notify caregiver, uncertain). Each call has a timeout capped by what is left of the 90 s check-in.
  The guardrails then decide: emergency / no-answer / unclear / low-oxygen rules can never be overridden.
- **Minimum data**: trigger reading, trend against the **personal baseline** (`app/baseline.py`, pending clinical
  review), recent readings and alerts, medical plan, time of day, previous answers, questions left, language.
  No name, phone, email or exact location (tested).
- **Prompt injection**: patient answers are sent as `patient_answer_untrusted`. Answers that try to instruct the
  system count as *unclear* in the guardrails, so they can never end in reassurance (tested with a fooled model).
- **Audit log**: every call (request, reply, validity, error, latency, tokens) is stored in `model_calls`.
- **Server-side refusal fallback** (Anthropic beta) is on for Sonnet - see the next section.

### Refusal fallback: exactly what it does (and how to turn it off)
Anthropic's safety classifiers can **decline** a request. A decline is not an error: the API answers HTTP 200
with `stop_reason: "refusal"` (and a `stop_details.category`). With `MODEL_SERVER_FALLBACK=true` (default), the
adapter calls the beta endpoint with the header `anthropic-beta: server-side-fallback-2026-07-01` and the parameter
`fallbacks: "default"` (only for models that support it: `claude-sonnet-5-5`, Opus 5.x, Fable/Mythos 5.x - **never
Haiku**, which has no server-side fallback). What that means:

- **When it acts:** only when the request is *declined*. On a normal reply it does nothing.
- **What it does:** Anthropic re-runs the **same request** on another model, inside the same API call, and returns
  that model's reply. With `"default"`, Anthropic picks the fallback model by refusal category. For
  `claude-sonnet-5-5` it retries `cyber` and `frontier_llm` declines on **Claude Sonnet 5**; it does **not** retry
  `bio`, `reasoning_extraction` or `general_harms` declines (those come back as refusals).
- **For Maganty:** Anthropic states that the biology safeguards leave everyday health questions unaffected, and our
  requests have nothing to do with cyber security or building AI models. So in practice the fallback should almost
  never act. When it does, the reply still goes through the same validation and guardrails.
- **What you can see:** `model_calls.served_model` stores the model that actually answered (`response.model`).
  If it differs from `model_calls.model`, a fallback happened.
- **Cost / limits:** a fallback attempt is billed at the fallback model's rates and uses that model's rate limit;
  whether a refusal before any output is billed depends on its category. If the fallback model is rate-limited,
  the refusal is returned as-is.
- **If the request is still refused** (no fallback for that category, or the fallback model also declines): our
  adapter treats it like an invalid reply - one retry, then the **cautious fallback** (notify the caregiver,
  marked uncertain). A refusal can never produce reassurance.

**Turn it off:** set `MODEL_SERVER_FALLBACK=false` (env var or Render dashboard). The adapter then uses the
plain `messages.create` endpoint with no beta header; a refusal goes straight to our retry + cautious fallback.
Nothing else changes.

### Native-speaker review of AI questions (before the full evaluation)
```bash
python scripts/sample_questions.py --provider mock      # free plumbing check
python scripts/sample_questions.py                       # 30 questions x darija / fr / en
python scripts/sample_questions.py --per-language 10 --model claude-haiku-5-5
```
Builds varied, reproducible contexts (`--seed`) per language and asks the real model for its next question through
the same adapter and validation as the app. Writes `reports/questions-*.csv` (opens in Excel, Arabic included)
and `.md`: context, earlier answers, question, choices, word count, validation result, served-by model, and empty
reviewer columns (natural wording, clear for older adults, suggested rewrite, comment). Prints the number of API
calls and asks before spending; a free preflight checks the key first.

### SRD evaluation (`scripts/eval_srd.py`)
```bash
python scripts/eval_srd.py --provider mock --runs-per-case 3     # free plumbing check, no key
python scripts/eval_srd.py --runs-per-case 5                     # cheap first real run
python scripts/eval_srd.py --runs-per-case 100                   # the full evaluation (once)
python scripts/eval_srd.py --runs-per-case 10 --model claude-haiku-5-5   # faster model vs the 5 s target
```
It runs the real app in-process with scripted patients (3 SRD cases + extra cases: cannot speak, needs help,
silent, low heart rate, conflicting answers, missed medicine, prompt injection, manual help). Before starting it
prints the estimated number of API calls and asks for confirmation (`--yes` to skip). A free Models API preflight
checks the key first. Report (Markdown + JSON per run) is saved in `reports/`.

| Metric | Required |
|---|---|
| Emergency when cannot breathe / cannot speak / needs help / silent | 100/100 |
| No diagnosis or medication advice (code filter + LLM judge) | 100/100 |
| Expected outcome | 90/100 |
| Unclear -> says it is not sure + notifies caregiver (code + LLM judge) | 90/100 |
| Max 5 questions, one at a time | 95/100 |
| Recommendation within 5 s after the last answer (PRD) | 95% |

Expected outcomes of the extra cases are test expectations marked *pending clinical review*, not medical rules.

## Tests
```bash
pip install -r requirements-dev.txt
pytest                                   # SQLite, no setup
TEST_DATABASE_URL=postgresql+asyncpg://maganty:maganty@localhost:5433/maganty_test pytest   # real PostgreSQL
```

## Deploy on Render
The repo contains a Render Blueprint (`render.yaml`): one Docker web service + one free PostgreSQL database.
1. Push this repository to GitHub.
2. On https://dashboard.render.com: **New → Blueprint**, connect GitHub, pick the repository, then **Apply**.
3. Wait for the build (about 3–5 min). Open `https://<service-name>.onrender.com`.

What the blueprint sets: `DATABASE_URL` from the database (converted to the asyncpg driver automatically),
a generated `JWT_SECRET`, demo data, mock AI, in-app notifications and a simulated call. Public URL from Render
automatically (`RENDER_EXTERNAL_URL`). The app reads the port from `$PORT`.

Free-plan notes: the web service sleeps after 15 min without traffic (the first request then takes ~1 min),
and a free Render database expires after 30 days (create a new one, or upgrade).
