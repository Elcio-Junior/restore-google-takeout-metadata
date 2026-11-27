"""Paths and constants shared by the whole application."""

from __future__ import annotations

import os
from pathlib import Path

# Folder that holds the launcher script, ExifTool and the generated files (logs, progress...)
APP_DIR = Path(__file__).resolve().parent.parent

LOG_DIR = APP_DIR / "logs"
PROGRESS_FILE = APP_DIR / "takeout_progress.json"
SETTINGS_FILE = APP_DIR / "takeout_settings.json"
# Files written by older versions; still read so previous progress is not lost
LEGACY_PROGRESS_FILE = APP_DIR / "progresso_takeout.json"
LEGACY_SETTINGS_FILE = APP_DIR / "config_takeout.json"

DEFAULT_TAKEOUT_DIR = Path.home() / "Videos" / "Google Fotos" / "Takeout"

# Parallel processes: at most the number of CPU threads (capped at 16, more does not help);
# the default leaves 2 threads free for the interface and the rest of the system.
CPU_THREADS = os.cpu_count() or 4
MAX_WORKERS = max(1, min(CPU_THREADS, 16))
DEFAULT_WORKERS = max(1, min(MAX_WORKERS, CPU_THREADS - 2))

PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".webp", ".tif", ".tiff", ".dng"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".3gp"}
DATE_ONLY_EXTS = {".avi", ".mkv", ".wmv", ".mpg", ".mpeg", ".bmp"}  # ExifTool cannot write these
MEDIA_EXTS = PHOTO_EXTS | VIDEO_EXTS | DATE_ONLY_EXTS

SUPPLEMENTAL_SUFFIX = "supplemental-metadata"
EDITED_SUFFIXES = ("-editado", "-editada", "-edited")
