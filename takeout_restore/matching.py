"""Links every photo/video to its Takeout ``.json`` file."""

from __future__ import annotations

import os
import re

from . import config
from .models import FolderJob


def json_key(json_name: str) -> str:
    """Name of the media file a ``.json`` refers to (lowercase)."""
    rest = json_name[:-5]  # drop ".json"

    number = None
    m = re.search(r"\((\d+)\)$", rest)
    if m:
        number = m.group(1)
        rest = rest[: m.start()]

    # Drop ".supplemental-metadata", also when Takeout truncated it (".supp", ".s"...)
    if "." in rest:
        base, last = rest.rsplit(".", 1)
        if config.SUPPLEMENTAL_SUFFIX.startswith(last.lower()):
            rest = base

    # "IMG.jpg(1).json" belongs to "IMG(1).jpg"
    if number:
        base, ext = os.path.splitext(rest)
        rest = f"{base}({number}){ext}"

    return rest.lower()


def find_json(media_name: str, jsons: dict[str, str]) -> str | None:
    """The ``.json`` file name for ``media_name``, given ``{json_key: json file name}``."""
    name = media_name.lower()
    if name in jsons:
        return jsons[name]

    base, ext = os.path.splitext(name)

    # Edited photo uses the original's .json ("photo-edited.jpg" and also "photo-edited(1).jpg")
    m = re.search(r"\(\d+\)$", base)
    number = m.group(0) if m else ""
    without_number = base[: m.start()] if m else base
    for suffix in config.EDITED_SUFFIXES:
        if without_number.endswith(suffix):
            original = without_number[: -len(suffix)]
            for candidate in (original + number + ext, original + ext):
                if candidate in jsons:
                    return jsons[candidate]

    # Name truncated by Takeout: the .json has only the beginning of the name
    best = None
    for key, json_name in jsons.items():
        if len(key) >= 30 and name.startswith(key):
            if best is None or len(key) > len(best[0]):
                best = (key, json_name)
    if best:
        return best[1]

    # iPhone Live Photo: the .MOV video uses the .json of the photo with the same name
    for key, json_name in jsons.items():
        if os.path.splitext(key)[0] == base:
            return json_name

    return None


def scan(root: str) -> list[FolderJob]:
    """Every folder under ``root`` that has photos/videos, with its tasks."""
    folders = []
    for current, subdirs, files in os.walk(root):
        subdirs.sort(key=str.lower)
        jsons: dict[str, str] = {}
        media = []
        for name in files:
            if name.lower().endswith(".json"):
                jsons.setdefault(json_key(name), name)
            elif os.path.splitext(name)[1].lower() in config.MEDIA_EXTS:
                media.append(name)
        if not media:
            continue

        tasks, missing = [], []
        for name in sorted(media, key=str.lower):
            json_name = find_json(name, jsons)
            if json_name:
                tasks.append((os.path.join(current, name), os.path.join(current, json_name)))
            else:
                missing.append(os.path.join(current, name))

        folders.append(FolderJob(
            rel=os.path.relpath(current, root),
            path=current,
            total=len(media),
            tasks=tasks,
            missing_json=missing,
        ))
    return folders
