"""Long-running ExifTool processes (``-stay_open``) shared between worker threads."""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import threading

from . import config
from .i18n import t


def find_exiftool() -> str | None:
    """ExifTool next to the app (Windows package) or on the PATH."""
    for name in ("exiftool.exe", "exiftool"):
        path = os.path.join(config.APP_DIR, name)
        if os.path.isfile(path):
            return path
    return shutil.which("exiftool")


class ExifTool:
    """Keeps one ExifTool process open and sends commands to it."""

    def __init__(self, path: str):
        self.proc = subprocess.Popen(
            [path, "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.counter = 0

    def execute(self, args: list[str]) -> str:
        """Runs one command and returns everything ExifTool printed."""
        self.counter += 1
        ready = f"{{ready{self.counter}}}"
        lines = ["-charset", "filename=utf8"] + args + [f"-execute{self.counter}"]
        self.proc.stdin.write("\n".join(lines) + "\n")
        self.proc.stdin.flush()
        output = []
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(t("detail_exiftool_closed"))
            line = line.rstrip("\r\n")
            if line == ready:
                return "\n".join(output)
            output.append(line)

    def close(self) -> None:
        try:
            self.proc.stdin.write("-stay_open\nFalse\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=10)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


class ExifToolPool:
    """Up to ``size`` ExifTool processes, created on demand and shared between threads."""

    def __init__(self, path: str, size: int):
        self.path = path
        self.size = size
        self.free: queue.Queue[ExifTool] = queue.Queue()
        self.all: list[ExifTool] = []
        self.lock = threading.Lock()

    def acquire(self) -> ExifTool:
        try:
            return self.free.get_nowait()
        except queue.Empty:
            pass
        with self.lock:
            if len(self.all) < self.size:
                et = ExifTool(self.path)
                self.all.append(et)
                return et
        return self.free.get()

    def release(self, et: ExifTool) -> None:
        self.free.put(et)

    def discard(self, et: ExifTool) -> None:
        """Closes a process that failed, so a fresh one is created next time."""
        with self.lock:
            if et in self.all:
                self.all.remove(et)
        et.close()

    def close(self) -> None:
        with self.lock:
            for et in self.all:
                et.close()
            self.all = []

    def run(self, args: list[str]) -> str:
        """Runs a command on any free process."""
        et = self.acquire()
        try:
            output = et.execute(args)
        except Exception:
            self.discard(et)
            raise
        self.release(et)
        return output
