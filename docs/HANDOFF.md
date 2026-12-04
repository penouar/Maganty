# Handoff to the MAGANTY team

This folder is based on the provided Python/FastAPI project, whose included Git head was `45174e8` (27 November 2026). It is a standalone ZIP handoff. Nothing was pushed to the team's Git repository. The outer, separate Node.js project was not merged into this backend.

## What changed

- Added `app/static/product/`: the main responsive patient and caregiver web app.
- Changed `/` to open the product sign-in page.
- Added product capabilities, profile update and reading-history endpoints.
- Connected registration, sign-in, check-in, consent, caregiver alerts and confirmation, history, care-circle management, medical context, preferences, and pause/resume to the existing backend.
- Added local Windows setup/run/test scripts and SQLite launcher.
- Added locally served fonts, with licenses, and reproducible dependency constraints.
- Added automated regression tests and browser acceptance validation.
- Disabled global simulator reset/skip/outbox endpoints by default, while keeping authenticated sample-reading input for classroom testing.
- Required a password when creating a new caregiver account, preventing accounts that cannot sign in.
- Added model-call timeout/error fallback and more careful patient wording.
- Retained the original backend's rules and escalation timings; no claim is made that these rules are clinically validated.

## Running this copy

Use a new folder and stop the old server before starting this one. Do not run both on port 8000. `START_WINDOWS.bat` creates its own environment; do not copy an old `.venv` into the ZIP. The new copy starts with fictional seed data.

## Repository integration

Review this folder, then copy/merge it into your own checkout using your normal workflow. Exclude `.env`, databases, `.venv`, caches and recorded user data. The original Git metadata is deliberately absent from the handoff. Keep the actual source files, tests, docs, requirements, constraints, Dockerfile, and launchers.

The README credits Fatima Zahrae El Bchiker and the original Git author, Mohamed Amine Menouer; confirm this covers the full team. A public repository and Figma anonymous-view permissions still need to be checked by the team. No external publication was performed.
