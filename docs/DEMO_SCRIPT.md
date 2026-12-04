# Three-to-five-minute presentation guide

Open the actual app at `/`, not `/ui/demo.html`.

1. **Introduction:** MAGANTY supports adults who may be alone when a reading seems unusual. It asks questions, recommends a next step, and helps a caregiver acknowledge an alert.
2. **Patient overview:** Sign in as Aalia. Show the saved reading, care circle and Start a check-in button. Mention that this is the real app interface; the watch input is simulated for the classroom.
3. **Personal context:** Open Health profile and show saved context. Open Care circle and Settings to show the patient's control over caregivers and sharing.
4. **Trigger:** In the Overview testing panel, submit 130 bpm and 97% oxygen. Answer Not sure. Explain that the prototype uses a deterministic model by default, with an optional LLM adapter in the backend.
5. **Patient approval:** Choose Notify my caregivers. Explain the separate sent, delivered, seen and acknowledged states.
6. **Caregiver:** In a second tab, sign in as Samira. Open the alert, show the reason and patient answers, then Confirm receipt.
7. **Patient confirmation:** Return to Aalia. Show Samira's acknowledgement and explain that receipt does not mean help has arrived.
8. **History and tests:** Show saved history. Mention the automated test command, `python -m pytest -q`, and distinguish deterministic unit tests from future live-model evaluation.
9. **Limits:** Conclude that real wearable, live SMS/call and live-model validation remain future work. This build stores actual app state while simulating those external integrations.

The supplied recording is captioned and has no narration. You may record your own voice using this guide if your instructor prefers narration.
