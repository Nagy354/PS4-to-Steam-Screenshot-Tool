"""
PS4-to-Steam Screenshot Tool - GUI front end.

Run directly with `python ps4_to_steam_gui.py`, or build a portable
Windows .exe with build_exe.bat (see README.md).
"""
from __future__ import annotations

import queue
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import ps4_to_steam_core as core

APP_TITLE = "PS4-to-Steam Screenshot Tool"
DEFAULT_STEAM_PATH = r"C:\Program Files (x86)\Steam"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("640x560")
        self.minsize(560, 480)

        # The worker thread never touches widgets directly (Tkinter isn't
        # thread-safe). It puts messages on this queue and the main thread
        # applies them in _drain_log_queue.
        self._log_queue: "queue.Queue[tuple]" = queue.Queue()
        self._worker: threading.Thread | None = None

        cfg = core.load_config()

        # ---------------------------------------------------------- vars
        self.steam_path_var = tk.StringVar(
            value=cfg.get("steam_path") or str(core.detect_steam_path() or DEFAULT_STEAM_PATH)
        )
        self.user_id_var = tk.StringVar(value=cfg.get("user_id", ""))
        self.app_id_var = tk.StringVar(value=cfg.get("app_id", ""))
        self.source_folder_var = tk.StringVar(value="")
        self.close_steam_var = tk.BooleanVar(value=True)
        self.reopen_steam_var = tk.BooleanVar(value=True)
        self.open_folder_var = tk.BooleanVar(value=True)

        self._build_widgets()
        self.refresh_user_ids(initial=True)
        self.after(100, self._drain_log_queue)

    # ------------------------------------------------------------------ UI
    def _build_widgets(self) -> None:
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self)
        frm.pack(fill="x", **pad)
        frm.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(frm, text="Steam install folder:").grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.steam_path_var).grid(row=row, column=1, sticky="ew")
        ttk.Button(frm, text="Browse…", command=self._browse_steam_path).grid(row=row, column=2)
        row += 1

        ttk.Label(frm, text="Steam UserData ID:").grid(row=row, column=0, sticky="w")
        self.user_id_combo = ttk.Combobox(frm, textvariable=self.user_id_var, values=[])
        self.user_id_combo.grid(row=row, column=1, sticky="ew")
        ttk.Button(frm, text="Refresh", command=lambda: self.refresh_user_ids()).grid(row=row, column=2)
        row += 1

        ttk.Label(frm, text="Steam App ID:").grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.app_id_var).grid(row=row, column=1, sticky="ew")
        ttk.Label(frm, text="(from the store URL, e.g. 268910)", foreground="gray").grid(
            row=row, column=2, sticky="w"
        )
        row += 1

        ttk.Label(frm, text="Screenshots folder:").grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.source_folder_var).grid(row=row, column=1, sticky="ew")
        ttk.Button(frm, text="Browse…", command=self._browse_source_folder).grid(row=row, column=2)
        row += 1

        opts = ttk.Frame(self)
        opts.pack(fill="x", **pad)
        ttk.Checkbutton(opts, text="Close Steam before converting", variable=self.close_steam_var).pack(
            side="left"
        )
        ttk.Checkbutton(opts, text="Reopen Steam when done", variable=self.reopen_steam_var).pack(
            side="left"
        )
        ttk.Checkbutton(opts, text="Open output folder when done", variable=self.open_folder_var).pack(
            side="left"
        )

        self.convert_btn = ttk.Button(self, text="Convert Screenshots", command=self._start_conversion)
        self.convert_btn.pack(pady=6)

        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x", padx=8, pady=(0, 6))

        log_frame = ttk.Frame(self)
        log_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.log_text = tk.Text(log_frame, height=14, state="disabled", wrap="word")
        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    # --------------------------------------------------------------- events
    def _browse_steam_path(self) -> None:
        chosen = filedialog.askdirectory(title="Select your Steam install folder")
        if chosen:
            self.steam_path_var.set(chosen)
            self.refresh_user_ids()

    def _browse_source_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select the folder of PS4 screenshots")
        if chosen:
            self.source_folder_var.set(chosen)

    def refresh_user_ids(self, initial: bool = False) -> None:
        steam_path = Path(self.steam_path_var.get())
        ids = core.list_userdata_ids(steam_path) if steam_path.exists() else []
        self.user_id_combo["values"] = ids
        if ids and (initial and not self.user_id_var.get() or self.user_id_var.get() not in ids and not self.user_id_var.get()):
            self.user_id_var.set(ids[0])

    def _log(self, message: str) -> None:
        self._log_queue.put(("log", message))

    def _drain_log_queue(self, reschedule: bool = True) -> None:
        try:
            while True:
                kind, *args = self._log_queue.get_nowait()
                if kind == "log":
                    self.log_text.configure(state="normal")
                    self.log_text.insert("end", args[0] + "\n")
                    self.log_text.see("end")
                    self.log_text.configure(state="disabled")
                elif kind == "progress":
                    self._set_progress(*args)
                elif kind == "finished":
                    self.convert_btn.configure(state="normal")
        except queue.Empty:
            pass
        if reschedule:
            self.after(100, self._drain_log_queue)

    def _set_progress(self, done: int, total: int) -> None:
        self.progress["maximum"] = total
        self.progress["value"] = done

    def _validate_inputs(self) -> bool:
        if not re.fullmatch(r"\d+", self.app_id_var.get().strip()):
            messagebox.showerror(APP_TITLE, "Enter a numeric Steam App ID (e.g. 268910).")
            return False
        if not re.fullmatch(r"\d+", self.user_id_var.get().strip()):
            messagebox.showerror(
                APP_TITLE,
                "Enter your Steam UserData ID. It's the numeric folder name under "
                "<Steam>\\userdata\\ - click Refresh to auto-detect it.",
            )
            return False
        if not Path(self.steam_path_var.get()).exists():
            messagebox.showerror(APP_TITLE, "That Steam install folder doesn't exist.")
            return False
        source = Path(self.source_folder_var.get())
        if not source.is_dir():
            messagebox.showerror(APP_TITLE, "Choose a valid folder of screenshots to convert.")
            return False
        return True

    def _start_conversion(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        if not self._validate_inputs():
            return

        core.save_config(
            {
                "steam_path": self.steam_path_var.get(),
                "user_id": self.user_id_var.get(),
                "app_id": self.app_id_var.get(),
            }
        )

        self.convert_btn.configure(state="disabled")
        self.progress["value"] = 0
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

        self._worker = threading.Thread(target=self._run_conversion, daemon=True)
        self._worker.start()

    def _run_conversion(self) -> None:
        steam_path = Path(self.steam_path_var.get())
        try:
            if self.close_steam_var.get():
                self._log("[ACTION] Closing Steam…")
                core.kill_steam()

            self._log("[ACTION] Converting screenshots…")
            results = core.process_folder(
                source_folder=Path(self.source_folder_var.get()),
                steam_path=steam_path,
                user_id=self.user_id_var.get().strip(),
                app_id=self.app_id_var.get().strip(),
                log=self._log,
                progress=lambda done, total: self._log_queue.put(("progress", done, total)),
            )

            ok = sum(1 for r in results if r.ok)
            failed = len(results) - ok
            self._log(f"[DONE] {ok} succeeded, {failed} failed, {len(results)} total.")

            if ok and self.open_folder_var.get():
                core.open_in_file_explorer(
                    core.build_screenshots_dir(
                        steam_path, self.user_id_var.get().strip(), self.app_id_var.get().strip()
                    )
                )
            if self.reopen_steam_var.get():
                self._log("[ACTION] Relaunching Steam…")
                core.launch_steam(steam_path)
        except Exception as exc:  # noqa: BLE001
            self._log(f"[FATAL] {exc}")
        finally:
            self._log_queue.put(("finished",))


def main() -> None:
    if sys.platform != "win32":
        # The tool still runs elsewhere for testing, but Steam's userdata
        # layout and file-locking behaviour are Windows-specific.
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
