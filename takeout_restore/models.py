"""Data structures and status codes."""

from __future__ import annotations

from dataclasses import dataclass, field

# Result of processing one file
UPDATED = "updated"
ALREADY_HAD = "already_had"
DATE_ONLY = "date_only"
NO_DATA = "no_data"
ERROR = "error"
RESULTS = (UPDATED, ALREADY_HAD, DATE_ONLY, NO_DATA, ERROR)
CANCELLED = "cancelled"  # internal: the file was never started

# Status of a folder
PENDING = "pending"
PROCESSING = "processing"
DONE = "done"
DONE_WITH_ERRORS = "done_with_errors"
INTERRUPTED = "interrupted"
DONE_STATUSES = (DONE, DONE_WITH_ERRORS)

MAIN_FOLDER = "."  # relative path of the root folder


def empty_counts() -> dict[str, int]:
    return {result: 0 for result in RESULTS}


@dataclass
class FolderJob:
    """A folder with media files and the work found for it during analysis."""

    rel: str                            # path relative to the analyzed root ("." = root)
    path: str
    total: int                          # media files in the folder
    tasks: list[tuple[str, str]]        # (media path, json path)
    missing_json: list[str]             # media paths without a matching .json
    counts: dict[str, int] = field(default_factory=empty_counts)
    status: str = PENDING
    status_info: str = ""               # extra text shown next to the status (date, "6/300"...)

    @property
    def is_done(self) -> bool:
        return self.status in DONE_STATUSES
