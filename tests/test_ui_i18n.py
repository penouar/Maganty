"""The whole UI is translated: every language has every key, and every English UI string in app.js has a translation.
Fails when a string is added to the UI without its French and Darija versions."""
import json
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static" / "product"
# not UI text: code fragments the extractor sees, brand names, language names, examples
IGNORE = {"MAGANTY", "English", "Français", "+212 …", "you@example.com", "bpm", "danger wide", "text small", "My space &nbsp; / &nbsp;"}


def dictionaries() -> dict[str, dict[str, str]]:
    src = (STATIC / "i18n.js").read_text(encoding="utf-8")
    out = {}
    for lang in ("fr", "darija"):
        body = re.search(lang + r": \{(.*?)\n  \},", src, re.S).group(1)
        out[lang] = dict(re.findall(r'"((?:[^"\\]|\\.)*)":\s*"((?:[^"\\]|\\.)*)"', body))
    return out


def ui_strings() -> set[str]:
    s = (STATIC / "app.js").read_text(encoding="utf-8")
    found = set()
    for m in re.finditer(r">([^<>`${}]*[A-Za-z][^<>`${}]*)<", s):
        t = m.group(1).strip()
        if len(t) > 1 and re.search(r"[A-Za-z]{2}", t):
            found.add(t)
    for m in re.finditer(r"(?:btn|pill|toast|heading|empty)\(\s*'((?:[^'\\]|\\.)*)'(?:\s*,\s*'((?:[^'\\]|\\.)*)')?(?:\s*,\s*'((?:[^'\\]|\\.)*)')?", s):
        for g in m.groups():
            if g and re.search(r"[A-Za-z]{2}", g) and not re.fullmatch(r"[a-z0-9:_ -]+", g):
                found.add(g)
    for m in re.finditer(r"(?:placeholder|aria-label|title)=\"([^\"$]+)\"", s):
        found.add(m.group(1))
    return {x for x in found if x not in IGNORE and not re.search(r"[();=&]|\.join|esc\(", x)}


def test_every_language_has_every_key():
    d = dictionaries()
    assert d["fr"] and set(d["fr"]) == set(d["darija"]), set(d["fr"]) ^ set(d["darija"])
    assert all(v.strip() for lang in d.values() for v in lang.values())


def test_every_ui_string_is_translated():
    d = dictionaries()
    missing = sorted(s for s in ui_strings() if s not in d["fr"])
    assert not missing, "untranslated UI strings: " + json.dumps(missing, ensure_ascii=False)


def test_no_glued_keywords_in_app_js():
    """Bug: 'renderPage();elseupdateTimer(a)' threw on every poll during a check-in -> red 'Connection interrupted'."""
    src = (STATIC / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"[;}]\s*else[a-zA-Z_$][\w$]*\(", src)
