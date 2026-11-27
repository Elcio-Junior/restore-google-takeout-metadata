"""Dialog shown when the window is closed while processing is running."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..i18n import t

CLOSE_NOW = "close"
WAIT_THEN_CLOSE = "wait"
CONTINUE = "continue"


def ask_close(parent: tk.Tk, active_files: int) -> str:
    """Asks what to do while processing is paused.

    Returns CLOSE_NOW, WAIT_THEN_CLOSE or CONTINUE (also for Esc or closing the dialog).
    """
    dialog = tk.Toplevel(parent)
    dialog.title(t("pause_title"))
    dialog.transient(parent)
    dialog.resizable(False, False)
    choice = {"value": CONTINUE}

    ttk.Label(dialog, text=t("pause_text", active=active_files), wraplength=460,
              justify="left").pack(padx=16, pady=(16, 12), anchor="w")

    def choose(value: str) -> None:
        choice["value"] = value
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.pack(padx=16, pady=(0, 16), fill="x")
    ttk.Button(buttons, text=t("btn_close_now"),
               command=lambda: choose(CLOSE_NOW)).pack(side="left")
    ttk.Button(buttons, text=t("btn_wait_close"),
               command=lambda: choose(WAIT_THEN_CLOSE)).pack(side="left", padx=6)
    btn_continue = ttk.Button(buttons, text=t("btn_continue"), command=lambda: choose(CONTINUE))
    btn_continue.pack(side="left")
    dialog.protocol("WM_DELETE_WINDOW", lambda: choose(CONTINUE))
    dialog.bind("<Escape>", lambda _event: choose(CONTINUE))

    # Centered over the main window
    dialog.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - dialog.winfo_width()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - dialog.winfo_height()) // 3
    dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    dialog.grab_set()
    btn_continue.focus_set()
    parent.wait_window(dialog)
    return choice["value"]
