# Validation record

Validated on Python 3.12 with the versions in `constraints.txt`.

## Automated suite

`python -m pytest -q` — 60 passed.

Includes threshold rules, sustained readings, emergency-answer guardrails, question/step limits, notification states, caregiver confirmation, emergency fallback/retry behavior, approval requirements, patient/caregiver authorization, input validation, account isolation, registration and saved profile/readings, disabled global demo tools, and provider-error fallback.

## Browser acceptance

Checked in Chromium at desktop size and 390 × 844 mobile viewport:

- Patient and caregiver sign-in.
- Sample abnormal reading saved through the backend.
- Symptom answer and recommendation.
- Patient approval of caregiver notification.
- Caregiver alert details and confirmation.
- Confirmation visible in patient account.
- Health context saved.
- Privacy preference persisted after reload.
- Reading and check-in history visible.
- Mobile navigation and no horizontal overflow on tested pages.
- No JavaScript page errors during the tested workflow.

An initial mobile status-label overflow was found and fixed. A missing product-router registration was found by automated tests and fixed. A too-fast automated navigation step was adjusted to wait for the preceding page transition.

## Scope of validation

SQLite and simulated providers were exercised. Windows batch scripts were reviewed but not executed on Windows here. The earlier PostgreSQL/container paths are included but were not redeployed or integration-tested against a live PostgreSQL host in this handoff. Live LLM/Twilio calls, a physical wearable, Figma anonymous-view permissions, and public hosting were not verified. Unit tests do not substitute for clinical or live-model evaluation.
