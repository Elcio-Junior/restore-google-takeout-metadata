"""Background processing of folders, independent of the interface.

The :class:`Processor` runs in its own thread and reports everything through a queue of
messages (tuples), so any interface can follow it:

* ``("log", text, tag)``
* ``("folder_start", index, position, folder_count)``
* ``("progress", index, done, total, done_all, total_all, files_per_second, seconds_left)``
* ``("folder_end", index)``
* ``("finished", interrupted, seconds)``
* ``("fatal", traceback_text)``
"""

from __future__ import annotations

import os
import queue
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from .exiftool import ExifToolPool
from .i18n import folder_label, t
from .metadata import process_file
from .models import CANCELLED, DONE, DONE_WITH_ERRORS, ERROR, INTERRUPTED, PROCESSING, FolderJob, empty_counts
from .settings import RunLog, save_progress

MAX_ERRORS_ON_SCREEN = 20


class Processor:
    """Processes some folders with a pool of ExifTool processes.

    It can be paused (files already being written always finish, no new file starts)
    and stopped (pending files are cancelled; the current folder is marked as interrupted).
    """

    def __init__(self, folders: list[FolderJob], indices: list[int], root: str,
                 exiftool_path: str, workers: int, delete_json: bool,
                 log: RunLog, messages: queue.Queue):
        self.folders = folders
        self.indices = indices
        self.root = root
        self.exiftool_path = exiftool_path
        self.workers = workers
        self.delete_json = delete_json
        self.log = log
        self.messages = messages

        self._stop = threading.Event()
        self._running = threading.Event()  # cleared = paused
        self._running.set()
        self._active_lock = threading.Lock()
        self._active = 0

    # ---------------- control ----------------

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()

    def stop(self) -> None:
        self._stop.set()
        self._running.set()  # wakes up tasks waiting on the pause, so they can end

    @property
    def active_files(self) -> int:
        """Files being written right now."""
        with self._active_lock:
            return self._active

    # ---------------- work ----------------

    def _task(self, media: str, json_path: str, pool: ExifToolPool) -> tuple[str, str]:
        """One file. Waits while paused; a file that has started always finishes."""
        self._running.wait()
        if self._stop.is_set():
            return CANCELLED, ""
        with self._active_lock:
            self._active += 1
        try:
            return process_file(media, json_path, pool)
        finally:
            with self._active_lock:
                self._active -= 1

    def _run(self) -> None:
        send = self.messages.put
        pool = ExifToolPool(self.exiftool_path, self.workers)
        total_all = sum(len(self.folders[i].tasks) for i in self.indices)
        self._done_all = 0
        self._started = time.time()
        interrupted = False

        try:
            with ThreadPoolExecutor(max_workers=self.workers) as executor:
                for position, index in enumerate(self.indices, 1):
                    if self._stop.is_set():
                        interrupted = True
                        break
                    if not self._process_folder(executor, pool, index, position, total_all):
                        interrupted = True
        except Exception:
            send(("fatal", traceback.format_exc()))
        finally:
            pool.close()
            send(("finished", interrupted, time.time() - self._started))

    def _process_folder(self, executor: ThreadPoolExecutor, pool: ExifToolPool,
                        index: int, position: int, total_all: int) -> bool:
        """Processes one folder. Returns False if it was interrupted."""
        send = self.messages.put
        job = self.folders[index]
        job.counts = empty_counts()
        job.status, job.status_info = PROCESSING, ""
        n_tasks = len(job.tasks)
        send(("folder_start", index, position, len(self.indices)))
        send(("log", t("folder_start", pos=position, total=len(self.indices),
                       folder=folder_label(job.rel), n=n_tasks), "title"))

        started = time.time()
        last_update = 0.0
        errors_on_screen = 0
        failed_media: set[str] = set()
        cancelled = False

        futures = {executor.submit(self._task, m, j, pool): (m, j) for m, j in job.tasks}
        for future in as_completed(futures):
            if self._stop.is_set() and not cancelled:
                cancelled = True
                for f in futures:
                    f.cancel()
            if future.cancelled():
                continue
            media, _ = futures[future]
            try:
                result, detail = future.result()
            except Exception as e:
                result, detail = ERROR, f"{type(e).__name__}: {e}"
            if result == CANCELLED:
                continue

            job.counts[result] += 1
            self._done_all += 1
            self.log.write(f"{t('result_' + result):<12} {os.path.relpath(media, self.root)}"
                           + (f"  ->  {detail}" if detail else ""))

            if result == ERROR:
                failed_media.add(media)
                errors_on_screen += 1
                if errors_on_screen <= MAX_ERRORS_ON_SCREEN:
                    send(("log", t("file_error", name=os.path.basename(media), detail=detail), "error"))
                elif errors_on_screen == MAX_ERRORS_ON_SCREEN + 1:
                    send(("log", t("more_errors"), "error"))

            now = time.time()
            if now - last_update > 0.2:
                last_update = now
                rate = self._done_all / max(now - self._started, 0.001)
                left = (total_all - self._done_all) / max(rate, 0.001)
                send(("progress", index, sum(job.counts.values()), n_tasks,
                      self._done_all, total_all, rate, left))

        done = sum(job.counts.values())
        counts = job.counts
        finished = not (cancelled and done < n_tasks)

        if finished:
            job.status = DONE_WITH_ERRORS if counts[ERROR] else DONE
            job.status_info = ""
            save_progress(self.root, job.rel, job.status, counts)
            if self.delete_json:
                send(("log", t("json_deleted", n=self._delete_json_files(job, failed_media)), "info"))
        else:
            job.status, job.status_info = INTERRUPTED, f"{done}/{n_tasks}"

        send(("progress", index, done, n_tasks, self._done_all, total_all, 0, 0))
        send(("folder_end", index))
        send(("log", t("folder_summary", icon="⚠" if counts[ERROR] else "✔", folder=folder_label(job.rel),
                       done=done, time=format_duration(time.time() - started), **counts),
              "error" if counts[ERROR] else "ok"))
        if job.missing_json:
            send(("log", t("missing_json_unchanged", n=len(job.missing_json)), "warning"))
        return finished

    @staticmethod
    def _delete_json_files(job: FolderJob, failed_media: set[str]) -> int:
        """Deletes the folder's .json files, except those used by a file that failed.
        One .json can serve several files (Live Photo, edited photo)."""
        keep = {j for m, j in job.tasks if m in failed_media}
        deleted = 0
        for json_path in {j for _, j in job.tasks} - keep:
            try:
                os.remove(json_path)
                deleted += 1
            except OSError:
                pass
        return deleted


def format_duration(seconds: float) -> str:
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}h {m:02d}min" if h else f"{m}min {s:02d}s"
