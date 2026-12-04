# MAGANTY — Your care, connected

MAGANTY is a working web application for adults who want a clear next step after an unusual heart-rate reading and a way to involve a trusted caregiver. This milestone adds a responsive patient and caregiver application to the team's FastAPI backend.

The main application opens at **http://127.0.0.1:8000/**. The older three-device simulator is retained at `/ui/demo.html` for reference; it is not the application homepage.

## Team

- **Fatima Zahrae El Bchiker** — project contributor; final application and UI integration.
- **Mohamed Amine Menouer** — original backend and device demo, as attributed in the supplied Git history.

## Run on Windows — no Docker needed

Use Python 3.12 or newer. This build was tested with Python 3.12.

1. Extract the ZIP into a new folder, keeping the old project as a backup.
2. Stop the old server with **Ctrl+C** so port 8000 is available.
3. Double-click **START_WINDOWS.bat**. The first run creates a virtual environment and installs dependencies; internet access is needed for installation.
4. Open **http://127.0.0.1:8000/** and keep the terminal open.

Alternatively, in a terminal opened inside this folder:

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt
python run_local.py
```

On macOS/Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python run_local.py
```

`run_local.py` creates a local `.env` with a random signing secret and uses SQLite. It forces simulated messages/calls and disables destructive global demo controls. User data is stored in `maganty_local.db`. Both `.env` and database files are ignored by Git and excluded from the handoff ZIP. Do not copy the SQLite database into a public repository.

## Test accounts

These are public, fictional classroom accounts, not real credentials.

| Role | Email | Password |
|---|---|---|
| Patient | `aalia@maganty.demo` | `demo1234` |
| Caregiver | `samira@maganty.demo` | `demo1234` |
| Second caregiver | `samir@maganty.demo` | `demo1234` |

The sign-in page also provides Patient and Caregiver test-account buttons. Sessions are stored separately in each browser tab. Use two tabs to observe the patient and caregiver flow at the same time. New patients can register; a patient can create/link caregiver accounts from **Care circle**. A new caregiver account requires a password.

## Working core features

- Patient registration, sign-in, caregiver sign-in, role-based access.
- Responsive desktop and mobile dashboards.
- Saved heart-rate/oxygen readings and a trend based on actual recorded values.
- Sample watch-input panel for testing; no physical-watch integration is claimed.
- Short symptom check-in, at most five questions, with a deterministic test-model implementation and an optional existing Anthropic adapter.
- Outcomes: continue monitoring, medical consultation, caregiver support, or emergency escalation.
- Immediate interruption of questions for explicit urgent-help answers.
- Patient approval before the ordinary caregiver-notification flow.
- Distinct sent, delivered, seen, and acknowledged states.
- Caregiver inbox, alert details, patient context, acknowledgement, and a user-initiated phone link.
- Patient display of the caregiver's acknowledgement, without claiming help has arrived.
- Reading/check-in history, personal details, editable medical context, caregiver management, privacy preferences, and monitoring pause/resume.
- Check-in questions and backend messages in English, French, and Darija. The check-in screen (buttons, timer, Stop / urgent help) is also translated, and a language selector (English / Français / الدارجة) is on the check-in screen and in Settings; Darija is shown right-to-left. Other navigation stays in English.

- **Read questions aloud**: a *Listen* button next to each question, plus an optional *Read questions aloud* toggle (remembered in the browser) that reads each new question automatically. Voice follows the language: en-US, fr-FR, ar-MA (falls back to ar-SA or any Arabic voice).
- **Answer by voice**: *Speak your answer* uses the browser's speech recognition. The patient sees what was heard and confirms or retries; clear answers (yes / no / not sure and the other choice labels, in all three languages) select that choice, anything else is sent as the free-text answer.
- **Prominent timer**: a large sticky banner at the top of the check-in card ("Respond in 12s") shows the server's `seconds_left` for questions, the *Notify my caregivers* step and the 10-second emergency cancellation window. At 5 seconds or less it turns red and pulses, and the text still states the time. Screen readers hear it through `aria-live="polite"`.

