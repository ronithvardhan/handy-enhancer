"""
test_hotkey.py — Interactive Win32 RegisterHotKey Diagnostic Tool for Handy Enhancer v2.0.
Run in terminal: .\venv\Scripts\python.exe test_hotkey.py
"""

from __future__ import annotations

import time
from config import settings
from win_hotkeys import hotkey_manager

hk_enhance = settings.get("hotkey_enhance", "ctrl+alt+e")
hk_undo = settings.get("hotkey_undo", "ctrl+alt+z")

print("=" * 60)
print("Handy Enhancer v2.0 — Win32 RegisterHotKey Diagnostic")
print(f"  Enhance Hotkey : {hk_enhance.upper()}")
print(f"  Undo Hotkey    : {hk_undo.upper()}")
print("Press Ctrl+C in this terminal to exit.")
print("=" * 60)

statuses = hotkey_manager.start(
    {
        "enhance": (hk_enhance, lambda: print(f"\n[SUCCESS] Win32 WM_HOTKEY fired: {hk_enhance.upper()}!\n")),
        "undo": (hk_undo, lambda: print(f"\n[SUCCESS] Win32 WM_HOTKEY fired: {hk_undo.upper()}!\n")),
    }
)
for name, (ok, desc) in statuses.items():
    print(f"  [{ 'OK' if ok else 'FAIL' }] {name}: {desc}")

try:
    while True:
        time.sleep(0.5)
except KeyboardInterrupt:
    hotkey_manager.stop()
    print("\nExited cleanly.")
