"""Main window."""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
import tkinter as tk
import traceback
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from .. import config, i18n
from ..exiftool import find_exiftool
from ..i18n import folder_label, t
from ..matching import scan
from ..models import DONE_WITH_ERRORS, ERROR, MAIN_FOLDER, PROCESSING, FolderJob
from ..processor import Processor, format_duration
from ..settings import RunLog, load_progress, load_settings, save_settings, saved_status
from .close_dialog import CLOSE_NOW, CONTINUE, WAIT_THEN_CLOSE, ask_close

COLUMNS = ("total", "missing_json", "updated", "already_had", "other", "error", "status")
POLL_MS = 100

GREEN, RED, AMBER, GRAY, HIGHLIGHT = "#1a7f37", "#cf222e", "#9a6700", "#444444", "#fff4c2"


def status_label(job: FolderJob) -> str:
    text = t("status_" + job.status)
    return f"{text} ({job.status_info})" if job.status_info else text


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("1150x760")
        self.minsize(900, 600)

        self.messages: queue.Queue = queue.Queue()
        self.processor: Processor | None = None
        self.busy = False
        self.close_when_done = False
        self.folders: list[FolderJob] = []
        self.analyzed_root: str | None = None
        self.last_progress: tuple | None = None  # to redraw the progress texts when the language changes
        self.log_file = RunLog()

        self.var_root = tk.StringVar(value=str(config.DEFAULT_TAKEOUT_DIR))
        self.var_workers = tk.IntVar(value=config.DEFAULT_WORKERS)
        self.var_delete_json = tk.BooleanVar(value=False)
        self.languages = i18n.available()
        self.var_language = tk.StringVar(value=self.languages[i18n.get_language()])

        self.translatable: list[tuple[tk.Widget, str, dict]] = []
        self._build()
        self._apply_language()
        self._poll_id = self.after(POLL_MS, self._poll_messages)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.log(t("log_saved_to", path=self.log_file.path), "info")

    # ---------------- layout ----------------

    def _tr(self, widget, key: str, **values):
        """Registers a widget whose text follows the interface language."""
        self.translatable.append((widget, key, values))
        return widget

    def _build(self) -> None:
        pad = {"padx": 6, "pady": 4}

        top = ttk.Frame(self)
        top.pack(fill="x", **pad)
        self._tr(ttk.Label(top), "takeout_folder").pack(side="left")
        ttk.Entry(top, textvariable=self.var_root).pack(side="left", fill="x", expand=True, padx=4)
        self._tr(ttk.Button(top, command=self._browse), "btn_browse").pack(side="left")
        self.btn_analyze = self._tr(ttk.Button(top, command=self._analyze), "btn_analyze")
        self.btn_analyze.pack(side="left", padx=4)
        language_box = ttk.Combobox(top, textvariable=self.var_language, state="readonly", width=11,
                                    values=list(self.languages.values()))
        language_box.pack(side="right")
        language_box.bind("<<ComboboxSelected>>", self._change_language)
        self._tr(ttk.Label(top), "language").pack(side="right", padx=(12, 4))

        options = ttk.Frame(self)
        options.pack(fill="x", **pad)
        self._tr(ttk.Label(options), "workers").pack(side="left")
        ttk.Spinbox(options, from_=1, to=config.MAX_WORKERS, width=4,
                    textvariable=self.var_workers).pack(side="left", padx=4)
        self._tr(ttk.Label(options), "workers_max", max=config.MAX_WORKERS,
                 threads=config.CPU_THREADS).pack(side="left")
        self._tr(ttk.Checkbutton(options, variable=self.var_delete_json), "delete_json").pack(
            side="left", padx=12)
        self.lbl_summary = ttk.Label(options, text="")
        self.lbl_summary.pack(side="right")

        # Folder table
        middle = ttk.Frame(self)
        middle.pack(fill="both", expand=True, **pad)
        self.table = ttk.Treeview(middle, columns=COLUMNS, selectmode="extended")
        self.table.column("#0", width=380, anchor="w")
        for column in COLUMNS:
            self.table.column(column, width=170 if column == "status" else 85,
                              anchor="w" if column == "status" else "e")
        scrollbar = ttk.Scrollbar(middle, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.table.tag_configure("ok", foreground=GREEN)
        self.table.tag_configure("error", foreground=RED)
        self.table.tag_configure("active", background=HIGHLIGHT)

        # Action buttons
        actions = ttk.Frame(self)
        actions.pack(fill="x", **pad)
        self.btn_selected = self._tr(ttk.Button(actions, command=self._process_selected),
                                     "btn_process_selected")
        self.btn_selected.pack(side="left")
        self.btn_pending = self._tr(ttk.Button(actions, command=self._process_pending),
                                    "btn_process_pending")
        self.btn_pending.pack(side="left", padx=6)
        self.btn_stop = self._tr(ttk.Button(actions, command=self._stop, state="disabled"), "btn_stop")
        self.btn_stop.pack(side="left")
        self.btn_clear = self._tr(ttk.Button(actions, command=self._clear), "btn_clear")
        self.btn_clear.pack(side="left", padx=6)
        self._tr(ttk.Button(actions, command=self._show_missing_json), "btn_show_missing").pack(side="right")
        self._tr(ttk.Button(actions, command=lambda: self._open(os.path.dirname(self.log_file.path))),
                 "btn_open_logs").pack(side="right", padx=6)

        # Progress
        progress = self._tr(ttk.LabelFrame(self), "progress")
        progress.pack(fill="x", **pad)
        self.lbl_folder = ttk.Label(progress)
        self.lbl_folder.pack(anchor="w", padx=6)
        self.bar_folder = ttk.Progressbar(progress, maximum=1)
        self.bar_folder.pack(fill="x", padx=6, pady=2)
        self.lbl_overall = ttk.Label(progress)
        self.lbl_overall.pack(anchor="w", padx=6)
        self.bar_overall = ttk.Progressbar(progress, maximum=1)
        self.bar_overall.pack(fill="x", padx=6, pady=(2, 6))

        # On-screen log
        self.txt_log = ScrolledText(self, height=11, state="disabled", font=("Consolas", 9))
        self.txt_log.pack(fill="both", **pad)
        self.txt_log.tag_configure("info", foreground=GRAY)
        self.txt_log.tag_configure("ok", foreground=GREEN)
        self.txt_log.tag_configure("warning", foreground=AMBER)
        self.txt_log.tag_configure("error", foreground=RED)
        self.txt_log.tag_configure("title", font=("Consolas", 9, "bold"))

    # ---------------- language ----------------

    def _apply_language(self) -> None:
        """Puts every text on screen in the current language."""
        self.title(t("app_title"))
        for widget, key, values in self.translatable:
            widget.configure(text=t(key, **values))
        self.table.heading("#0", text=t("col_folder"))
        for column in COLUMNS:
            self.table.heading(column, text=t("col_" + column))
        for i, job in enumerate(self.folders):
            self.table.item(str(i), text=folder_label(job.rel))
            self._update_row(i, active=job.status == PROCESSING)
        if self.folders:
            self._update_summary()
        self._show_progress()

    def _change_language(self, _event=None) -> None:
        code = next(c for c, name in self.languages.items() if name == self.var_language.get())
        if code == i18n.get_language():
            return
        i18n.set_language(code)
        save_settings(language=code)
        self._apply_language()
        self.log(t("language_changed"), "info")

    # ---------------- helpers ----------------

    def log(self, text: str, tag: str = "info", to_file: bool = True) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"[{datetime.now():%H:%M:%S}] {text}\n", tag)
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")
        if to_file:
            self.log_file.write(text)

    @staticmethod
    def _open(path: str) -> None:
        try:
            os.startfile(path)  # Windows
        except AttributeError:
            subprocess.Popen(["xdg-open", path])

    def _browse(self) -> None:
        folder = filedialog.askdirectory(initialdir=self.var_root.get() or None)
        if folder:
            self.var_root.set(os.path.normpath(folder))

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in (self.btn_analyze, self.btn_selected, self.btn_pending, self.btn_clear):
            button.configure(state=state)
        self.btn_stop.configure(state="normal" if busy else "disabled")

    def _clear(self) -> None:
        """Clears the screen (table, log, progress). The log file and saved progress stay."""
        self.folders = []
        self.analyzed_root = None
        self.table.delete(*self.table.get_children())
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")
        self.bar_folder.configure(value=0)
        self.bar_overall.configure(value=0)
        self.last_progress = None
        self._show_progress()
        self.lbl_summary.configure(text="")
        self.log_file.write(t("screen_cleared"))

    def _show_progress(self) -> None:
        """'Current folder' and 'Overall' texts from the last progress received."""
        if not self.last_progress:
            self.lbl_folder.configure(text=t("current_folder_empty"))
            self.lbl_overall.configure(text=t("overall_empty"))
            return
        index, done, total, done_all, total_all, rate, left = self.last_progress
        text = t("overall_progress", done=done_all, total=total_all,
                 pct=done_all * 100 // max(1, total_all))
        if rate and self.busy:
            text += t("overall_rate", rate=rate, remaining=format_duration(left))
        self.lbl_overall.configure(text=text)
        if self.busy and index is not None:
            self.lbl_folder.configure(text=t("current_folder_progress", done=done, n=total,
                                             folder=folder_label(self.folders[index].rel)))
        else:
            self.lbl_folder.configure(text=t("current_folder_empty"))

    def _update_row(self, i: int, active: bool = False) -> None:
        job = self.folders[i]
        c = job.counts
        tags = []
        if job.is_done:
            tags.append("error" if c[ERROR] or job.status == DONE_WITH_ERRORS else "ok")
        if active:
            tags.append("active")
        self.table.item(str(i), tags=tags, values=(
            job.total, len(job.missing_json), c["updated"], c["already_had"],
            c["date_only"] + c["no_data"], c[ERROR], status_label(job)))

    def _update_summary(self) -> None:
        self.lbl_summary.configure(text=t(
            "summary", folders=len(self.folders),
            total=sum(job.total for job in self.folders),
            missing=sum(len(job.missing_json) for job in self.folders),
            folders_done=sum(1 for job in self.folders if job.is_done)))

    # ---------------- analysis ----------------

    def _analyze(self) -> None:
        root = self.var_root.get().strip()
        if not os.path.isdir(root):
            messagebox.showerror(t("folder_not_found_title"), t("folder_not_found", root=root))
            return
        self._set_busy(True)
        self.btn_stop.configure(state="disabled")
        self.table.delete(*self.table.get_children())
        self.log(t("analyzing", root=root), "title")

        def work():
            try:
                started = time.time()
                folders = scan(root)
                self.messages.put(("analysis", root, folders, time.time() - started))
            except Exception:
                self.messages.put(("fatal", traceback.format_exc()))

        threading.Thread(target=work, daemon=True).start()

    def _on_analysis(self, root: str, folders: list[FolderJob], seconds: float) -> None:
        self.analyzed_root = root
        self.folders = folders
        previous = load_progress(root)

        for i, job in enumerate(folders):
            record = previous.get(job.rel)
            status = saved_status(record)
            if status:
                job.status = status
                job.status_info = record.get("date") or t("status_earlier")
                job.counts.update(record.get("counts", {}))
            self.table.insert("", "end", iid=str(i), text=folder_label(job.rel))
            self._update_row(i)

        self._update_summary()
        self.log_file.write(t("analysis_header"))
        for job in folders:
            self.log_file.write(t("analysis_folder", folder=folder_label(job.rel), total=job.total,
                                  missing=len(job.missing_json)))
            for path in job.missing_json:
                self.log_file.write(t("analysis_missing_item", name=os.path.basename(path)))

        total = sum(job.total for job in folders)
        missing = sum(len(job.missing_json) for job in folders)
        self.log(t("analysis_done", seconds=seconds, folders=len(folders), total=total,
                   missing=missing), "ok")
        already = sum(1 for job in folders if job.is_done)
        if already:
            self.log(t("already_done", n=already), "warning")
        if missing:
            self.log(t("missing_json_warning"), "warning")
        self._set_busy(False)

    def _show_missing_json(self) -> None:
        selected = [int(i) for i in self.table.selection()] or range(len(self.folders))
        lines = []
        for i in selected:
            job = self.folders[i]
            for path in job.missing_json:
                name = os.path.basename(path)
                lines.append(name if job.rel == MAIN_FOLDER else f"{job.rel}\\{name}")
        window = tk.Toplevel(self)
        window.title(t("missing_json_title", n=len(lines)))
        window.geometry("700x450")
        text = ScrolledText(window, font=("Consolas", 9))
        text.pack(fill="both", expand=True)
        text.insert("end", "\n".join(lines) if lines else t("missing_json_none"))
        text.configure(state="disabled")

    # ---------------- processing ----------------

    def _process_selected(self) -> None:
        indices = sorted(int(i) for i in self.table.selection())
        if not indices:
            messagebox.showinfo(t("no_folder_title"), t("no_folder"))
            return
        self._start(indices)

    def _process_pending(self) -> None:
        if not self.folders:
            messagebox.showinfo(t("nothing_analyzed_title"), t("nothing_analyzed"))
            return
        indices = [i for i, job in enumerate(self.folders) if not job.is_done]
        if not indices:
            messagebox.showinfo(t("nothing_to_do_title"), t("nothing_to_do"))
            return
        self._start(indices)

    def _start(self, indices: list[int]) -> None:
        if not self.folders:
            return
        exiftool = find_exiftool()
        if not exiftool:
            messagebox.showerror(t("exiftool_missing_title"), t("exiftool_missing"))
            return
        try:
            workers = max(1, min(config.MAX_WORKERS, int(self.var_workers.get())))
        except (tk.TclError, ValueError):
            workers = config.DEFAULT_WORKERS
        self.close_when_done = False
        self._set_busy(True)
        total = sum(len(self.folders[i].tasks) for i in indices)
        self.log(t("starting", folders=len(indices), total=total, n=workers), "title")
        self.processor = Processor(self.folders, indices, self.analyzed_root, exiftool, workers,
                                   self.var_delete_json.get(), self.log_file, self.messages)
        self.processor.start()

    def _stop(self) -> None:
        if self.processor:
            self.processor.stop()
        self.btn_stop.configure(state="disabled")
        self.log(t("stopping"), "warning")

    # ---------------- messages from the background threads ----------------

    def _poll_messages(self) -> None:
        try:
            while True:
                self._handle(self.messages.get_nowait())
        except queue.Empty:
            pass
        self._poll_id = self.after(POLL_MS, self._poll_messages)

    def _handle(self, msg: tuple) -> None:
        kind = msg[0]

        if kind == "log":
            self.log(msg[1], msg[2])

        elif kind == "analysis":
            self._on_analysis(*msg[1:])

        elif kind == "folder_start":
            _, i, position, count = msg
            self._update_row(i, active=True)
            self.table.see(str(i))
            self.lbl_folder.configure(text=t("current_folder_pos", pos=position, total=count,
                                             folder=folder_label(self.folders[i].rel)))
            self.bar_folder.configure(value=0, maximum=max(1, len(self.folders[i].tasks)))

        elif kind == "progress":
            _, i, done, total, done_all, total_all = msg[:6]
            self.bar_folder.configure(value=done, maximum=max(1, total))
            self.bar_overall.configure(value=done_all, maximum=max(1, total_all))
            self.last_progress = msg[1:]
            self._show_progress()
            self._update_row(i, active=True)

        elif kind == "folder_end":
            self._update_row(msg[1])
            self._update_summary()

        elif kind == "finished":
            _, interrupted, seconds = msg
            if interrupted:
                self.log(t("stopped_by_user", time=format_duration(seconds)), "warning")
            else:
                self.log(t("all_done", time=format_duration(seconds)), "ok")
            self.processor = None
            self._set_busy(False)
            self._show_progress()
            if self.close_when_done:
                self.log(t("closing"), "info")
                self.after(500, self._quit)

        elif kind == "fatal":
            self.log(t("unexpected_error"), "error")
            self.log(msg[1].strip().splitlines()[-1], "error", to_file=False)
            self.log_file.write(msg[1])
            self._set_busy(False)

    # ---------------- closing ----------------

    def _on_close(self) -> None:
        if not self.busy or not self.processor:
            self._quit()
            return

        if self.close_when_done:
            # Already told to close and waiting: last resort in case something hangs
            if messagebox.askyesno(t("force_close_title"), t("force_close"), icon="warning"):
                self.log_file.write(t("force_close_log"))
                self._quit()
            return

        processor = self.processor
        processor.pause()
        self.log(t("paused_log"), "warning")
        choice = ask_close(self, processor.active_files)

        if not self.busy:  # finished while the dialog was open
            processor.resume()
            if choice != CONTINUE:
                self._quit()
            return

        if choice == CLOSE_NOW:
            self.close_when_done = True
            processor.stop()
            self.btn_stop.configure(state="disabled")
            self.log(t("shutting_down_log"), "warning")
        elif choice == WAIT_THEN_CLOSE:
            self.close_when_done = True
            processor.resume()
            self.log(t("wait_then_close_log"), "info")
        else:
            processor.resume()
            self.log(t("continuing_log"), "info")

    def _quit(self) -> None:
        if self.processor:
            self.processor.stop()
        try:
            self.after_cancel(self._poll_id)
        except Exception:
            pass
        self.log_file.write(t("program_closed"))
        self.log_file.close()
        self.destroy()


def initial_language() -> str:
    """Saved language, or the system language on first run."""
    code = load_settings().get("language")
    return code if code in i18n.available() else i18n.detect_language()


def main() -> None:
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp window on Windows
    except Exception:
        pass
    i18n.set_language(initial_language())
    App().mainloop()
