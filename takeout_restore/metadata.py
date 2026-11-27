"""Writes the metadata of one Takeout ``.json`` into its media file."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

from . import config
from .exiftool import ExifToolPool
from .i18n import t
from .models import ALREADY_HAD, DATE_ONLY, ERROR, NO_DATA, UPDATED

EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)

# "Not a valid JPEG (looks more like a RIFF)": file with the wrong extension
WRONG_EXTENSION_RE = re.compile(r"Not a valid \w+ \(looks more like an? \w+\)")


def utc_datetime(ts: int) -> datetime:
    """Counts from 1970 instead of using fromtimestamp(), which fails on Windows before 1970."""
    return EPOCH_UTC + timedelta(seconds=ts)


def local_datetime(ts: int) -> datetime:
    """Date in the computer's local time. Before 1970 Windows does not know the time zone
    of that era, so the current offset is used."""
    try:
        return datetime.fromtimestamp(ts)
    except (OSError, OverflowError, ValueError):
        return (utc_datetime(ts) + datetime.now().astimezone().utcoffset()).replace(tzinfo=None)


def set_file_time(path: str, ts: int) -> bool:
    """File modification date (OneDrive uses it when the photo has no date)."""
    try:
        os.utime(path, (ts, ts))
        return True
    except (OSError, OverflowError, ValueError):
        return False


def build_args(media_path: str, ts: int | None, geo: dict, description: str) -> list[str]:
    """ExifTool arguments for this file, or [] when ExifTool cannot (or need not) write it."""
    lat = geo.get("latitude") or 0
    lon = geo.get("longitude") or 0
    alt = geo.get("altitude") or 0
    has_gps = bool(lat or lon)  # Takeout uses 0,0 when there is no location
    ext = os.path.splitext(media_path)[1].lower()

    if ext in config.PHOTO_EXTS:
        # -wm cg: only fills in what is missing; a photo that already has everything is not rewritten
        args = []
        if ts:
            date = local_datetime(ts).strftime("%Y:%m:%d %H:%M:%S")  # computer's local time
            args += [f"-DateTimeOriginal={date}", f"-CreateDate={date}"]
        if has_gps:
            args += [f"-GPSLatitude*={lat}", f"-GPSLongitude*={lon}"]
            if alt:
                args += [f"-GPSAltitude*={alt}"]
        if description:
            args += [f"-ImageDescription={description}"]
        return ["-overwrite_original", "-m", "-wm", "cg"] + args if args else []

    if ext in config.VIDEO_EXTS:
        # Only writes when the video has no date (or a zeroed one, common in WhatsApp videos)
        args = []
        if ts:
            date = utc_datetime(ts).strftime("%Y:%m:%d %H:%M:%S")  # videos use UTC
            for tag in ("CreateDate", "ModifyDate", "TrackCreateDate", "MediaCreateDate"):
                args.append(f"-QuickTime:{tag}={date}")
        if has_gps:
            args.append(f"-Keys:GPSCoordinates={lat}, {lon}, {alt}")
        if not args:
            return []
        return ["-overwrite_original", "-m",
                "-if", "not $QuickTime:CreateDate or $QuickTime:CreateDate lt '1971'"] + args

    return []  # formats ExifTool cannot write


def classify(output: str) -> tuple[str, str]:
    """(result, detail) from ExifTool's output."""
    for line in output.splitlines():
        if "Error" in line:
            return ERROR, line.strip()
    m = re.search(r"(\d+) image files updated", output)
    if m and int(m.group(1)) > 0:
        return UPDATED, ""
    if "unchanged" in output or "failed condition" in output:
        return ALREADY_HAD, ""
    return ERROR, output.strip() or t("detail_empty_response")


def fix_extension(media_path: str, pool: ExifToolPool) -> str | None:
    """Renames the file to the extension of its real type. Returns the new path or None."""
    real_ext = pool.run(["-s3", "-FileTypeExtension", media_path]).strip().lower()
    if not re.fullmatch(r"[a-z0-9]{2,5}", real_ext):
        return None
    base, ext = os.path.splitext(media_path)
    if ext.lower().lstrip(".") == real_ext:
        return None
    new_path = f"{base}.{real_ext}"
    n = 1
    while os.path.exists(new_path):  # never overwrites another file with the same name
        new_path = f"{base}_{n}.{real_ext}"
        n += 1
    os.rename(media_path, new_path)
    return new_path


def process_file(media_path: str, json_path: str, pool: ExifToolPool) -> tuple[str, str]:
    """Restores the metadata of one file. Returns (result, detail)."""
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    ts = (data.get("photoTakenTime") or {}).get("timestamp")
    ts = int(ts) if ts else None
    geo = data.get("geoData") or {}
    description = " ".join((data.get("description") or "").split())  # no line breaks

    renamed = ""
    for attempt in range(2):
        args = build_args(media_path, ts, geo, description)

        if not args:
            if ts and set_file_time(media_path, ts):
                return DATE_ONLY, renamed
            if ts:
                return ERROR, (renamed + "  " if renamed else "") + t("detail_file_date_failed")
            return NO_DATA, t("detail_no_data")

        result, detail = classify(pool.run(args + [media_path]))

        if result == ERROR and attempt == 0 and WRONG_EXTENSION_RE.search(detail):
            new_path = fix_extension(media_path, pool)
            if new_path:
                renamed = t("detail_extension_fixed", old=os.path.basename(media_path),
                            new=os.path.basename(new_path))
                media_path = new_path
                continue
        break

    if ts:
        set_file_time(media_path, ts)

    if renamed:
        detail = f"{renamed}  ({detail})" if detail else renamed
    return result, detail
