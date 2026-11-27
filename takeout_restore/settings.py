"""Files the app keeps between runs: log, saved progress and user settings."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime

from . import config
from .models import DONE, DONE_WITH_ERRORS, MAIN_FOLDER, RESULTS

# Result names used in the progress file by older versions
LEGACY_COUNT_KEYS = {"atualizado": "updated", "ja_tinha": "already_had", "so_data": "date_only",
                     "sem_dados": "no_data", "erro": "error"}


class RunLog:
    """One log file per run, safe to write from several threads."""

    def __init__(self):
        os.makedirs(config.LOG_DIR, exist_ok=True)
        self.path = str(config.LOG_DIR / f"takeout_{datetime.now():%Y-%m-%d_%H-%M-%S}.log")
        self.file = open(self.path, "a", encoding="utf-8")
        self.lock = threading.Lock()

    def write(self, text: str) -> None:
        with self.lock:
            if self.file.closed:  # forced close while a thread is still writing
                return
            self.file.write(f"[{datetime.now():%H:%M:%S}] {text}\n")
            self.file.flush()

    def close(self) -> None:
        with self.lock:
            self.file.close()


def _read_json(path) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


# ---------------- settings ----------------

def load_settings() -> dict:
    settings = _read_json(config.SETTINGS_FILE)
    if not settings:  # older versions used another file and Portuguese keys
        legacy = _read_json(config.LEGACY_SETTINGS_FILE)
        if "idioma" in legacy:
            settings["language"] = legacy["idioma"]
    return settings


def save_settings(**values) -> None:
    settings = load_settings()
    settings.update(values)
    try:
        with open(config.SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


# ---------------- progress ----------------

def saved_status(record: dict | None) -> str | None:
    """Status code of a saved folder, also accepting the formats of older versions."""
    status = (record or {}).get("status", "")
    if status in (DONE, DONE_WITH_ERRORS):
        return status
    if status == "concluida_erros" or status.startswith("Concluída com erros"):
        return DONE_WITH_ERRORS
    if status == "concluida" or status.startswith("Concluída"):
        return DONE
    return None


def load_progress(root: str) -> dict[str, dict]:
    """Saved progress of ``root``: {relative folder: {"status", "counts", "date"}}."""
    key = os.path.normcase(root)
    progress = dict(_read_json(config.LEGACY_PROGRESS_FILE).get(key, {}))
    progress.update(_read_json(config.PROGRESS_FILE).get(key, {}))
    if MAIN_FOLDER not in progress and "(pasta principal)" in progress:  # older name of the root
        progress[MAIN_FOLDER] = progress["(pasta principal)"]
    for record in progress.values():  # older key names
        if "cont" in record and "counts" not in record:
            record["counts"] = {LEGACY_COUNT_KEYS.get(k, k): v for k, v in record["cont"].items()}
        if "data" in record and "date" not in record:
            record["date"] = record["data"]
        record["counts"] = {k: v for k, v in record.get("counts", {}).items() if k in RESULTS}
    return progress


def save_progress(root: str, rel: str, status: str, counts: dict[str, int]) -> None:
    everything = _read_json(config.PROGRESS_FILE)
    everything.setdefault(os.path.normcase(root), {})[rel] = {
        "status": status, "counts": counts, "date": f"{datetime.now():%Y-%m-%d %H:%M}",
    }
    with open(config.PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(everything, f, ensure_ascii=False, indent=1)
