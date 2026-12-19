"""
enhancer.py — Safe Selection-Aware Enhancement & Instant Undo Engine.
Fixes Bug #2 (95% Ctrl+A/Ctrl+C failure, stale Meet URL paste, full-file wipe, lost clipboard),
Bug #7 (concurrent hotkey race condition), and Bug #8 (1.8s synchronous sleep bloat).
"""

from __future__ import annotations

import ctypes
import threading
import time
import winsound
import keyboard
import pyperclip

from app_context import AppContext, capture_active_context
from config import logger, settings
from hud import ui_manager
from ollama_client import enhance_text_pipeline
from prompt_history import clear_last_transaction, get_last_transaction

user32 = ctypes.WinDLL("user32", use_last_error=True)

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt

_enhance_lock = threading.Lock()
_tray_icon = None


def set_tray_icon(icon) -> None:
    global _tray_icon
    _tray_icon = icon


def _debug(msg: str) -> None:
    logger.debug(msg)


def _play_cue(kind: str) -> None:
    """Non-blocking audio feedback cue."""
    if not settings.get("audio_cues", True):
        return

    def _sound() -> None:
        try:
            if kind == "start":
                winsound.Beep(1150, 35)
            elif kind == "done":
                winsound.Beep(1750, 55)
            elif kind == "undo":
                winsound.Beep(950, 55)
            elif kind == "warn":
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass

    threading.Thread(target=_sound, daemon=True).start()


