"""Studio 翻訳 JSON の文字化けを止める門 / Reject corruption in Studio translation JSON."""

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "studio_assets"
_BAD_SYMBOLS = "·→✓—…✕⚠"
_ASCII_ONLY = re.compile(r"^[\x00-\x7f]*$")
_ALLOWED_QUESTION_KEYS = frozenset({
    "did you mean %s?",
    "The content is a %s but it sits in %s/. Move it to %s/?",
    "The project has no %s/ folder yet. Create it?",
    "Where should the new project go?",
    "Run this Python program?",
    "The Python program %s has unsaved changes. Save them?",
    "Discard them?",
    "Save the pipeline before closing?",
    "Close without saving them?",
    "Discard changes?",
    "Reset all %d changed shortcuts to the preset? This cannot be undone.",
    "Switch to %s? Your own changes are kept.",
    "Replace your %d changed shortcuts with the %d in the file?",
    "The saved shortcuts are from a newer Studio and are not used here. If you change them now, "
    "this version saves its own shortcuts and moves the newer settings to keymap/user.backup "
    "(the newer Studio does not read them from there). Continue?",
    "Go back to the previous shortcuts (%d changed)? Your current ones (%d changed) take their place, "
    "so this button can bring them back.",
})


def _problems(value, source_key=None, path="root", is_key=False):
    """Collect suspicious strings / 怪しい文字列を収集する。"""
    if isinstance(value, dict):
        out = []
        for key, child in value.items():
            out.extend(_problems(key, source_key, path + ".<key>", True))
            child_source = key if key in _ALLOWED_QUESTION_KEYS else source_key
            out.extend(_problems(child, child_source, path + "." + str(key), False))
        return out
    if isinstance(value, list):
        out = []
        for i, child in enumerate(value):
            out.extend(_problems(child, source_key, "%s[%d]" % (path, i), False))
        return out
    if (not isinstance(value, str) or value in _ALLOWED_QUESTION_KEYS
            or source_key in _ALLOWED_QUESTION_KEYS):
        return []
    if "\ufffd" in value or re.search(r"\?{2,}", value):
        return [(path, value)]
    if not is_key and "?" in value and _ASCII_ONLY.fullmatch(value):
        return [(path, value)]
    if (not is_key and "?" in value and "?" not in (source_key or "")
            and any(symbol in (source_key or "") for symbol in _BAD_SYMBOLS)):
        return [(path, value)]
    return []


def test_all_studio_translation_json_has_no_replacement_or_corrupted_question_marks():
    """Scan all translation strings / 全翻訳文字列を走査し、文字化けを拒否する。"""
    files = sorted(ASSETS.rglob("*.json"))
    assert len(files) == 7
    scanned = 0
    problems = []
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))

        def count_strings(value):
            nonlocal scanned
            if isinstance(value, str):
                scanned += 1
            elif isinstance(value, dict):
                for key, child in value.items():
                    count_strings(key)
                    count_strings(child)
            elif isinstance(value, list):
                for child in value:
                    count_strings(child)

        count_strings(data)
        problems.extend((str(path.relative_to(ROOT)), item)
                        for item in _problems(data))
    assert scanned >= 18982, scanned
    assert len(_ALLOWED_QUESTION_KEYS) == 15
    assert not problems, problems[:10]


def test_corruption_gate_rejects_a_mutated_translation():
    """A ``??`` mutation must fail closed / 人為的な文字化けを拒否する。"""
    assert _problems({"source": {"ja": "broken??"}})
