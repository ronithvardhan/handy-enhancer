"""
enhancer.py — Milestone 3
Reads clipboard → sends to Ollama → replaces clipboard → simulates Ctrl+A, Ctrl+V
"""

import time
import pyperclip
import keyboard

from ollama_client import enhance_prompt, is_ollama_running
from prompt_templates import AI_CHAT_ENHANCER
from config import PASTE_DELAY


def enhance_and_replace():
    """
    Main enhancement flow:
      1. Select all text in the active input (Ctrl+A)
      2. Copy it to clipboard (Ctrl+C)
      3. Read clipboard to get the raw transcription
      4. Send to Ollama for enhancement
      5. Write enhanced text back to clipboard
      6. Paste over the still-selected text (Ctrl+V)
    """

    # --- Guard: Ollama must be running ---
    if not is_ollama_running():
        print("[ERROR] Ollama is not running. Start it with: ollama serve")
        _notify("❌ Handy Enhancer: Ollama not running!")
        return

    # --- Step 1: Grab text from the active input ---
    # Save whatever was in the clipboard before we touch it
    old_clipboard = pyperclip.paste()

    keyboard.send("ctrl+a")     # select all text in the focused input
    time.sleep(0.05)
    keyboard.send("ctrl+c")     # copy selection to clipboard
    time.sleep(0.15)            # give OS time to update clipboard

    raw_text = pyperclip.paste().strip()

    if not raw_text:
        print("[WARN] No text found in active input — nothing to enhance.")
        _notify("⚠️ No text to enhance.")
        # Restore original clipboard
        pyperclip.copy(old_clipboard)
        return

    print(f"[INFO] Raw text ({len(raw_text)} chars): {raw_text[:80]}...")

    # --- Step 2: Enhance via Ollama ---
    _notify("⏳ Enhancing prompt...")
    enhanced_text = enhance_prompt(raw_text, system_prompt=AI_CHAT_ENHANCER)

    if enhanced_text == raw_text:
        print("[WARN] Enhancement returned original text — no replacement made.")
        _notify("⚠️ Enhancement failed — original text kept.")
        pyperclip.copy(old_clipboard)
        return

    print(f"[INFO] Enhanced ({len(enhanced_text)} chars): {enhanced_text[:80]}...")

    # --- Step 3: Write enhanced text to clipboard and paste ---
    pyperclip.copy(enhanced_text)
    time.sleep(PASTE_DELAY)

    # Text is still selected from Step 1's Ctrl+A, so Ctrl+V replaces it
    keyboard.send("ctrl+v")

    print("[OK] Enhanced prompt pasted successfully.")
    _notify("✅ Prompt enhanced!")


# --- Tray notification support ---
_tray_icon = None


def set_tray_icon(icon):
    """Called by main.py to pass the tray icon reference for notifications."""
    global _tray_icon
    _tray_icon = icon


def _notify(message: str):
    """
    Show a Windows tray balloon notification if the tray icon is available,
    otherwise fall back to console output.
    """
    print(f"[NOTIFY] {message}")
    if _tray_icon is not None:
        try:
            _tray_icon.notify(message, title="Handy Enhancer")
        except Exception:
            pass  # silently ignore if notification fails


# --- Quick standalone test ---
if __name__ == "__main__":
    print("=== Handy Enhancer — Manual Test ===")
    print("Copy some raw voice text to your clipboard, then press Enter...")
    input()
    enhance_and_replace()
