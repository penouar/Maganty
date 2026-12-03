# Maganty

Heart alerts that ask before they act. **Prototype - not a medical device; the emergency call to 15 is simulated.**

FastAPI · PostgreSQL · React + TypeScript (Vite) · Docker. Implements the System Design: rules check (no AI) →
check-in (the model only proposes; max 5 questions / 20 steps / 90 s) → guardrails → approval gate → in-app caregiver
alert / simulated emergency call. The AI is a **rule-based mock by default**; the real-model adapter exists but is off.

## Run it
```bash
cp .env.example .env        # safe defaults: mock AI, in-app notifications, simulated call, dev tools on
docker compose up --build
```
Open **http://localhost:8000**. Sign in with a demo account (password `demo1234`): `aalia@maganty.demo` (patient),
`samira@maganty.demo`, `samir@maganty.demo` (caregivers). API docs: http://localhost:8000/api/docs

The app takes the whole screen (mobile first, works up to desktop) and can be installed as a PWA. One signed-in user per
browser: to see the patient and a caregiver at the same time, use two browsers or a private window.

**Behind a TLS-inspecting antivirus / proxy** (e.g. Avast Web Shield) the Docker build cannot download packages. Pass
that root certificate only for your local build: `docker build --build-arg EXTRA_CA_CERT="$(cat root.pem)" -t maganty-api .`
(Render needs nothing).

### Frontend development
```bash
cd frontend && npm ci && npm run dev     # http://localhost:5173, proxies /api to the backend on :8000
npm run build                            # -> app/static/dist (the Docker image builds it for you)
```

### Developer tools (`DEV_TOOLS=true`, never in production)
* **`/dev`** - send one reading (presets, custom values, fall), skip waiting (+15 s, +11 s, +2 min, +5 min), reset all
  demo data (click twice), and the log of what the system sent (in-app notifications + simulated calls).
* **⌚ in the patient app** - "Connect watch (simulated)": streams a reading every 5 s to the real `/api/readings`
  (normal / fast / slow / low oxygen / fall), so the rules check runs exactly as in production.
* All `/api/dev/*` endpoints answer **404** when `DEV_TOOLS=false` or `APP_ENV=production`.

### Environments
| `APP_ENV` | Dev tools | Demo-account buttons (Phase B) | Use |
|---|---|---|---|
| `development` | `DEV_TOOLS` | yes if `SEED_DEMO_DATA` | your machine |
| `staging` | `DEV_TOOLS` | yes if `SEED_DEMO_DATA` | the Render demo instance |
| `production` | **always off** | **never** | a clean instance |

### 2-minute demo script
Sign in as Aalia in one browser and Samira in another; open `/dev` in Aalia's browser.

| Scenario | Do this | What you see |
|---|---|---|
| SRD case 1 - false alarm | `/dev`: **135 bpm**; answer "fine", then "yes" (effort) | green, "You're okay", nobody notified |
| Stop | 135 bpm; tap *Stop, I'm OK* | logged as false alarm (patient stopped) |
| SRD case 3 - not sure | 135 bpm; "I'm not sure" → *Yes, tell them* | Samira gets a pop-up (**Delivered**, Samir **Not delivered**) → *Open alert* (**Seen**) → *I'm coming* (**Acknowledged**) → Aalia sees "Samira is coming" |
| No caregiver reply | same, nobody confirms → `/dev` **+2 min** | escalation → full-screen red 10 s cancel window → simulated call to 15 |
| SRD case 2 - no answer | **SpO₂ 88%**, answer nothing → **+15 s** | full-screen red emergency, then call + emergency pop-up for caregivers |
| Emergency button | tap **Emergency 15** on the home screen | full-screen red countdown, *Stop* cancels |
| Fall | `/dev` **Fall** (or ⌚ fall mode) | check-in starts at once |
| Call retries | `SIM_CALL_FAILURES=3` in `.env` | 3 tries 10 s apart, then a high-priority "call failed" notification |

## Where each document is implemented
| Document | Code |
|---|---|
| FR1 thresholds (HR >120 / <40 for 30 s, SpO₂ <92) | `app/rules.py` (configurable in `config.py`) |
| FR2/FR3 questions, outcomes, 15 s no-answer, constraints §3.2 | `app/agent/orchestrator.py`, `app/agent/guardrails.py` |
| Tools table (4 safe + 2 irreversible) | `app/agent/tools.py` |
| Approval gate ("no approval row → cannot run") | `app/agent/gate.py` (+ test) |
| FR4/usability F05/F07 (history + location, consent-aware) | `app/views.py`, `app/notify.py` |
| Patient / caregiver apps, PWA | `frontend/src` (React + TypeScript), `frontend/public/sw.js`, `manifest.webmanifest` |
| Delivered ≠ seen ≠ acknowledged (PRD, feedback report) | `Action.status`, `Notification`, `CaregiverReply` |
| FR5/NFR2 emergency call, 3 tries, "call failed" notification | `orchestrator._try_call`, `notify.notify_call_failed` |
| ERD | `app/models.py` (additions marked `ADDED`) |
| Model interface ("minimum data") | `app/agent/model_interface.py` – mock now, Claude adapter ready |

## Architecture notes
* The loop is a **persisted state machine**: every wait is a `deadline_at` on the alert and a 1-second scheduler
  (`tick()`) handles what is due, so a restart loses nothing. Each alert is handled on its own (one broken alert never
  stops the others) under a row lock (`SELECT ... FOR UPDATE SKIP LOCKED`), so a second worker or a double tap cannot
  process the same alert twice. One API worker is still the default.
* The API lives under `/api`; every other path serves the single-page app (deep links work on reload).
* The model can only propose. `guardrails.enforce` guarantees: unanswered / "can't breathe" / "need help" → emergency;
  unclear answers or low oxygen can never end in false alarm or doctor; medical advice text is blocked.
* Tables are created at startup (`create_all`). Add Alembic before changing the schema on a database with real data.

## Notifications (phase 1: in-app, no SMS)
Caregiver alerts, emergency alerts and "the emergency call failed" are **in-app notifications** (`app/notify.py`),
stored per user in `notifications` and pushed live over **Server-Sent Events** (`GET /api/notifications/stream?ticket=`),
with polling (`GET /notifications`) as the fallback. The stream URL carries a 60-second, stream-only ticket
(`POST /notifications/stream-ticket`), never the access token (URLs end up in server logs). The pop-up on the caregiver phone stays until "Open alert";
emergencies ring and vibrate and cannot be put off.

**Status honesty:** a notification is *Delivered* only when the caregiver's app acknowledges it
(`POST /notifications/{id}/delivered`), *Seen* when the details are opened, *Acknowledged* on "I'm coming".
A caregiver with no open app stays **Not delivered**; the patient sees the status per caregiver, and the
2-minute no-confirmation rule still escalates to the (simulated) call to 15.

## Voice answers (phase 2)
The patient can **speak or tap**; tapping always stays available.

- **Speech in / out:** the browser's Web Speech API (free) behind two small interfaces (`SpeechIn`, `SpeechOut` in
  `frontend/src/lib/speech.ts`, swap point `speech.input` / `speech.output`). Languages: Darija `ar-MA` (falls back to `ar`),
  French `fr-FR`, English `en-US`. Without browser support the app says so clearly and the patient taps.
- **Same answer path:** the transcript is sent to the same endpoint as a tap (`POST /api/alerts/{id}/answer` with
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
  (`POST /api/alerts/{id}/speaking`); if the app never says "stopped", the no-answer rule still fires at the cap.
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
