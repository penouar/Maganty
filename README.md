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
Open **http://localhost:8000** and tap one of the **"Try a demo account"** buttons (no password needed), or create
your own account. Demo accounts: Aalia (patient, emergency call on), Youssef (patient, emergency call **off**), Samira
and Samir (caregivers), Dr. Karim (doctor). Their password, for the API docs, is `maganty-demo-1` (a database seeded
before Phase B keeps the old `demo1234`). API docs: http://localhost:8000/api/docs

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
| `APP_ENV` | Dev tools | Demo accounts | "Forgot password" link | Refresh cookie | Use |
|---|---|---|---|---|---|
| `development` | `DEV_TOOLS` | yes if `SEED_DEMO_DATA` | shown on screen | not `Secure` (plain http) | your machine |
| `staging` | `DEV_TOOLS` | yes if `SEED_DEMO_DATA` | shown on screen | `Secure` (https) | the Render demo instance |
| `production` | **always off** | **never** (not seeded, cannot sign in) | **never shown or logged** | `Secure` | a clean instance |

Staging and production need https (Render provides it); `localhost` also works because browsers treat it as secure.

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
* The schema is managed by Alembic migrations, applied at startup (see "Database migrations").

## Accounts (phase B)
* **Roles**: patient, caregiver, doctor. Anyone can create an account (name, email, phone, password, language) after
  accepting the terms + privacy notice and the "prototype, not a medical device, not a replacement for emergency
  services" notice. Validated on the client *and* the server.
* **Password rule**: at least 10 characters with a letter and a number (max 72 bytes: bcrypt ignores the rest, so
  longer is refused rather than silently truncated). Hashed with bcrypt.
* **Sessions**: a 15-minute access token (JWT, kept in memory only - never in `localStorage`) and a 30-day refresh
  token in an `httpOnly`, `SameSite=Strict` cookie scoped to `/api/auth`, stored server-side as a SHA-256 hash and
  **rotated on every use**. Re-using an already-rotated refresh token later than 30 s after its rotation revokes the
  whole sign-in (stolen-cookie detection); within 30 s it is two tabs refreshing at once and is allowed. Tabs refresh
  one at a time (Web Locks). When the access token expires mid check-in the app refreshes it silently and retries;
  losing the network **never** signs the patient out.
* **Sign out** (this device) revokes that sign-in. **Sign out on all devices**, a password change, a password reset and
  account deletion bump the user's `token_version`, which kills every access token at once, and revoke every refresh token.
* **Brute force**: 5 wrong passwords lock the account for 15 minutes (stored in the database, so it holds across
  processes; the right password is refused while locked). Per-IP rate limits on sign-in (30 / 5 min), sign-up (10 / h),
  forgot password (5 / h) - in memory, per process. Unknown email and wrong password give the same answer and take the
  same bcrypt time.
* **Forgot password** (class version - there is no email provider): `app/mailer.py` is the seam where one plugs in.
  Outside production the reset link is shown on screen (and logged); anyone who knows an email can therefore reset
  that account on the staging site - acceptable for demo data only. In production the link is never shown or logged.
  Links are single-use, expire after 30 minutes, and only the newest one works.
* **Delete my account** (password required; refused during an active check-in or emergency): a patient's readings,
  alerts, questions, actions, approvals, notifications, AI logs, plan, settings and links are deleted. The user row is
  kept as a "Deleted user" tombstone with no name, email, phone or password, so a caregiver's replies and delivery
  records stay truthful in the *patients'* histories. The email can be registered again.
* **Demo accounts** exist only when `SEED_DEMO_DATA=true` and `APP_ENV` is not `production`. In production they are
  not seeded, the one-tap endpoints answer 404, and an `@maganty.demo` account left in the database cannot sign in
  (its password is published). The domain cannot be used to register.
