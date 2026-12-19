"""
settings_ui.py — Minimalist Dark-Mode Control Center for Handy Enhancer v2.0.
Runs strictly on `ui_manager`'s single Tkinter thread (100% thread-safe).
"""

from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Callable
import pyperclip

from config import settings
from dictionary import dictionary
from hud import PALETTE, ui_manager
from local_proxy import configure_handy_bridge, get_handy_bridge_status
from ollama_client import benchmark_active_model, list_local_models, warmup_model
from prompt_history import clear_history, load_history
from win_hotkeys import hotkey_manager

_window_instance: "ControlCenterWindow | None" = None
_on_settings_saved_cb: Callable[[], None] | None = None


def set_on_settings_saved(cb: Callable[[], None]) -> None:
    global _on_settings_saved_cb
    _on_settings_saved_cb = cb


def open_control_center() -> None:
    """Thread-safe entrypoint callable from pystray menu or hotkeys."""
    def _open_on_ui_thread(root: tk.Tk) -> None:
        global _window_instance
        if _window_instance is not None and _window_instance.win.winfo_exists():
            _window_instance.refresh_dynamic_data()
            _window_instance.win.deiconify()
            _window_instance.win.lift()
            _window_instance.win.focus_force()
            return
        _window_instance = ControlCenterWindow(root)

    ui_manager.dispatch(_open_on_ui_thread)


class ControlCenterWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.title("Handy Enhancer v3.0 — Control Center")
        self.win.geometry("760x620")
        self.win.minsize(700, 560)
        self.win.configure(bg=PALETTE["bg"])

        self._configure_ttk_styles()
        self._build_header()
        self._build_notebook()
        self._build_footer()
        self.refresh_dynamic_data()

    def _configure_ttk_styles(self) -> None:
        style = ttk.Style(self.win)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Dark.TFrame", background=PALETTE["bg"])
        style.configure("Card.TFrame", background=PALETTE["surface"])
        style.configure(
            "Dark.TNotebook",
            background=PALETTE["bg"],
            borderwidth=0,
        )
        style.configure(
            "Dark.TNotebook.Tab",
            background=PALETTE["surface"],
            foreground=PALETTE["subtext"],
            padding=(14, 8),
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
        )
        style.map(
            "Dark.TNotebook.Tab",
            background=[("selected", "#313244")],
            foreground=[("selected", PALETTE["text"])],
        )
        style.configure(
            "Dark.TCombobox",
            fieldbackground="#313244",
            background="#313244",
            foreground=PALETTE["text"],
            arrowcolor=PALETTE["text"],
        )

    def _label(self, parent: tk.Widget, text: str, size: int = 9, bold: bool = False, fg: str | None = None, bg: str | None = None) -> tk.Label:
        weight = "bold" if bold else "normal"
        return tk.Label(
            parent,
            text=text,
            font=("Segoe UI", size, weight),
            fg=fg or PALETTE["text"],
            bg=bg or parent.cget("bg"),
            anchor="w",
            justify="left",
        )

    def _button(self, parent: tk.Widget, text: str, cmd: Callable[[], None], accent: bool = False) -> tk.Button:
        bg = PALETTE["enhancing"] if accent else "#313244"
        fg = "#11111b" if accent else PALETTE["text"]
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground="#b4befe" if accent else "#45475a",
            activeforeground=fg,
            relief="flat",
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold" if accent else "normal"),
        )

    def _entry(self, parent: tk.Widget, var: tk.StringVar, width: int = 28, show: str = "") -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            width=width,
            show=show,
            bg="#313244",
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            font=("Consolas", 10),
        )

    def _build_header(self) -> None:
        hdr = tk.Frame(self.win, bg=PALETTE["bg"], padx=20, pady=12)
        hdr.pack(fill="x")
        self._label(hdr, "🎙️ Handy Enhancer v3.0", size=14, bold=True).pack(side="left")
        self.status_badge = self._label(hdr, "", size=9, bold=True, fg=PALETTE["success"])
        self.status_badge.pack(side="right")

    def _build_notebook(self) -> None:
        self.nb = ttk.Notebook(self.win, style="Dark.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=18, pady=(0, 8))

        self.tab_general = tk.Frame(self.nb, bg=PALETTE["bg"], padx=14, pady=12)
        self.tab_dict = tk.Frame(self.nb, bg=PALETTE["bg"], padx=14, pady=12)
        self.tab_styles = tk.Frame(self.nb, bg=PALETTE["bg"], padx=14, pady=12)
        self.tab_history = tk.Frame(self.nb, bg=PALETTE["bg"], padx=14, pady=12)

        self.nb.add(self.tab_general, text="⚡ General & Speed")
        self.nb.add(self.tab_dict, text="📖 Dictionary & Snippets")
        self.nb.add(self.tab_styles, text="🎯 App Rules & Styles")
        self.nb.add(self.tab_history, text="🕒 History")

        self._populate_general_tab()
        self._populate_dict_tab()
        self._populate_styles_tab()
        self._populate_history_tab()

    def _populate_general_tab(self) -> None:
        snap = settings.snapshot()

        # 1. Zero-Click Handy Bridge Card
        bridge_card = tk.Frame(self.tab_general, bg=PALETTE["surface"], padx=14, pady=10)
        bridge_card.pack(fill="x", pady=(0, 10))
        top_row = tk.Frame(bridge_card, bg=PALETTE["surface"])
        top_row.pack(fill="x")
        self._label(top_row, "Zero-Click Handy v0.9.7 Bridge (Wispr Flow 1-Step Mode)", size=10, bold=True).pack(side="left")
        self.bridge_btn = self._button(top_row, "Connect Handy Bridge", self._toggle_handy_bridge, accent=True)
        self.bridge_btn.pack(side="right")
        self.bridge_status_lbl = self._label(bridge_card, "Checking Handy status...", size=9, fg=PALETTE["subtext"])
        self.bridge_status_lbl.pack(fill="x", pady=(4, 0))

        # 2. Mode & Hotkeys Card
        hk_card = tk.Frame(self.tab_general, bg=PALETTE["surface"], padx=14, pady=10)
        hk_card.pack(fill="x", pady=(0, 10))

        grid = tk.Frame(hk_card, bg=PALETTE["surface"])
        grid.pack(fill="x")

        self._label(grid, "Active Intent Mode:", bold=True).grid(row=0, column=0, sticky="w", pady=4)
        self.var_mode = tk.StringVar(value=snap.get("active_mode", "auto"))
        mode_cb = ttk.Combobox(
            grid,
            textvariable=self.var_mode,
            values=["auto", "clean_dictation", "prompt_architect", "structured_notes"],
            state="readonly",
            width=24,
            style="Dark.TCombobox",
        )
        mode_cb.grid(row=0, column=1, sticky="w", padx=10, pady=4)

        self._label(grid, "Selection Rewrite Hotkey:", bold=True).grid(row=1, column=0, sticky="w", pady=4)
        self.var_hk_enhance = tk.StringVar(value=snap.get("hotkey_enhance", "ctrl+alt+e"))
        self._entry(grid, self.var_hk_enhance, width=22).grid(row=1, column=1, sticky="w", padx=10, pady=4)

        self._label(grid, "Instant Undo Hotkey:", bold=True).grid(row=2, column=0, sticky="w", pady=4)
        self.var_hk_undo = tk.StringVar(value=snap.get("hotkey_undo", "ctrl+alt+z"))
        self._entry(grid, self.var_hk_undo, width=22).grid(row=2, column=1, sticky="w", padx=10, pady=4)

        self.hk_status_lbl = self._label(hk_card, "", size=8, fg=PALETTE["subtext"])
        self.hk_status_lbl.pack(fill="x", pady=(4, 0))

        # 3. LLM Engine & Speed Card
        llm_card = tk.Frame(self.tab_general, bg=PALETTE["surface"], padx=14, pady=10)
        llm_card.pack(fill="x", pady=(0, 10))
        lgrid = tk.Frame(llm_card, bg=PALETTE["surface"])
        lgrid.pack(fill="x")

        self._label(lgrid, "Inference Provider:", bold=True).grid(row=0, column=0, sticky="w", pady=4)
        self.var_provider = tk.StringVar(value=snap.get("provider", "ollama"))
        ttk.Combobox(
            lgrid,
            textvariable=self.var_provider,
            values=["ollama", "hybrid_cloud"],
            state="readonly",
            width=22,
            style="Dark.TCombobox",
        ).grid(row=0, column=1, sticky="w", padx=10, pady=4)

        self._label(lgrid, "Local Ollama Model:", bold=True).grid(row=1, column=0, sticky="w", pady=4)
        self.var_ollama_model = tk.StringVar(value=snap.get("ollama_model", "qwen2.5:3b"))
        self.model_cb = ttk.Combobox(
            lgrid,
            textvariable=self.var_ollama_model,
            values=[snap.get("ollama_model", "qwen2.5:3b")],
            width=22,
            style="Dark.TCombobox",
        )
        self.model_cb.grid(row=1, column=1, sticky="w", padx=10, pady=4)
        self._button(lgrid, "⚡ Benchmark", self._run_benchmark).grid(row=1, column=2, padx=6, pady=4)

        self._label(lgrid, "Cloud Turbo API Key (opt):", size=8, fg=PALETTE["subtext"]).grid(row=2, column=0, sticky="w", pady=3)
        self.var_cloud_key = tk.StringVar(value=snap.get("cloud_api_key", ""))
        self._entry(lgrid, self.var_cloud_key, width=26, show="*").grid(row=2, column=1, sticky="w", padx=10, pady=3)

        self._label(lgrid, "Cloud Base URL / Model:", size=8, fg=PALETTE["subtext"]).grid(row=3, column=0, sticky="w", pady=3)
        self.var_cloud_url = tk.StringVar(value=snap.get("cloud_base_url", "https://api.groq.com/openai/v1"))
        self._entry(lgrid, self.var_cloud_url, width=26).grid(row=3, column=1, sticky="w", padx=10, pady=3)
        self.var_cloud_model = tk.StringVar(value=snap.get("cloud_model", "llama-3.3-70b-versatile"))
        self._entry(lgrid, self.var_cloud_model, width=20).grid(row=3, column=2, sticky="w", padx=6, pady=3)

        self.bench_lbl = self._label(llm_card, "Tip: Model stays pinned in VRAM (keep_alive=-1) for <0.8s warm speed.", size=8, fg=PALETTE["subtext"])
        self.bench_lbl.pack(fill="x", pady=(4, 0))

        # 4. Feature Checkboxes
        toggles = tk.Frame(self.tab_general, bg=PALETTE["bg"])
        toggles.pack(fill="x", pady=(2, 0))
        self.var_fast_path = tk.BooleanVar(value=bool(snap.get("fast_path_enabled", True)))
        self.var_restore_cb = tk.BooleanVar(value=bool(snap.get("restore_clipboard", True)))
        self.var_show_hud = tk.BooleanVar(value=bool(snap.get("show_hud", True)))
        self.var_audio = tk.BooleanVar(value=bool(snap.get("audio_cues", True)))

        for idx, (text, var) in enumerate([
            ("Fast-Path (<5ms on ≤3 clean words)", self.var_fast_path),
            ("Restore Original Clipboard", self.var_restore_cb),
            ("Floating HUD Pill", self.var_show_hud),
            ("Audio Cues", self.var_audio),
        ]):
            cb = tk.Checkbutton(
                toggles,
                text=text,
                variable=var,
                bg=PALETTE["bg"],
                fg=PALETTE["text"],
                selectcolor="#313244",
                activebackground=PALETTE["bg"],
                activeforeground=PALETTE["text"],
                font=("Segoe UI", 9),
            )
            cb.grid(row=idx // 2, column=idx % 2, sticky="w", padx=(0, 24), pady=2)

    def _populate_dict_tab(self) -> None:
        dsnap = dictionary.snapshot()
        self._label(
            self.tab_dict,
            "Vocabulary Corrections (one per line: spoken variant = ExactSpelling)",
            bold=True,
        ).pack(fill="x")

        self.txt_replacements = tk.Text(
            self.tab_dict, height=11, bg="#1e1e2e", fg=PALETTE["text"],
            insertbackground=PALETTE["text"], relief="flat", font=("Consolas", 9), padx=8, pady=6
        )
        self.txt_replacements.pack(fill="both", expand=True, pady=(4, 10))
        rep_lines = [f"{k} = {v}" for k, v in (dsnap.get("replacements") or {}).items()]
        self.txt_replacements.insert("1.0", "\n".join(rep_lines))

        self._label(
            self.tab_dict,
            "Voice Snippets / Macros (one per line: trigger phrase = Expanded Text or URL)",
            bold=True,
        ).pack(fill="x")
        self.txt_snippets = tk.Text(
            self.tab_dict, height=6, bg="#1e1e2e", fg=PALETTE["text"],
            insertbackground=PALETTE["text"], relief="flat", font=("Consolas", 9), padx=8, pady=6
        )
        self.txt_snippets.pack(fill="x", pady=(4, 8))
        snip_lines = [f"{k} = {v}" for k, v in (dsnap.get("snippets") or {}).items()]
        self.txt_snippets.insert("1.0", "\n".join(snip_lines))

        btn_bar = tk.Frame(self.tab_dict, bg=PALETTE["bg"])
        btn_bar.pack(fill="x")
        self._button(btn_bar, "🔄 Sync Vocabulary to Handy ASR", self._sync_handy_vocab).pack(side="left")
        self.dict_status_lbl = self._label(btn_bar, "", size=8, fg=PALETTE["success"])
        self.dict_status_lbl.pack(side="left", padx=12)

    def _populate_styles_tab(self) -> None:
        snap = settings.snapshot()
        m_inst = snap.get("mode_instructions") or {}

        self._label(self.tab_styles, "Clean Dictation Style (Chats / Emails / General):", bold=True).pack(fill="x")
        self.txt_clean_style = tk.Text(self.tab_styles, height=3, bg="#1e1e2e", fg=PALETTE["text"], insertbackground=PALETTE["text"], relief="flat", font=("Segoe UI", 9), padx=8, pady=4)
        self.txt_clean_style.pack(fill="x", pady=(2, 8))
        self.txt_clean_style.insert("1.0", m_inst.get("clean_dictation", ""))

        self._label(self.tab_styles, "Prompt Architect Style (Antigravity / Cursor / VS Code / AI Chats):", bold=True).pack(fill="x")
        self.txt_prompt_style = tk.Text(self.tab_styles, height=3, bg="#1e1e2e", fg=PALETTE["text"], insertbackground=PALETTE["text"], relief="flat", font=("Segoe UI", 9), padx=8, pady=4)
        self.txt_prompt_style.pack(fill="x", pady=(2, 8))
        self.txt_prompt_style.insert("1.0", m_inst.get("prompt_architect", ""))

        self._label(self.tab_styles, "Structured Notes Style (Obsidian / Notion):", bold=True).pack(fill="x")
        self.txt_notes_style = tk.Text(self.tab_styles, height=3, bg="#1e1e2e", fg=PALETTE["text"], insertbackground=PALETTE["text"], relief="flat", font=("Segoe UI", 9), padx=8, pady=4)
        self.txt_notes_style.pack(fill="x", pady=(2, 8))
        self.txt_notes_style.insert("1.0", m_inst.get("structured_notes", ""))

        self._label(
            self.tab_styles,
            "Per-App Mode Overrides (process_or_keyword = clean_dictation | prompt_architect | structured_notes):",
            bold=True,
        ).pack(fill="x")
        self.txt_app_overrides = tk.Text(self.tab_styles, height=5, bg="#1e1e2e", fg=PALETTE["text"], insertbackground=PALETTE["text"], relief="flat", font=("Consolas", 9), padx=8, pady=4)
        self.txt_app_overrides.pack(fill="both", expand=True, pady=(2, 4))
        ov_lines = [f"{k} = {v}" for k, v in (snap.get("app_mode_overrides") or {}).items()]
        self.txt_app_overrides.insert("1.0", "\n".join(ov_lines))

    def _populate_history_tab(self) -> None:
        bar = tk.Frame(self.tab_history, bg=PALETTE["bg"])
        bar.pack(fill="x", pady=(0, 6))
        self._button(bar, "🔄 Refresh", self._refresh_history_list).pack(side="left")
        self._button(bar, "📋 Copy Selected Enhanced", self._copy_selected_enhanced, accent=True).pack(side="left", padx=8)
        self._button(bar, "📋 Copy Raw", self._copy_selected_raw).pack(side="left")
        self._button(bar, "🗑️ Clear History", self._clear_history_action).pack(side="right")

        self.history_listbox = tk.Listbox(
            self.tab_history,
            bg="#1e1e2e",
            fg=PALETTE["text"],
            selectbackground="#45475a",
            selectforeground=PALETTE["text"],
            relief="flat",
            font=("Consolas", 9),
            height=10,
        )
        self.history_listbox.pack(fill="x", pady=(0, 8))
        self.history_listbox.bind("<<ListboxSelect>>", self._on_history_select)

        self.history_detail = tk.Text(
            self.tab_history,
            height=9,
            bg="#1e1e2e",
            fg=PALETTE["text"],
            relief="flat",
            font=("Segoe UI", 9),
            padx=10,
            pady=8,
        )
        self.history_detail.pack(fill="both", expand=True)
        self._history_items: list[dict] = []

    def _build_footer(self) -> None:
        ftr = tk.Frame(self.win, bg=PALETTE["surface"], padx=20, pady=10)
        ftr.pack(fill="x", side="bottom")
        self.footer_msg = self._label(ftr, "Changes apply immediately on Save.", size=9, fg=PALETTE["subtext"], bg=PALETTE["surface"])
        self.footer_msg.pack(side="left")
        self._button(ftr, "💾 Save & Apply All", self._save_all, accent=True).pack(side="right")

    # ─── Dynamic Actions ───
    def refresh_dynamic_data(self) -> None:
        connected, msg = get_handy_bridge_status()
        self._bridge_connected = connected
        self.bridge_status_lbl.configure(
            text=f"Status: {'🟢 ' if connected else '⚪ '}{msg}",
            fg=PALETTE["success"] if connected else PALETTE["warn"],
        )
        self.bridge_btn.configure(text="Disconnect Bridge" if connected else "Connect Handy Bridge")

        statuses = hotkey_manager.get_statuses()
        hk_parts = [f"{k}: {desc}" for k, (_ok, desc) in statuses.items()]
        self.hk_status_lbl.configure(text=" | ".join(hk_parts) if hk_parts else "Hotkeys active")

        self._refresh_history_list()

        def _fetch_models() -> None:
            models = list_local_models()
            ui_manager.dispatch(lambda _r: self.model_cb.configure(values=models) if self.win.winfo_exists() else None)

        threading.Thread(target=_fetch_models, daemon=True).start()

    def _toggle_handy_bridge(self) -> None:
        target_state = not getattr(self, "_bridge_connected", False)
        self.bridge_status_lbl.configure(text="Configuring Handy v0.9.7...", fg=PALETTE["enhancing"])

        def _worker() -> None:
            ok, msg = configure_handy_bridge(enable=target_state, restart_handy=True)
            def _done(_r: tk.Tk) -> None:
                if not self.win.winfo_exists():
                    return
                self.footer_msg.configure(text=msg, fg=PALETTE["success"] if ok else PALETTE["error"])
                self.refresh_dynamic_data()
            ui_manager.dispatch(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_benchmark(self) -> None:
        settings.set("ollama_model", self.var_ollama_model.get().strip(), persist=False)
        self.bench_lbl.configure(text="⏳ Running live latency benchmark...", fg=PALETTE["enhancing"])

        def _worker() -> None:
            ok, _ms, summary = benchmark_active_model()
            ui_manager.dispatch(
                lambda _r: self.bench_lbl.configure(
                    text=summary, fg=PALETTE["success"] if ok else PALETTE["error"]
                ) if self.win.winfo_exists() else None
            )

        threading.Thread(target=_worker, daemon=True).start()

    def _sync_handy_vocab(self) -> None:
        self._save_dictionary_fields()
        ok, msg = dictionary.sync_to_handy_asr()
        self.dict_status_lbl.configure(text=msg, fg=PALETTE["success"] if ok else PALETTE["error"])

    @staticmethod
    def _parse_kv_lines(raw_block: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for line in raw_block.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
        return out

    def _save_dictionary_fields(self) -> None:
        reps = self._parse_kv_lines(self.txt_replacements.get("1.0", "end"))
        snips = self._parse_kv_lines(self.txt_snippets.get("1.0", "end"))
        dictionary.update_all(replacements=reps, snippets=snips)

    def _save_all(self) -> None:
        old_model = settings.get("ollama_model")
        new_model = self.var_ollama_model.get().strip() or "qwen2.5:3b"

        overrides_raw = self._parse_kv_lines(self.txt_app_overrides.get("1.0", "end"))
        valid_modes = {"clean_dictation", "prompt_architect", "structured_notes"}
        clean_overrides = {k.lower(): v for k, v in overrides_raw.items() if v in valid_modes}

        patch = {
            "active_mode": self.var_mode.get().strip(),
            "hotkey_enhance": self.var_hk_enhance.get().strip().lower(),
            "hotkey_undo": self.var_hk_undo.get().strip().lower(),
            "provider": self.var_provider.get().strip(),
            "ollama_model": new_model,
            "cloud_api_key": self.var_cloud_key.get().strip(),
            "cloud_base_url": self.var_cloud_url.get().strip(),
            "cloud_model": self.var_cloud_model.get().strip(),
            "fast_path_enabled": bool(self.var_fast_path.get()),
            "restore_clipboard": bool(self.var_restore_cb.get()),
            "show_hud": bool(self.var_show_hud.get()),
            "audio_cues": bool(self.var_audio.get()),
            "mode_instructions": {
                "clean_dictation": self.txt_clean_style.get("1.0", "end").strip(),
                "prompt_architect": self.txt_prompt_style.get("1.0", "end").strip(),
                "structured_notes": self.txt_notes_style.get("1.0", "end").strip(),
            },
            "app_mode_overrides": clean_overrides,
        }
        settings.update(patch, persist=True)
        self._save_dictionary_fields()

        if _on_settings_saved_cb:
            _on_settings_saved_cb()

        if new_model != old_model:
            threading.Thread(target=warmup_model, args=(new_model,), daemon=True).start()

        self.refresh_dynamic_data()
        self.footer_msg.configure(text="✅ All settings, hotkeys, and dictionary saved!", fg=PALETTE["success"])
        ui_manager.show_hud("✅ Settings saved & applied", kind="success", duration_ms=1400)

    def _refresh_history_list(self) -> None:
        self._history_items = list(reversed(load_history()))
        self.history_listbox.delete(0, "end")
        for item in self._history_items:
            ts_str = time.strftime("%H:%M:%S", time.localtime(item.get("timestamp", 0)))
            app = item.get("app", "App")[:18]
            mode = item.get("mode", "auto")[:16]
            ms = item.get("latency_ms", 0)
            preview = item.get("enhanced", "").replace("\n", " ")[:48]
            self.history_listbox.insert("end", f"[{ts_str}] {app:<18} | {mode:<16} | {ms:>4}ms | {preview}")
        if self._history_items:
            self.history_listbox.selection_set(0)
            self._on_history_select(None)
        else:
            self.history_detail.delete("1.0", "end")
            self.history_detail.insert("1.0", "No history entries yet.")

    def _on_history_select(self, _evt) -> None:
        sel = self.history_listbox.curselection()
        if not sel or sel[0] >= len(self._history_items):
            return
        item = self._history_items[sel[0]]
        self.history_detail.delete("1.0", "end")
        detail_text = (
            f"App: {item.get('app')}  |  Mode: {item.get('mode')}  |  "
            f"Source: {item.get('source', 'hotkey')}  |  Latency: {item.get('latency_ms', 0)} ms\n"
            f"{'─' * 72}\n"
            f"RAW SPEECH:\n{item.get('raw', '')}\n\n"
            f"ENHANCED OUTPUT:\n{item.get('enhanced', '')}"
        )
        self.history_detail.insert("1.0", detail_text)

    def _copy_selected_enhanced(self) -> None:
        sel = self.history_listbox.curselection()
        if sel and sel[0] < len(self._history_items):
            pyperclip.copy(self._history_items[sel[0]].get("enhanced", ""))
            self.footer_msg.configure(text="📋 Copied enhanced text to clipboard.", fg=PALETTE["success"])

    def _copy_selected_raw(self) -> None:
        sel = self.history_listbox.curselection()
        if sel and sel[0] < len(self._history_items):
            pyperclip.copy(self._history_items[sel[0]].get("raw", ""))
            self.footer_msg.configure(text="📋 Copied raw transcript to clipboard.", fg=PALETTE["success"])

    def _clear_history_action(self) -> None:
        clear_history()
        self._refresh_history_list()
        self.footer_msg.configure(text="🗑️ History cleared.", fg=PALETTE["warn"])
