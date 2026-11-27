"""Project checks used by CI (standard library only, no GUI, no ExifTool needed).

Run from the repository root:  python tools/check_project.py
"""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    print(("  ok    " if condition else "  FAIL  ") + message)
    if not condition:
        failures.append(message)


def check_core_imports() -> None:
    print("Core modules import without tkinter")
    for name in ("config", "models", "i18n", "exiftool", "matching", "metadata", "settings", "processor"):
        importlib.import_module(f"takeout_restore.{name}")
    check("tkinter" not in sys.modules, "no core module imports tkinter")


def check_locales() -> None:
    print("Translations")
    locales_dir = ROOT / "takeout_restore" / "locales"
    locales = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in locales_dir.glob("*.json")}
    reference = locales["en"]
    placeholders = lambda text: set(re.findall(r"\{(\w+)", text))  # noqa: E731

    for code, texts in locales.items():
        if code == "en":
            continue
        check(set(texts) == set(reference), f"{code}.json has the same keys as en.json"
              + (f" (diff: {sorted(set(texts) ^ set(reference))})" if set(texts) != set(reference) else ""))
        wrong = [k for k in reference if k in texts and placeholders(texts[k]) != placeholders(reference[k])]
        check(not wrong, f"{code}.json has the same {{placeholders}} as en.json" + (f" ({wrong})" if wrong else ""))

    source = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "takeout_restore").rglob("*.py"))
    used = set(re.findall(r"""\bt\(\s*["']([a-z_]+)["']\s*[,)]""", source))
    used |= set(re.findall(r"""_tr\(.*?\),\s*["']([a-z_]+)["']\s*[,)]""", source))
    dynamic = {"status_" + s for s in ("pending", "processing", "done", "done_with_errors", "interrupted")}
    dynamic |= {"result_" + r for r in ("updated", "already_had", "date_only", "no_data", "error")}
    dynamic |= {"col_" + c for c in ("folder", "total", "missing_json", "updated", "already_had",
                                     "other", "error", "status")}
    missing = sorted((used | dynamic) - set(reference))
    check(not missing, "every key used in the code exists" + (f" (missing: {missing})" if missing else ""))


def check_matching() -> None:
    print("Photo <-> .json matching")
    from takeout_restore.matching import find_json, json_key

    json_files = [
        "IMG_0001.jpg.supplemental-metadata.json",
        "IMG_0002.jpg.supp.json",                              # truncated suffix
        "IMG_0003.jpg.supplemental-metadata(1).json",          # numbered duplicate
        "look !!.jpg.supplemental-metadata(1).json",
        "Foto de família.jpg.supplemental-metadata.json",
        "IMG_4000.HEIC.supplemental-metadata.json",            # Live Photo
        "A very long file name that Google cut off.json",      # truncated name
    ]
    jsons = {json_key(name): name for name in json_files}
    cases = {
        "IMG_0001.jpg": "IMG_0001.jpg.supplemental-metadata.json",
        "IMG_0002.jpg": "IMG_0002.jpg.supp.json",
        "IMG_0003(1).jpg": "IMG_0003.jpg.supplemental-metadata(1).json",
        "look !!-editada(1).jpg": "look !!.jpg.supplemental-metadata(1).json",
        "Foto de família-editada.jpg": "Foto de família.jpg.supplemental-metadata.json",
        "Foto de família-edited.jpg": "Foto de família.jpg.supplemental-metadata.json",
        "IMG_4000.MOV": "IMG_4000.HEIC.supplemental-metadata.json",
        "A very long file name that Google cut off before the end.jpg":
            "A very long file name that Google cut off.json",
        "unknown.jpg": None,
    }
    for media, expected in cases.items():
        found = find_json(media, jsons)
        check(found == expected, f"{media!r} -> {found!r}")


def check_metadata() -> None:
    print("ExifTool arguments")
    from takeout_restore.metadata import build_args, classify

    args = build_args("old.jpg", -50000000, {"latitude": -23.5, "longitude": -46.6}, "")
    check(any(a.startswith("-DateTimeOriginal=1968:") for a in args), "photo from 1968 gets a 1968 date")
    check("-GPSLatitude*=-23.5" in args, "GPS is written")
    check(build_args("x.jpg", None, {"latitude": 0, "longitude": 0}, "") == [], "nothing to write -> []")
    check(build_args("x.avi", 1, {}, "") == [], "AVI is not written by ExifTool")
    video = build_args("v.mp4", 1650000000, {}, "")
    check("-QuickTime:CreateDate=2022:04:15 05:20:00" in video, "video date is written in UTC")
    check(classify("    1 image files updated")[0] == "updated", "classify: updated")
    check(classify("    1 image files unchanged")[0] == "already_had", "classify: unchanged")
    check(classify("Error: Not a valid JPEG")[0] == "error", "classify: error")


def check_legacy_progress() -> None:
    print("Saved progress from older versions")
    from takeout_restore.settings import saved_status

    check(saved_status({"status": "Concluída (2026-11-27 01:43)"}) == "done", "Portuguese text 'Concluída'")
    check(saved_status({"status": "Concluída com erros"}) == "done_with_errors", "'Concluída com erros'")
    check(saved_status({"status": "concluida_erros"}) == "done_with_errors", "code 'concluida_erros'")
    check(saved_status({"status": "done"}) == "done", "current code 'done'")
    check(saved_status({"status": "Interrompida"}) is None, "interrupted folders are not done")

    import json
    import tempfile
    from takeout_restore import config
    from takeout_restore.settings import load_progress

    with tempfile.TemporaryDirectory() as tmp:
        legacy = Path(tmp) / "progresso_takeout.json"
        root = str(Path(tmp) / "photos")
        legacy.write_text(json.dumps({__import__("os").path.normcase(root): {"(pasta principal)": {
            "status": "Concluída", "cont": {"atualizado": 2, "erro": 1}, "data": "2026-11-27 01:43"}}}),
            encoding="utf-8")
        saved = (config.PROGRESS_FILE, config.LEGACY_PROGRESS_FILE)
        config.PROGRESS_FILE, config.LEGACY_PROGRESS_FILE = Path(tmp) / "none.json", legacy
        try:
            record = load_progress(root).get(".", {})
        finally:
            config.PROGRESS_FILE, config.LEGACY_PROGRESS_FILE = saved
    check(record.get("counts") == {"updated": 2, "error": 1}, f"legacy counts are converted ({record.get('counts')})")
    check(record.get("date") == "2026-11-27 01:43", "legacy date is kept")


if __name__ == "__main__":
    for step in (check_core_imports, check_locales, check_matching, check_metadata, check_legacy_progress):
        step()
    print()
    if failures:
        print(f"{len(failures)} check(s) failed.")
        sys.exit(1)
    print("All checks passed.")