* **Patient onboarding** (`/patient/welcome`): profile → language → **emergency-call consent** (explains the 10 s
  cancel window; an explicit Yes or No is required, the server refuses to finish without it) → caregivers (or an
  explicit "continue without caregivers") → medicines / restrictions → permissions (notifications, microphone,
  location; each explained, "Not now" allowed) → the tour (no Skip here) → connect the (simulated) watch.
  Accounts that existed before Phase B are treated as already onboarded.
* **No call consent**: an emergency still alerts the caregivers in the app (emergency priority, after the same 10 s
  cancel window) and **no call is placed**; the patient is told plainly that 15 was not called. If the caregivers were
  alerted and nobody confirmed within 2 minutes, the escalation is an emergency-priority alert to them (with consent it
  would be the call). The home screen shows a permanent warning while the call is off, and another when there is no
  caregiver. Consent can be changed at any time in Settings.
* **Doctors** can sign in and manage their account; they see patient data only after a patient approves them (Phase C).

## Caregivers and doctors (phase C: invitations)
* **The rule**: only **accepted** caregivers receive alerts or see anything (`app/links.py` is the single place that
  decides). Pending, declined, expired and removed links get nothing.
* **Inviting** (Caregivers page, 👥, and onboarding): search a registered caregiver by **email or phone** (they get an
  in-app invitation and accept or decline), or create an **invite link / short code / QR code** for someone without an
  account. The link opens `/invite/<code>`: it shows who is inviting (first name only), and the person signs in or
  creates a caregiver account; creating the account from the link *is* the acceptance. A code works once and expires
  after 7 days; code lookups are rate-limited. Patients can no longer create caregiver accounts.
