# MAGANTY — Notes for testing

## Entry point

Open the hosted application root, or run `START_WINDOWS.bat` and open http://127.0.0.1:8000/.

The product starts at the sign-in page. Do not use `/ui/demo.html` as the submitted app entry point; that is the older device simulator.

## Test logins

- Patient: `aalia@maganty.demo` / `demo1234`.
- Caregiver: `samira@maganty.demo` / `demo1234`.
- The sign-in page provides equivalent test-account buttons.

## Try the main flow

1. Sign in as the patient.
2. Expand **Testing panel** at the bottom of Overview.
3. Save a sample reading of **130 bpm / 97% oxygen**. The simulator represents a sustained unusual heart rate.
4. Answer **Not sure** to the check-in question.
5. Choose **Notify my caregivers**.
6. In a separate tab, sign in as the caregiver. Open the alert and press **Confirm receipt**.
7. Return to the patient tab. The alert status shows which caregiver confirmed receipt.
8. Open **My history** to inspect the saved check-in and readings.

You can also edit Health profile, add/remove caregivers, change sharing preferences, or pause automatic monitoring in Settings. The emergency button interrupts the check-in and offers a ten-second cancellation window. This build never places a real emergency call.

## Voice, language and timer (branch `voice-update`)

- **Language**: on the check-in card, pick English / Français / الدارجة (the same setting is in Settings). The current question, buttons and timer change language; Darija is right-to-left.
- **Listen**: press the speaker button next to the question, or tick *Read questions aloud* to hear each new question automatically.
- **Speak your answer**: press the microphone and say "not sure" / "je sais pas" / "ما عرفتش". The card shows what was heard and the choice it maps to; press *Send this answer* or *Try again*. Other phrases are sent as free text.
- **Timer**: the banner at the top of the card counts down from the server value. It turns red and pulses at 5 s or less, on the question, the approval step and the emergency cancellation window.
- Voice needs Chrome or Edge on localhost/HTTPS with microphone permission. In other browsers the voice buttons are hidden and everything works by tapping or typing. No audio is stored by MAGANTY.



The standard check-in answer timeout is 15 seconds; a patient who does not respond follows the inherited backend escalation flow. The caregiver-confirmation deadline is 120 seconds and the emergency cancellation window is 10 seconds. The recorded walkthrough uses longer question/approval waits (60 seconds) and a longer caregiver deadline (180 seconds) for readable captions; the underlying flows are unchanged.

Readings are supplied as test input. SMS/calls are simulated. Assessment uses a deterministic test model. Backend storage, accounts, permissions, answers, decisions, and caregiver acknowledgement are functional. Live wearable/LLM/provider integration has not been validated for this milestone.

## Automated test command

```sh
python -m pytest -q
```

Final validation: 60 tests passed (`tests/test_voice.py` runs the spoken-answer matcher in `voice.js` with node against every check-in choice label; those cases are skipped if node is absent). Unit tests cover deterministic functions/input validation; integration tests cover API behavior and alert flows. This is not a clinical-validation claim.

## Canvas links still to check

- Final Figma prototype: https://www.figma.com/proto/DVtbpJCGEHhw5s0ZAAz7aE/MAGANTY-Patient-Dashboard?page-id=240%3A18&node-id=242-41&starting-point-node-id=242%3A41&scaling=scale-down&content-scaling=fixed
- Public repository: supply the team repository URL containing this final version.
- Hosted URL: supply if deployed; otherwise attach the recorded walkthrough.
- Verify all links in a private browser window. Set Figma access to anyone with the link can view.
