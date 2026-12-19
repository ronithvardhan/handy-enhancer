"""
config.py — Centralized JSON-backed configuration & logging for Handy Enhancer v2.0.
Thread-safe runtime reads/writes with backward-compatible module constants.
"""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
import os
import threading
from typing import Any

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_VERSION = "3.0.0"
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
LOG_FILE = os.path.join(BASE_DIR, "enhancer_debug.log")
CUSTOM_INSTRUCTIONS_FILE = "custom_instructions.txt"

# ──────────────────────────────────────────────
#  Rotating Logger Setup (replaces unbounded append)
# ──────────────────────────────────────────────
def _setup_logger() -> logging.Logger:
    logger = logging.getLogger("handy_enhancer")
    if not logger.handlers:
        logger.setLevel(logging.DEBUG)
        handler = RotatingFileHandler(
            LOG_FILE, maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
        formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


logger = _setup_logger()


DEFAULT_SETTINGS: dict[str, Any] = {
    # Hotkeys (Win32 RegisterHotKey or side-specific modifier chord via WH_KEYBOARD_LL)
    "hotkey_enhance": "right shift+left ctrl",
    "hotkey_undo": "ctrl+alt+z",

    # Mode: "auto" | "clean_dictation" | "prompt_architect" | "structured_notes"
    "active_mode": "auto",

    # Local OpenAI-compatible proxy for Zero-Click Handy v0.9.7 integration
    "enable_handy_proxy": True,
    "proxy_host": "127.0.0.1",
    "proxy_port": 11435,

    # LLM Backend: "ollama" | "hybrid_cloud"
    "provider": "ollama",
    "ollama_base_url": "http://127.0.0.1:11434",
    "ollama_model": "qwen2.5:3b",
    "num_ctx": 1024,
    "num_predict": 1024,
    "temperature": 0.1,
    "request_timeout_sec": 25,

    # Optional Hybrid Cloud Turbo (OpenAI-compatible: Groq / Gemini / OpenRouter)
    "cloud_base_url": "https://api.groq.com/openai/v1",
    "cloud_api_key": "",
    "cloud_model": "llama-3.3-70b-versatile",

    # Speed, Memory & Clipboard Safety
    "fast_path_enabled": True,
    "fast_path_max_words": 5,
    "history_ttl_minutes": 30,
    "history_retention_hours": 24,
    "max_history_entries": 200,
    "restore_clipboard": True,
    "auto_select_all_in_chat": True,
    "paste_delay": 0.025,
    "audio_cues": True,
    "show_hud": True,

    # Per-mode custom style instructions
    "mode_instructions": {
        "clean_dictation": (
            "Keep tone natural, concise, and faithful to the speaker's exact words. "
            "Resolve mid-sentence self-corrections and strip speech fillers."
        ),
        "prompt_architect": (
            "Structure as a clear, actionable technical request. Preserve exact action verbs "
            "(Fix, Build, Refactor, Design, Audit) without adding 'Explain' unless asked."
        ),
        "structured_notes": (
            "Organize thoughts into clean Markdown bullets or concise headings while keeping all facts intact."
        ),
    },

    # Per-process mode overrides: e.g. {"code.exe": "prompt_architect", "whatsapp.exe": "clean_dictation"}
    "app_mode_overrides": {},
}


class SettingsManager:
    """Thread-safe configuration store backed by settings.json."""

    def __init__(self, path: str = SETTINGS_FILE):
        self._path = path
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {}
        self.reload()

    def reload(self) -> dict[str, Any]:
        with self._lock:
            merged = json.loads(json.dumps(DEFAULT_SETTINGS))
            if os.path.exists(self._path):
                try:
                    with open(self._path, "r", encoding="utf-8") as f:
                        disk_data = json.load(f)
                    if isinstance(disk_data, dict):
                        for k, v in disk_data.items():
                            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                                merged[k].update(v)
                            else:
                                merged[k] = v
                except Exception as exc:
                    logger.warning("Failed to parse settings.json, using defaults: %s", exc)
            self._data = merged
            if not os.path.exists(self._path):
                self.save()
            return dict(self._data)

    def save(self) -> None:
        with self._lock:
            tmp_path = self._path + ".tmp"
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(self._data, f, indent=2, ensure_ascii=False)
                os.replace(tmp_path, self._path)
            except Exception as exc:
                logger.error("Failed to save settings.json: %s", exc)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any, persist: bool = True) -> None:
        with self._lock:
            self._data[key] = value
            if persist:
                self.save()

    def update(self, patch: dict[str, Any], persist: bool = True) -> None:
        with self._lock:
            for k, v in patch.items():
                if isinstance(v, dict) and isinstance(self._data.get(k), dict):
                    self._data[k].update(v)
                else:
                    self._data[k] = v
            if persist:
                self.save()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._data))


settings = SettingsManager()

# Backward-compatible constants
HOTKEY = settings.get("hotkey_enhance", "ctrl+alt+e")
UNDO_HOTKEY = settings.get("hotkey_undo", "ctrl+alt+z")
OLLAMA_MODEL = settings.get("ollama_model", "qwen2.5:3b")
PASTE_DELAY = settings.get("paste_delay", 0.08)
