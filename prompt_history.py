"""
prompt_history.py — Scoped 30-Minute TTL Memory, 24-Hour Auto-Delete History & Instant Undo Buffer.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from config import BASE_DIR, logger, settings

HISTORY_FILE = os.path.join(BASE_DIR, "prompt_history.json")
_history_lock = threading.RLock()

# In-memory buffer for instant Ctrl+Alt+Z Undo
_last_transaction: dict[str, Any] | None = None


def _read_raw_history() -> list[dict[str, Any]]:
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as exc:
        logger.warning("Failed reading prompt_history.json: %s", exc)
        return []


def _write_raw_history(entries: list[dict[str, Any]]) -> None:
    tmp = HISTORY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)
    os.replace(tmp, HISTORY_FILE)


def purge_expired_history(max_age_hours: float | None = None) -> int:
    """
    Deletes enhanced prompt entries older than `max_age_hours` (default: 24 hours).
    Returns number of entries removed.
    """
    if max_age_hours is None:
        max_age_hours = float(settings.get("history_retention_hours", 24))
    cutoff = time.time() - max(60.0, max_age_hours * 3600.0)

    with _history_lock:
        raw_items = _read_raw_history()
        kept = [it for it in raw_items if float(it.get("timestamp", 0)) >= cutoff]
        removed = len(raw_items) - len(kept)
        if removed > 0:
            try:
                _write_raw_history(kept)
                logger.info("Purged %d expired history entries (>%.1fh old)", removed, max_age_hours)
            except Exception as exc:
                logger.error("Failed persisting purged history: %s", exc)
        return removed


def load_history() -> list[dict[str, Any]]:
    """Load prompt history entries after automatically purging entries older than 24h."""
    with _history_lock:
        purge_expired_history()
        return _read_raw_history()


def clear_history() -> None:
    """Clear stored history on user request."""
    with _history_lock:
        try:
            _write_raw_history([])
        except Exception as exc:
            logger.error("Failed clearing history: %s", exc)


def record_prompt(
    raw_prompt: str,
    enhanced_prompt: str,
    domain: str,
    app_name: str,
    mode: str = "auto",
    latency_ms: int = 0,
    source: str = "hotkey",
    hwnd: int = 0,
    backend: str = "",
    error: str = "",
) -> None:
    """Record an enhancement to rolling 24h history and update the Undo buffer."""
    global _last_transaction
    now = int(time.time())
    entry = {
        "timestamp": now,
        "domain": domain,
        "app": app_name,
        "mode": mode,
        "latency_ms": int(latency_ms),
        "source": source,
        "backend": backend,
        "error": error,
        "raw": raw_prompt.strip(),
        "enhanced": enhanced_prompt.strip(),
    }

    with _history_lock:
        _last_transaction = {
            **entry,
            "hwnd": hwnd,
        }
        try:
            history = load_history()
            history.append(entry)
            max_entries = int(settings.get("max_history_entries", 200))
            history = history[-max_entries:]
            _write_raw_history(history)
        except Exception as exc:
            logger.error("Failed recording prompt history: %s", exc)


def get_last_transaction() -> dict[str, Any] | None:
    """Retrieve the most recent enhancement transaction for Undo."""
    with _history_lock:
        return dict(_last_transaction) if _last_transaction else None


def clear_last_transaction() -> None:
    global _last_transaction
    with _history_lock:
        _last_transaction = None


def format_history_for_prompt(
    current_domain: str | None = None,
    ttl_minutes: int | None = None,
) -> str:
    """
    Format recent history into a concise context block ONLY for entries:
      1. Within `ttl_minutes` (default 30 mins — prevents stale multi-day pollution)
      2. Matching `current_domain` when provided (prevents VS Code code prompts leaking into WhatsApp)
    """
    history = load_history()
    if not history:
        return ""

    if ttl_minutes is None:
        ttl_minutes = int(settings.get("history_ttl_minutes", 30))
    ttl_seconds = max(60, ttl_minutes * 60)

    now = int(time.time())
    fresh_items: list[dict[str, Any]] = []
    for item in history:
        ts = int(item.get("timestamp", 0))
        age = now - ts
        if age < 0 or age > ttl_seconds:
            continue
        if current_domain and item.get("domain") and item.get("domain") != current_domain:
            continue
        fresh_items.append(item)

    if not fresh_items:
        return ""

    lines: list[str] = []
    for item in fresh_items[-3:]:
        age_sec = max(1, now - int(item.get("timestamp", now)))
        time_desc = f"{age_sec}s ago" if age_sec < 60 else f"{age_sec // 60}m ago"
        snippet = item.get("enhanced", "").replace("\n", " ")[:180]
        lines.append(f'- [{time_desc} in {item.get("app", "app")}]: "{snippet}"')

    return "\n".join(lines)
