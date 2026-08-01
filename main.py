"""
main.py — Handy Enhancer (Milestone 5)

System tray app with global hotkey.
  - Tray icon with right-click menu (Enable/Disable, Quit)
  - Balloon toast notifications on Windows
  - Ctrl+Shift+E triggers enhancement from any app

Usage:
    cd ~/handy-enhancer
    .\\venv\\Scripts\\Activate
    python main.py
"""

import sys
import threading
import keyboard
from PIL import Image, ImageDraw, ImageFont
import pystray

from config import HOTKEY, OLLAMA_MODEL
from enhancer import enhance_and_replace, set_tray_icon
from ollama_client import is_ollama_running


# ──────────────────────────────────────────────
#  State
# ──────────────────────────────────────────────
_enabled = True       # Toggle: hotkey active or paused


# ──────────────────────────────────────────────
#  Tray Icon Image (generated with Pillow)
# ──────────────────────────────────────────────
def _create_icon_image(enabled: bool = True) -> Image.Image:
    """
    Generate a small 64×64 tray icon.
    Green mic icon when enabled, grey when disabled.
    """
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Background circle
    bg_color = (46, 204, 113) if enabled else (149, 165, 166)  # green / grey
    draw.ellipse([4, 4, size - 4, size - 4], fill=bg_color)

    # Microphone body (simple rectangle)
    mic_color = (255, 255, 255)
    mic_x = size // 2
    draw.rounded_rectangle(
        [mic_x - 6, 14, mic_x + 6, 34],
        radius=4, fill=mic_color
    )
    # Mic arc (half-circle below)
    draw.arc(
        [mic_x - 12, 24, mic_x + 12, 46],
        start=0, end=180, fill=mic_color, width=2
    )
    # Mic stand
    draw.line([mic_x, 46, mic_x, 52], fill=mic_color, width=2)
    draw.line([mic_x - 6, 52, mic_x + 6, 52], fill=mic_color, width=2)

    return img


# ──────────────────────────────────────────────
#  Hotkey Handler
# ──────────────────────────────────────────────
def _on_hotkey():
    """Fires on Ctrl+Shift+E — runs enhancement in a thread if enabled."""
    if not _enabled:
        print("[INFO] Hotkey pressed but enhancer is disabled.")
        return
    thread = threading.Thread(target=enhance_and_replace, daemon=True)
    thread.start()


# ──────────────────────────────────────────────
#  Tray Menu Actions
# ──────────────────────────────────────────────
def _toggle_enabled(icon, item):
    """Toggle the enhancer on/off from the tray menu."""
    global _enabled
    _enabled = not _enabled
    icon.icon = _create_icon_image(_enabled)
    state = "ENABLED" if _enabled else "DISABLED"
    print(f"[INFO] Enhancer {state}")
    icon.notify(f"Enhancer {state}", title="Handy Enhancer")


def _quit_app(icon, item):
    """Cleanly shut down the tray app."""
    print("[INFO] Shutting down Handy Enhancer. Bye! 👋")
    keyboard.unhook_all()
    icon.stop()


# ──────────────────────────────────────────────
#  Keyboard Listener (runs in background thread)
# ──────────────────────────────────────────────
def _start_hotkey_listener():
    """Register global hotkey and block in a daemon thread."""
    keyboard.add_hotkey(HOTKEY, _on_hotkey, suppress=False)
    print(f"  ⌨️  Hotkey registered: {HOTKEY.upper()}")
    keyboard.wait()  # blocks this thread forever


# ──────────────────────────────────────────────
#  Entry Point
# ──────────────────────────────────────────────
def main():
    # --- Startup checks ---
    print("=" * 50)
    print("  🎙️  Handy Enhancer — Tray App")
    print("=" * 50)
    print()

    if is_ollama_running():
        print(f"  ✅ Ollama is running (model: {OLLAMA_MODEL})")
    else:
        print("  ❌ Ollama is NOT running!")
        print("     Start it with: ollama serve")
        print("     Then restart this app.")
        sys.exit(1)

    # --- Start hotkey listener in background thread ---
    hotkey_thread = threading.Thread(target=_start_hotkey_listener, daemon=True)
    hotkey_thread.start()

    # --- Build tray menu ---
    menu = pystray.Menu(
        pystray.MenuItem(
            text=lambda item: "✅ Enabled" if _enabled else "❌ Disabled",
            action=_toggle_enabled,
            default=True,     # double-click tray icon toggles
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", _quit_app),
    )

    # --- Create tray icon ---
    icon = pystray.Icon(
        name="handy-enhancer",
        icon=_create_icon_image(True),
        title="Handy Enhancer — Ready",
        menu=menu,
    )

    # Pass icon to enhancer for balloon notifications
    set_tray_icon(icon)

    print()
    print("  🟢 Running in system tray. Right-click icon for menu.")
    print("  Press Ctrl+Shift+E after Handy pastes to enhance.")
    print("=" * 50)

    # --- Run tray (blocks main thread) ---
    icon.run()


if __name__ == "__main__":
    main()
