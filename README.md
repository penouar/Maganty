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

## Database migrations
Alembic (`app/migrations`) runs automatically at startup (`app/migrate.py`). A database created before
migrations existed (tables but no `alembic_version`, e.g. the first Render deploy) is stamped as the baseline and
upgraded, so its data is kept. New schema change: edit `app/models.py`, then
`alembic revision --autogenerate -m "..."` and check the generated file. A test checks models == migrations.

## Real LLM
`MODEL_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` (tool-calling adapter in `model_interface.py`). It has not been run against
the live API in this build – run your SRD test cases (100 runs each) before trusting it. The guardrails apply either way.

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