* **Per caregiver**: relationship, priority order, and what they may see - location, medicines / restrictions, alert
  history (each AND the patient's global switches). **Everyone accepted is alerted at the same time**; the priority is
  the order shown and sent, never a delay. Removing a caregiver (or a caregiver choosing "stop following") takes
  effect on their next request: the alert details and history answer 404. Max 5 caregivers (pending + accepted).
* **Caregivers** can follow several patients (switcher), see invitations (📨 badge), and the history of patients who
  share it (finished alerts only).
* **Reachability** on the patient's home and Caregivers page: "online now" (live connection), "opened the app ..."
  (last request), and "notifications are off on their phone" (reported by their browser). Only what was observed.
* **Doctors** ask a patient for access by email or phone; the patient approves, declines or later removes the doctor.
  An approved doctor edits the medical plan and reads **finished** alerts; doctors never get notifications and never
  see a running alert. Until approval they see nothing (404).
* **Migration 0006**: links that existed before become accepted (so a running deployment keeps alerting), except
  links to caregivers who never registered, which become pending.

## Navigation per role (phase D)
Phones: a bottom tab bar. Tablets and desktops (768 px and wider): side navigation. Every screen is one tap from a
tab (two at most, e.g. Settings → Account), the active tab is highlighted (`aria-current`), and right-to-left
languages mirror the order.
* **Patient**: Home · History (7-day heart-rate trend with a table view, every alert with "why did the app decide
  this?", and "this was right / wrong" feedback - kept for review, it never changes a decision) · Health plan ·
  Caregivers · Settings (account, language, voice and volume, text size, high contrast, emergency-call consent,
  watch, test notification, "who saw my data", download my data, delete account, tour).
* **Caregiver**: Alerts (unread badge, live pop-up, details at `/caregiver/alerts/<id>`) · Patients · Invitations ·
  Settings (account, **quiet hours** that silence only NON-emergency pop-ups - emergencies always ring - display,
  test notification).
* **Doctor**: Patients · Health plan (editor) · History (finished alerts only) · Settings.
* A running check-in hides the navigation (the patient answers first); an emergency takes the whole screen in red.
* **Who saw my data**: every time a caregiver opens an alert or the patient's history, or a doctor opens the record,
  the history or changes the plan, a row is added to `access_log`; the patient sees the list in Settings.
  **Download my data** (`GET /api/me/export`) returns everything stored about the patient as JSON.

## The mock AI (phase E): different questions for different people
`MODEL_PROVIDER=mock` (the default) runs **`RichMockModel`** (`app/agent/rich_mock.py`): offline, free, rule-based.
It is **not** a real AI, and its rules are **not medical rules**: the question order, the scoring table and every
weight are placeholders marked *pending clinical review*. It only proposes; the guardrails and the approval gate decide.
* **Question bank** (`app/agent/question_bank.py`): 64 questions in 17 topics (chest, breathing, dizziness, pain
  location, exertion, rest, medicine taken, missed doses, food and drink, sleep, stress, appointments, previous alerts,
  time of day, fall, palpitations, fatigue) plus the opening "how do you feel" question. Each has tags, a choice set
  (always with "not sure" and "I need help"), a safety level (red flag / symptom / context), answer weights and two
  paraphrases in Darija (Arabic script), Arabic, French and English, all under 15 words (checked at import).
* **Selection**: "how do you feel" first (worded for the trigger and time of day), then the one red-flag question for
  the symptom given (pain spreading, fainting, head injury after a fall, too breathless to speak, about to collapse),
  then the most relevant follow-ups from the patient's data - trigger type, reading vs personal baseline, medicines
  and restrictions in the plan, recent alerts and outcomes, medicine adherence, time of day - and the previous answer.
  Never the same question twice; one cause question per topic. Paraphrases and ties are chosen with a seeded random
  generator (patient + check-in): different people see different wording, every run is reproducible.
* **Decision**: a concern score from the answers and the data (oxygen, extreme heart rate, distance from baseline,
  recent emergency, missed medicine), not a fixed script. Red-flag "yes" → emergency proposal; "not sure", injection
  attempts or a contradiction ("fine", then chest pain) → caregivers, marked *not sure*; symptoms never end as a false
  alarm; every reason is one factual sentence.
* **Language** follows the patient's current language even in the middle of a check-in (questions are stored as
  `b.<question>.<paraphrase>` and re-rendered); caregivers see the questions and answers in their own language.
* **Twelve demo patients** (login page → "More demo patients"): athlete, older adult on a beta-blocker, anxious with
  three recent false alarms, emergency two days ago, two daily medicines, lower oxygen, poor sleep, palpitations
  history, fall risk, brand-new user, plus Aalia and Youssef. Their invented histories make the mock ask them visibly
  different questions.
* **Evaluation on the mock**: `python scripts/eval_srd.py --provider mock --runs-per-case 20` runs the real app
  in-process against the SRD thresholds (latest run: every threshold passed - expected outcome 100 %, "not sure" 100 %,
  emergencies 100 %, no advice 100 %, ≤ 5 questions 100 %, decision within 5 s 100 %, 240 check-ins).
  `--provider scripted` runs the old fixed script; `--provider anthropic` the real model (asks before spending).
* **Native-speaker review**: `docs/native-review/questions-bank.{md,csv}` - 30 questions per language from the bank,
  spread over every topic, with an English reference and empty reviewer columns
  (`python scripts/sample_questions.py --provider mock` regenerates it).
* **Developer tools**: `/dev` → *Answer for me* (reassuring / concerning / not sure / I need help, whatever the
  question is) and **AI status**: provider, whether the real model is on, the bank, the scoring table, how to switch,
  and the latest model calls with the exact inputs they received.
* `MODEL_PROVIDER=scripted` keeps the old fixed 4-question script (the state-machine tests use it because they script
  exact answers). `MODEL_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` switches to the real model - unchanged, disabled
  by default.

## Health features (phase F)
Every delay, count and limit below is a configurable placeholder marked *pending clinical review* (`app/config.py`).
* **Personal baseline**: the median of the patient's normal readings over 14 days (`app/baseline.py`); shown as
  "your usual" on the History chart and given to the model. Implausible readings never count.
* **Health plan** (Plan tab; an approved doctor edits the same plan): medicines with a dose and reminder times,
  foods to eat, foods to avoid, activities to avoid, other restrictions, and **appointments**.
* **Reminders** (the scheduler checks every 30 s): each medicine time shows a card on the home screen - *Taken* or
  *Later* (30 min). Not confirmed within 60 min → **missed**; **2 missed doses in a row → the accepted caregivers get
  an in-app notification** (normal priority: not an emergency). Restrictions / foods / activities to avoid: one
  reminder a day (09:00). Appointments: 24 h and 2 h before, then "did you go?". Today's adherence and the last
  appointment feed the model's facts (`medicine_taken_today`, `appointment_attended`). Times are the times on the
  **patient's phone**: the app reports its UTC offset (time-zone databases disagree, e.g. for Morocco).
* **Re-measure**: an implausible value (heart rate < 30 or > 220, SpO₂ < 70 %, or a jump of more than 60 bpm in
  15 s) shows "measuring again" and starts nothing; **a second odd value within 60 s starts the check-in anyway**, so
  a real emergency is never ignored twice. Odd values are excluded from the baseline and the trend.
* **Offline**: the red "No connection" banner is always visible; the watch keeps readings on the phone with their
  real time and sends them when back online (older than 2 min: stored for the history, not acted on). The
  **emergency button still works offline**: a full-screen countdown, then a simulated call to 15 *from the phone*; as
  soon as the connection is back the server is told, so the caregivers are alerted (with the usual cancel window).
* **Separate emergency contact** (Settings): e.g. a neighbour without the app - given to the (simulated) emergency
  call and shown to caregivers on the alert.
* **Privacy controls** (Settings): share location / medicines with caregivers (each caregiver can be limited further),
  "who saw my data", download my data, delete my account.
* **Explainability**: "Why?" on the patient's result screen (the reasons), "why did the app decide this?" in History,
  "Why you're alerted" on the caregiver's alert.
* **"I'm on my way"**: after "I'm coming", a caregiver can say they left; the patient sees "Samira is on the way".
* Also from earlier phases: alert history + trend chart (D), fall detection as a trigger (A), accessibility modes -
  text size, high contrast, volume (D).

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


## Browser tests, CI and hardening (phase G)
* **Playwright + axe** (`frontend/e2e`, phone / tablet / desktop): register → onboarding → invite link → the caregiver
  creates an account from it → reading → check-in → caregiver pop-up → "I'm coming"; emergency + cancel; no-answer
  escalation; login errors; menus per role; right-to-left; offline banner; WCAG 2.1 A/AA scans (no serious or critical
  violation); every test fails on a console error. Run against a local stack:
  `RATE_REGISTER_PER_IP=1000 docker compose up -d` then `cd frontend && PW_CHANNEL=chrome npm run e2e`.
* **CI** (`.github/workflows/ci.yml`): lint, secret scan, tests on SQLite and PostgreSQL, the SRD evaluation on the
  mock, TypeScript, build, `npm audit`, and the Playwright suite against PostgreSQL.
* **Hardening**: authorization tested on every endpoint; API docs off in production; `/health` checks the database
  (503 if it does not answer); our own access log never writes query strings (reset tokens, stream tickets) and
  uvicorn's is off; `LOG_FORMAT=json` for structured logs; no CORS (same-origin only); react-router / vite upgraded
  (`npm audit`: 0 vulnerabilities); caregivers get a system notification + an unread count in the tab title when the
  tab is in the background.

## Known limitations
* **The AI is a rule-based mock** (`MODEL_PROVIDER=mock`). Real-model support exists (`MODEL_PROVIDER=anthropic`) but
  is disabled; its questions, thresholds, scores and caregiver guidance are placeholders *pending clinical review*.
* The emergency call to 15 is **always simulated**. There is no SMS and no email: notifications are in-app only, and
  "forgot password" shows the link on screen outside production (anyone can reset a demo/staging account).
* Real smartwatches are not connected: the watch is simulated (developer tool).
* Rate limits are per process (in memory); emails are not verified; the Darija and Arabic texts need a native
  speaker's review (`docs/native-review/`).
* Not tested on real phones: speech recognition, vibration, PWA install, system notifications on mobile browsers.