> **Voice needs browser speech support.** It works best in Chrome or Edge, served over `localhost` or HTTPS, with microphone permission. Where it isn't supported (e.g. Firefox has no speech recognition), those buttons are hidden and the tap/typed answers work exactly as before. Speech is handled by the browser's own speech service, which may send the audio to the browser vendor (for example, Chrome uses Google's service). MAGANTY never records or stores audio; only the confirmed text answer reaches the server.
- A five-second model-call timeout with a cautious caregiver-support fallback when assessment fails.

## What is simulated

The default classroom configuration uses `MODEL_PROVIDER=mock` and `SIMULATE_PROVIDERS=true`.

The database, authentication, validation, check-in state machine, consent, caregiver permissions, history, and acknowledgement flow are working backend features. Watch readings are entered through the testing panel. SMS and emergency calls are simulated. The default assessment is deterministic; it is **not a live LLM**. The application explicitly labels this behavior.

A live provider requires your own environment configuration, further validation and evaluation; it is not needed for the supplied demonstration. This prototype does not diagnose, prescribe, guarantee detection, or automatically contact a real emergency service in the classroom configuration.

## Run automated tests

```sh
python -m pytest -q
```

On Windows you can also double-click `TEST_WINDOWS.bat` after setup.

**60 tests passed** in the final Python 3.12 environment. The suite includes small deterministic unit tests and integration tests. For example, `tests/test_product.py::test_reading_accepts_valid_values` verifies a single input schema; invalid values are rejected automatically. `tests/test_units.py` tests threshold/rule functions and guardrails. These unit tests are distinct from model evaluations; passing them does not establish clinical accuracy or live-AI performance.

The application also passed browser acceptance checks for the patient-to-caregiver alert flow, acknowledgement reflected on the patient screen, saved medical context, persisted sharing preferences, reading history, and navigation at 390px width. See `docs/TESTING.md`.

## Structure

```text
app/
  agent/             Check-in orchestration, model adapter, guardrails, consent gate
  providers/         Simulated/optional provider adapters
  routers/           Authentication, patient, caregiver, setup and product APIs
  static/product/    Main responsive web application + locally bundled fonts
                     (voice.js: check-in UI strings, speech helpers, spoken-answer matching)
  static/            Original demo screens, retained for reference
  models.py          Database models
  rules.py           Deterministic reading-trigger rules
  views.py           Patient and caregiver response shapes
  main.py            FastAPI app, scheduler and static routes
tests/               Automated unit and integration tests
docs/                Testing, handoff, submission notes and recording script
run_local.py         SQLite classroom launcher
START_WINDOWS.bat    Windows installation and launch
TEST_WINDOWS.bat     Windows test launcher
Dockerfile           Container deployment
render.yaml          Existing-style deployment blueprint, updated for product defaults
constraints.txt      Versions used for the validated environment
```

## Figma final prototype

[Open final high-fidelity prototype](https://www.figma.com/proto/DVtbpJCGEHhw5s0ZAAz7aE/MAGANTY-Patient-Dashboard?page-id=240%3A18&node-id=242-41&starting-point-node-id=242%3A41&scaling=scale-down&content-scaling=fixed)

The **Final app · High fidelity** page contains 15 editable mobile screens, reusable buttons/navigation, app color tokens, matching Manrope/DM Sans typography, and linked patient/caregiver flows. The original **Patient flow** page is preserved. Prototype interactions illustrate the main user journeys; the implemented web app owns real saved state, timers, validation and account operations.

Before submission, set file sharing to **Anyone with the link can view** and verify the prototype in a private browser window. Public sharing has not been verified from this environment.

## Hosting or recorded demonstration

The assignment accepts a 3–5 minute recording if hosting is unavailable. The handoff includes a separate captioned recording of the working app. No repository was pushed or website deployed as part of this handoff, following the requested ZIP-only workflow.

For a future backend deployment, use the included Dockerfile with a persistent PostgreSQL database. Set `DATABASE_URL`, a strong `JWT_SECRET`, `MODEL_PROVIDER=mock`, `SIMULATE_PROVIDERS=true`, `ALLOW_REAL_EMERGENCY_CALLS=false`, `ENABLE_GLOBAL_DEMO_TOOLS=false`, and `SEED_DEMO_DATA=true` for classroom testing. Run one API worker because the scheduler runs in the application process. The root path serves the app; `/health` is the health check. Platform availability, plan pricing and sleep limits must be checked when deploying. A static-only host cannot run this FastAPI backend by itself.

## Submission checklist

- Confirm the Team section is complete; the backend contributor name was taken from the supplied Git history.
- Ensure the public repository contains this final code and can be opened without signing in.
- Submit the final Figma prototype link above after checking viewer permissions.
- Submit a hosted app link **or** the included recorded demo.
- Include `docs/SUBMISSION_NOTES.md` as testing notes.
- Open every submission link in a private browser window before submitting.

## Third-party assets

DM Sans and Manrope are bundled locally under their included SIL Open Font Licenses in `app/static/product/fonts/`. No external font request is required to render the main app.
