"""Interface translations, loaded from ``locales/<code>.json``.

To add a language, copy ``locales/en.json`` to ``locales/<code>.json``, translate the
values (keep the ``{placeholders}``) and set ``language_name``.
"""

from __future__ import annotations

import json
import locale
from pathlib import Path

from .models import MAIN_FOLDER

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
FALLBACK = "en"


def _load_locales() -> dict[str, dict[str, str]]:
    texts = {}
    for path in sorted(LOCALES_DIR.glob("*.json")):
        with open(path, encoding="utf-8") as f:
            texts[path.stem] = json.load(f)
    return texts


_TEXTS = _load_locales()
_current = FALLBACK


def available() -> dict[str, str]:
    """Language code -> language name, for every locale file."""
    return {code: texts.get("language_name", code) for code, texts in _TEXTS.items()}


def detect_language() -> str:
    """Language of the operating system, if there is a locale for it; otherwise English."""
    name = ""
    try:
        import ctypes
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        name = locale.windows_locale.get(langid, "")
    except Exception:
        pass
    if not name:
        try:
            name = locale.getlocale()[0] or ""
        except Exception:
            name = ""
    code = name[:2].lower()
    if code not in _TEXTS and "portug" in name.lower():  # e.g. "Portuguese_Brazil"
        code = "pt"
    return code if code in _TEXTS else FALLBACK


def set_language(code: str) -> None:
    global _current
    _current = code if code in _TEXTS else FALLBACK


def get_language() -> str:
    return _current


def t(key: str, **values) -> str:
    """Text for ``key`` in the current language (falls back to English)."""
    text = _TEXTS.get(_current, {}).get(key) or _TEXTS[FALLBACK][key]
    return text.format(**values) if values else text


def folder_label(rel: str) -> str:
    """Display name of a folder (the root folder gets a translated name)."""
    return t("main_folder") if rel == MAIN_FOLDER else rel
