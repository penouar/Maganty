"""Voice / language check-in helpers.

The spoken-answer rules live in app/static/product/voice.js (matchSpokenChoice). These tests run that
function with node against every real choice label in app/i18n.py, so the JS and the backend catalogue
cannot drift apart. They are skipped if node is not installed; the backend tests below always run.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app import i18n

VOICE_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "product" / "voice.js"
NODE = shutil.which("node")


def run_js(expr: str):
    """Evaluate `expr` (with voice.js exports in scope as `v`) in node and return the JSON result."""
    script = f"import * as v from {json.dumps(VOICE_JS.as_uri())}; console.log(JSON.stringify({expr}));"
    out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True,
                         encoding="utf-8", timeout=30, check=True)
    return json.loads(out.stdout)


needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


@needs_node
def test_every_choice_label_maps_to_its_value_in_all_languages():
    cases = []
    for key in i18n.QUESTIONS:
        for lang in i18n.LANGS:
            choices = i18n.question_choices(key, lang)
            cases += [{"said": c["label"], "choices": choices, "want": c["value"]} for c in choices]
    got = run_js(f"{json.dumps(cases)}.map(c => v.matchSpokenChoice(c.said, c.choices)?.value ?? null)")
    assert got == [c["want"] for c in cases]


@needs_node
@pytest.mark.parametrize("said,lang,want", [
    ("Yeah", "en", "yes"), ("nope.", "en", "no"), ("I don't know", "en", "not_sure"), ("I'm not sure", "en", "not_sure"),
    ("Ouais", "fr", "yes"), ("non", "fr", "no"), ("je sais pas", "fr", "not_sure"),
    ("إيه", "darija", "yes"), ("لا", "darija", "no"), ("معرفتش", "darija", "not_sure"),
    ("my left arm hurts since this morning", "en", None),   # free text, not a choice
    ("yes no", "en", None),                                  # ambiguous -> free text, never a guess
    ("", "en", None),
])
def test_spoken_synonyms_and_free_text(said, lang, want):
    choices = i18n.question_choices("exertion", lang)  # yes / no / not_sure
    assert run_js(f"v.matchSpokenChoice({json.dumps(said)}, {json.dumps(choices)})?.value ?? null") == want


@needs_node
def test_speech_locales_and_ui_strings():
    assert run_js("['en','fr','darija','xx'].map(v.speechLocale)") == ["en-US", "fr-FR", "ar-MA", "en-US"]
    assert run_js("[v.t('en','respond_in',{s:12}), v.t('fr','stop'), v.t('darija','urgent'), v.t('xx','listen')]") == [
        "Respond in 12s", "Arrêter la vérification", "محتاج مساعدة دابا", "Listen"]


async def test_voice_module_is_served(api):
    r = await api.http.get("/ui/product/voice.js")
    assert r.status_code == 200 and "matchSpokenChoice" in r.text


async def test_language_setting_drives_checkin_state(api):
    for lang in ("fr", "darija", "en"):
        assert (await api.http.put("/me/settings", headers=api.aalia, json={"language": lang})).status_code == 200
        assert (await api.http.get("/alerts/state", headers=api.aalia)).json()["language"] == lang
    assert (await api.http.put("/me/settings", headers=api.aalia, json={"language": "es"})).status_code == 422
