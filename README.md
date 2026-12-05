🌐 **Live demo:** https://maganty.onrender.com

# ❤️ MAGANTY — Your care, connected

> An AI-native heart-safety web app for adults at cardiac risk. When a smartwatch reading looks unusual, MAGANTY asks a few short questions in **Darija, French or English**, decides the safest next step, and keeps a trusted caregiver in the loop.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-ready-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![Status](https://img.shields.io/badge/status-class%20prototype-orange)

📚 Course project — **CSC 3324 Software Engineering**, Al Akhawayn University.

---

## 📑 Table of contents

1. [Why MAGANTY?](#-why-maganty)
2. [How it works](#-how-it-works)
3. [Features](#-features)
4. [Who uses it](#-who-uses-it)
5. [Safety by design](#-safety-by-design)
6. [Quick start](#-quick-start)
7. [Demo accounts](#-demo-accounts)
8. [Tests](#-tests)
9. [Project structure](#-project-structure)
10. [What is simulated (honest note)](#-what-is-simulated-honest-note)
11. [Future improvements](#-future-improvements)
12. [Team](#-team)

---

## 💡 Why MAGANTY?

A fast or irregular heartbeat is scary, and people often don't know what to do next: ignore it, call a doctor, or call an ambulance. Family members also want to know, but not to be spammed.

MAGANTY gives **one clear next step** in a few seconds, in the patient's own language, and brings in a caregiver only when it makes sense.

## 🔄 How it works

```text
⌚ Reading looks unusual
        ↓
🤖 Short check-in (max 5 questions, text or voice)
        ↓
🧠 Decision
   ├─ ✅ False alarm → keep monitoring
   ├─ 🩺 Need a doctor → advise a medical consultation
   ├─ 👨‍👩‍👧 Notify caregiver → patient approves, caregiver is alerted
   └─ 🚨 Emergency → 10 s cancel window, then emergency escalation
        ↓
📝 Everything is saved: history, notifications, acknowledgements
```

## ✨ Features

### 🧑 Patient
- 🔐 Registration, sign-in and role-based access
- 📱 Responsive dashboard (desktop and mobile)
- 📈 Heart-rate / oxygen history with a trend from real saved readings
- 🧪 Sample watch-input panel for testing (no physical watch is claimed)
- 💬 Short symptom check-in with a visible countdown timer
- 🎙️ **Answer by voice** and 🔊 **listen to questions**, in English, Français and الدارجة
- 👨‍👩‍👧 Care circle: link or create caregiver accounts
- 🩺 Editable medical context, privacy / sharing preferences
- ⏸️ Pause and resume monitoring

### 👨‍👩‍👧 Caregiver
- 🔔 In-app alert inbox (no SMS needed)
- 📋 Alert details with patient context
- ✅ Acknowledge an alert, so the patient sees it
- 📞 One-tap phone link to the patient (user-initiated)

### 🌍 Languages
English · Français · الدارجة (right-to-left). Check-in questions, backend messages and the check-in screen are translated.

## 👥 Who uses it

| Role | What they do |
|---|---|
| 🧑 **Patient** | Gets readings, answers check-ins, approves caregiver alerts |
| 👨‍👩‍👧 **Caregiver** | Receives alerts, acknowledges, checks on the patient |
| 🩺 **Doctor** *(future)* | Reviews history and reports |
| 🛠️ **Admin / team** | Runs the system, reviews logs |

## 🛡️ Safety by design

The AI **only proposes**. The code **decides**.

- 🚨 Words like "can't breathe" or "need help", or **no answer**, go straight to emergency
- ❓ An unclear answer **never** ends as reassurance
- 🫁 Low oxygen is never dismissed
- 🚫 No medical advice or diagnosis text is generated
- ✋ **Approval gate**: every irreversible action (notify caregiver, emergency call) needs an approval record
- ⏱️ **Limits**: max 5 questions, 20 steps, 90 s per check-in, 15 s no-answer, 10 s cancel window, 2 min caregiver confirmation
- 📣 Honest notification states: *Sent → Delivered → Seen → Acknowledged* (or *Not confirmed*), and never "help is on the way" when it isn't known
- ⏲️ Model-call timeout (5 s) with a cautious fallback to caregiver support

## 🚀 Quick start

Requires **Python 3.12+**. No Docker needed.

**🪟 Windows:** double-click `START_WINDOWS.bat`, then open **http://127.0.0.1:8000/**

**🍎 macOS / 🐧 Linux:**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python run_local.py
```

`run_local.py` creates a local `.env` with a random secret and uses SQLite, with simulated messages and calls.

### 🐳 Docker + PostgreSQL

```sh
docker compose up --build
```

### ☁️ Deploy on Render

`render.yaml` is a Blueprint (Docker web service + free PostgreSQL). In Render choose **New → Blueprint** and pick this repo. Run **one** worker (the scheduler lives in the app process). Health check: `/health`.

| Variable | Value |
|---|---|
| `DATABASE_URL` | from the Render database |
| `JWT_SECRET` | generated |
| `MODEL_PROVIDER` | `mock` |
| `SIMULATE_PROVIDERS` | `true` |
| `ALLOW_REAL_EMERGENCY_CALLS` | `false` |
| `ENABLE_GLOBAL_DEMO_TOOLS` | `false` |
| `SEED_DEMO_DATA` | `true` |

## 🔑 Demo accounts

Public, fictional classroom accounts, not real credentials.

| Role | Email | Password |
|---|---|---|
| 🧑 Patient | `aalia@maganty.demo` | `demo1234` |
| 👨‍👩‍👧 Caregiver | `samira@maganty.demo` | `demo1234` |
| 👨‍👩‍👧 Second caregiver | `samir@maganty.demo` | `demo1234` |

💡 Open **two browser tabs** (patient + caregiver) to watch the alert flow live. Sessions are separate per tab.

> 🎙️ **Voice tips:** works best in **Chrome or Edge**, on `localhost` or HTTPS, with microphone permission. Without speech support the buttons hide and typed / tap answers still work. Audio is never recorded or stored by MAGANTY; only the confirmed text answer reaches the server.

## 🧪 Tests

```sh
python -m pytest -q
```

**67 tests pass.** Unit test example: `tests/test_units.py` (thresholds and guardrails).

Includes unit tests (rules, guardrails), integration tests (check-in flow, approval gate, notifications, i18n, voice) and SRD-based checks. Passing tests show the software behaves as specified. They do **not** prove clinical accuracy or live-AI performance. More in `docs/TESTING.md`.

## 🗂️ Project structure

```text
app/
  agent/             Check-in orchestration, model adapter, guardrails, approval gate
  providers/         Simulated / optional provider adapters
  routers/           Auth, patient, caregiver, setup and product APIs
  static/product/    Main responsive web app (app.js, i18n.js, voice.js, fonts)
  models.py          Database models
  rules.py           Deterministic reading-trigger rules
  views.py           Response shapes
  main.py            FastAPI app and scheduler
tests/               Unit and integration tests
docs/                Testing, submission notes, demo script, screenshots
run_local.py         SQLite launcher
Dockerfile · docker-compose.yml · render.yaml
```

## 🎭 What is simulated (honest note)

This is a **class prototype**, so some parts are demonstrations on purpose:

| Part | Status |
|---|---|
| Database, auth, check-in state machine, consent, caregiver permissions, history | ✅ Real and working |
| Voice input / output | ✅ Real, via the browser's speech services |
| Watch readings | 🧪 Entered through a test panel (no real watch) |
| SMS and emergency calls | 🎭 Simulated; in-app notifications are used instead |
| **AI model** | 🎭 **Demo mode: `MODEL_PROVIDER=mock`**, a deterministic, rule-based engine with many varied questions. It is **not a live LLM** |

MAGANTY does not diagnose, prescribe or guarantee detection, and never contacts real emergency services in the classroom setup.

## 🔮 Future improvements

### 🤖 1. A real AI model (the most important next step)
MAGANTY is designed as an **AI-native** app, but for the class demo we used a **mock model** so the behaviour is predictable, free and safe to present. The model sits behind a swappable interface (an Anthropic tool-calling adapter already exists in `app/agent/`), so going live means:

- Set `MODEL_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` (a small prepaid budget is enough)
- Let the model **generate the next question** from the patient's profile, readings and previous answers
- Keep the same guardrails: the model proposes, the code decides
- Build an **evaluation harness** before trusting it: a golden dataset of scenarios, code assertions, an LLM-as-judge with a binary rubric, and a reliability threshold
- Log every model call (prompt, output, latency, cost) for audit

### ⌚ 2. Real devices
- Native smartwatch app (Apple Watch / Wear OS) pushing real heart-rate and SpO₂ data
- Native mobile apps (PWA first) with push notifications
- Background monitoring and battery-aware sampling

### 📡 3. Real communication
- Real SMS and voice calls via Twilio, with safety switches (`EMERGENCY_DEMO_NUMBER`, `ALLOW_REAL_EMERGENCY_CALLS`)
- Web push / mobile push for caregivers
- Integration with local emergency services, subject to legal review

### 🎙️ 4. Better voice and language
- Server-side speech recognition tuned for **Darija** (browser support for Moroccan Arabic is limited)
- Fully translated navigation and every screen
- Offline mode for the check-in

### 🩺 5. Clinical value
- Doctor portal with history and exportable reports
- Personalised thresholds per patient and medication-aware rules
- Clinical validation with cardiologists before any real-world use

### 🔐 6. Production readiness
- Compliance: **Moroccan Law 09-08 (CNDP)**, GDPR and, for the EU, the **AI Act** (a health-related system like this is likely *high-risk*)
- Encrypted data at rest, audit logs, consent management, data-deletion flows
- Alembic migrations, monitoring, rate limiting, CI/CD with pre-commit and PR checks
- Horizontal scaling: move the scheduler to a worker/queue

## 👤 Team

| Name | Student ID |
|---|---|
| Fatima Zahrae El Bchiker | 155574 |
| Wissale Elhallabi | 149145 |
| Ismail Fassi Fihri | 145397 |
| Aya Laared | 149457 |
| Mohamed Amine Menouer | 145847 |

Figma prototype: [MAGANTY — high-fidelity](https://www.figma.com/proto/DVtbpJCGEHhw5s0ZAAz7aE/MAGANTY-Patient-Dashboard?page-id=240%3A18&node-id=242-41&starting-point-node-id=242%3A41&scaling=scale-down&content-scaling=fixed)

## 📄 Third-party assets

DM Sans and Manrope are bundled locally under their SIL Open Font Licenses in `app/static/product/fonts/`.

---

⚠️ **Disclaimer:** MAGANTY is an educational prototype. It is not a medical device and must not be used for real medical decisions. In an emergency, call your local emergency number (15 in Morocco).