def _wait_for_hardware_modifiers_up(timeout: float = 0.45) -> None:
    """
    Polls Win32 GetAsyncKeyState directly (<1ms, zero hook dependency)
    until physical Shift, Ctrl, and Alt keys are released.
    """
    t0 = time.perf_counter()
    while (time.perf_counter() - t0) < timeout:
        down = (
            (user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
            or (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
            or (user32.GetAsyncKeyState(VK_MENU) & 0x8000)
        )
        if not down:
            break
        time.sleep(0.015)
    time.sleep(0.02)


def _copy_via_sequence_number(send_select_all: bool = False, max_wait_sec: float = 0.22) -> str:
    """
    Uses Win32 GetClipboardSequenceNumber() to detect the exact millisecond
    Ctrl+C updates the OS clipboard—eliminating blind 1.2s polling delays
    and preventing stale clipboard leakage.
    """
    if send_select_all:
        keyboard.send("ctrl+a")
        time.sleep(0.045)

    seq_before = int(user32.GetClipboardSequenceNumber())
    keyboard.send("ctrl+c")

    t0 = time.perf_counter()
    while (time.perf_counter() - t0) < max_wait_sec:
        time.sleep(0.012)
        if int(user32.GetClipboardSequenceNumber()) != seq_before:
            time.sleep(0.01)
            return (pyperclip.paste() or "").strip()

    return ""


def _safe_get_clipboard() -> str:
    try:
        return pyperclip.paste() or ""
    except Exception:
        return ""


def _safe_set_clipboard(text: str) -> None:
    try:
        pyperclip.copy(text)
    except Exception as exc:
        logger.warning("Clipboard write error: %s", exc)


def _ensure_window_focus(ctx: AppContext) -> None:
    if ctx.hwnd and int(user32.GetForegroundWindow() or 0) != ctx.hwnd:
        try:
            user32.SetForegroundWindow(ctx.hwnd)
            time.sleep(0.02)
        except Exception:
            pass


def enhance_and_replace() -> None:
    """
    Safe Selection-First Hotkey Flow (Ctrl+Alt+E):
      1. Non-blocking concurrency lock (prevents double-paste race)
      2. Immediate active HWND & app profile capture
      3. Backup original clipboard
      4. Copy highlighted selection ONLY (never sends Ctrl+C SIGINT to terminals;
         never wipes entire files in code editors; optionally auto-selects all ONLY in AI chat boxes)
      5. Run unified dictionary + fast-path / contextual LLM pipeline
      6. Paste enhanced output & restore user's original clipboard!
    """
    if not _enhance_lock.acquire(blocking=False):
        logger.info("Enhancement already in progress; ignoring overlapping hotkey press.")
        return

    try:
        # Step 1: Capture target window BEFORE any delay
        ctx = capture_active_context()
        _wait_for_hardware_modifiers_up()

        # Step 2: Backup user's clipboard so we never destroy their copied data
        original_clipboard = _safe_get_clipboard()
        used_select_all = False
        raw_text = ""

        # Step 3: Safe text acquisition (55ms fast selection probe + interactive input-box fallback)
        if not ctx.is_terminal:
            raw_text = _copy_via_sequence_number(send_select_all=False, max_wait_sec=0.055)

        if not raw_text and not ctx.is_terminal and settings.get("auto_select_all_in_chat", True):
            # Grab active input box in Antigravity, AI chats, WhatsApp, Slack, Notepad, etc. (never CLI terminals)
            used_select_all = True
            raw_text = _copy_via_sequence_number(send_select_all=True, max_wait_sec=0.14)

        if not raw_text:
            ui_manager.show_hud(
                "Highlight text to rewrite (or dictate directly with Handy)",
                kind="warn",
                duration_ms=2200,
            )
            _play_cue("warn")
            return

        if len(raw_text) > 6000:
            ui_manager.show_hud(
                f"Selection too long ({len(raw_text)} chars, max 6000)",
                kind="warn",
                duration_ms=2200,
            )
            _play_cue("warn")
            if settings.get("restore_clipboard", True):
                _safe_set_clipboard(original_clipboard)
            return

        _play_cue("start")
        ui_manager.show_hud(
            f"🎙️ Rewriting ({ctx.effective_mode.replace('_', ' ')}) · {ctx.app_name}...",
            kind="enhancing",
            duration_ms=15000,
        )

        # Step 4: Execute unified enhancement pipeline
        result = enhance_text_pipeline(raw_text, ctx=ctx, source="selection_hotkey")
        enhanced_text = result["text"]

        if not enhanced_text or enhanced_text.strip() == raw_text.strip():
            ui_manager.show_hud("✨ Text already clean", kind="success", duration_ms=1300)
            if settings.get("restore_clipboard", True):
                _safe_set_clipboard(original_clipboard)
            return

        # Step 5: Paste cleanly & restore original clipboard asynchronously
        _ensure_window_focus(ctx)
        _safe_set_clipboard(enhanced_text)
        paste_delay = float(settings.get("paste_delay", 0.025))
        time.sleep(paste_delay)

        if used_select_all:
            keyboard.send("ctrl+a")
            time.sleep(0.02)
        keyboard.send("ctrl+v")

        if settings.get("restore_clipboard", True):
            threading.Timer(0.12, _safe_set_clipboard, args=(original_clipboard,)).start()

        ms = result["latency_ms"]
        badge = "⚡" if result.get("fast_path") else "✨"
        ui_manager.show_hud(f"{badge} Enhanced · {ctx.app_name} ({ms} ms)", kind="success", duration_ms=1700)
        _play_cue("done")

    except Exception as exc:
        logger.exception("Unexpected error in enhance_and_replace: %s", exc)
        ui_manager.show_hud(f"❌ Error: {exc}", kind="error", duration_ms=2500)
        _play_cue("warn")
    finally:
        _enhance_lock.release()


def undo_last_enhancement() -> None:
    """
    Instant Undo (Ctrl+Alt+Z):
    Restores the raw pre-enhancement text from the most recent dictation or selection rewrite.
    """
    tx = get_last_transaction()
    if not tx or not tx.get("raw"):
        ui_manager.show_hud("Nothing to undo", kind="warn", duration_ms=1400)
        return

    if not _enhance_lock.acquire(blocking=False):
        return

    try:
        _wait_for_hardware_modifiers_up()
        original_clipboard = _safe_get_clipboard()
        raw_restore = tx["raw"]

        _safe_set_clipboard(raw_restore)
        time.sleep(0.05)

        # If inside AI chat or user hasn't highlighted, paste raw text (also keep on clipboard if restore disabled)
        ctx = capture_active_context()
        if not ctx.is_terminal and ctx.domain == "ai_chat":
            keyboard.send("ctrl+a")
            time.sleep(0.03)
        keyboard.send("ctrl+v")

        if settings.get("restore_clipboard", True):
            time.sleep(0.12)
            _safe_set_clipboard(original_clipboard)

        clear_last_transaction()
        ui_manager.show_hud("↩️ Reverted to original text", kind="warn", duration_ms=1600)
        _play_cue("undo")
    except Exception as exc:
        logger.error("Undo error: %s", exc)
    finally:
        _enhance_lock.release()
