"""
hud.py — Thread-Safe Single-Queue Floating Dark-Mode HUD & Tkinter Mainloop Coordinator.
Fixes Bug #5 (multi-threaded tk.Tk() Tcl_AsyncDelete hard crashes & overlapping HUD pills).
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from typing import Any, Callable

from config import logger, settings

# Catppuccin Mocha / Minimalist Dark Palette
PALETTE = {
    "bg": "#181825",
    "surface": "#1e1e2e",
    "text": "#cdd6f4",
    "subtext": "#a6adc8",
    "enhancing": "#89b4fa",  # Soft Blue
    "success": "#a6e3a1",    # Mint Green
    "warn": "#f9e2af",       # Amber
    "error": "#f38ba8",      # Coral Red
}


class UIManager:
    """
    Owns the SINGLE Tkinter interpreter thread for the entire process.
    Both the floating HUD pill and the Control Center window run strictly on this thread.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self.root: tk.Tk | None = None
        self._pill: tk.Toplevel | None = None
        self._frame: tk.Frame | None = None
        self._label: tk.Label | None = None
        self._hide_job: str | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._tk_main, name="SingleTkUIThread", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def stop(self) -> None:
        if self._thread and self._thread.is_alive():
            self._queue.put(("quit", None))

    def show_hud(self, message: str, kind: str = "enhancing", duration_ms: int = 1600) -> None:
        """Thread-safe non-blocking HUD notification."""
        if not settings.get("show_hud", True):
            return
        self.start()
        self._queue.put(("hud", (message, kind, int(duration_ms))))

    def dispatch(self, fn: Callable[[tk.Tk], None]) -> None:
        """Run any Tk widget constructor/callback safely on the single UI thread."""
        self.start()
        self._queue.put(("call", fn))

    def _tk_main(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
            self.root = root

            # Build single reusable floating HUD pill
            pill = tk.Toplevel(root)
            pill.withdraw()
            pill.overrideredirect(True)
            pill.attributes("-topmost", True)
            pill.attributes("-alpha", 0.94)
            # Prevent HUD pill from stealing keyboard focus from user's active app
            try:
                import ctypes
                pill.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(pill.winfo_id()) or pill.winfo_id()
                GWL_EXSTYLE = -20
                WS_EX_NOACTIVATE = 0x08000000
                WS_EX_TOOLWINDOW = 0x00000080
                style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                ctypes.windll.user32.SetWindowLongW(
                    hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
                )
            except Exception:
                pass

            frame = tk.Frame(
                pill,
                bg=PALETTE["bg"],
                highlightbackground=PALETTE["enhancing"],
                highlightthickness=2,
                padx=14,
                pady=7,
            )
            frame.pack(fill="both", expand=True)

            label = tk.Label(
                frame,
                text="",
                fg=PALETTE["text"],
                bg=PALETTE["bg"],
                font=("Segoe UI", 10, "bold"),
            )
            label.pack(expand=True)

            self._pill = pill
            self._frame = frame
            self._label = label
            self._ready.set()

            root.after(35, self._poll_queue)
            root.mainloop()
        except Exception as exc:
            logger.error("Tk UI thread exited with error: %s", exc)
            self._ready.set()

    def _poll_queue(self) -> None:
        if self.root is None:
            return
        try:
            while True:
                cmd, payload = self._queue.get_nowait()
                if cmd == "quit":
                    self.root.quit()
                    return
                elif cmd == "hud":
                    msg, kind, dur = payload
                    self._render_pill(msg, kind, dur)
                elif cmd == "call":
                    try:
                        payload(self.root)
                    except Exception as exc:
                        logger.error("UI callback error: %s", exc)
        except queue.Empty:
            pass

        if self.root is not None:
            self.root.after(35, self._poll_queue)

    def _render_pill(self, message: str, kind: str, duration_ms: int) -> None:
        if not self.root or not self._pill or not self._frame or not self._label:
            return

        if self._hide_job is not None:
            try:
                self.root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

        border = PALETTE.get(kind, PALETTE["enhancing"])
        self._frame.configure(highlightbackground=border)
        self._label.configure(text=message)
        self._pill.update_idletasks()

        req_w = min(480, max(250, self._label.winfo_reqwidth() + 36))
        req_h = 44
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = sw - req_w - 24
        y = sh - req_h - 62
        self._pill.geometry(f"{req_w}x{req_h}+{x}+{y}")
        self._pill.deiconify()
        self._pill.lift()

        self._hide_job = self.root.after(duration_ms, self._pill.withdraw)


ui_manager = UIManager()
