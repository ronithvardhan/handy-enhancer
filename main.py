"""
main.py — Handy Enhancer v2.0 System Tray & Daemon Entrypoint.

Features:
  - Fixed Win32 single-instance mutex (use_last_error=True)
  - Embedded Zero-Click OpenAI Proxy for Handy v0.9.7 (127.0.0.1:11435/v1)
  - Native Win32 RegisterHotKey global hotkeys (Ctrl+Alt+E Enhance, Ctrl+Alt+Z Undo)
  - Background GPU VRAM warmup at startup (keep_alive=-1, zero cold-boot lag)
  - Single-threaded Floating Dark HUD + Minimalist Control Center GUI
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from PIL import Image, ImageDraw
import pystray

from config import APP_VERSION, BASE_DIR, logger, settings
from enhancer import enhance_and_replace, set_tray_icon, undo_last_enhancement
from hud import ui_manager
from local_proxy import set_proxy_callbacks, start_local_proxy, stop_local_proxy
from ollama_client import is_ollama_running, warmup_model
from settings_ui import open_control_center, set_on_settings_saved
from win_hotkeys import hotkey_manager

_enabled = True
_mutex_handle = None
_tray_icon_ref: pystray.Icon | None = None


def acquire_single_instance_mutex() -> bool:
    """
    Properly checks Win32 ERROR_ALREADY_EXISTS (183) via use_last_error=True.
    Fixes Bug #6 where ctypes.windll.kernel32.GetLastError() always returned 0.
    """
    global _mutex_handle
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ctypes.set_last_error(0)
    _mutex_handle = kernel32.CreateMutexW(None, False, "HandyEnhancerSingleInstanceMutex")
    err = ctypes.get_last_error()
    if err == 183:  # ERROR_ALREADY_EXISTS
        logger.info("Another Handy Enhancer instance is already running (mutex err=183). Exiting.")
        return False
    return True


def _create_icon_image(enabled: bool = True) -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    bg_color = (46, 204, 113) if enabled else (127, 132, 156)
    draw.ellipse([4, 4, size - 4, size - 4], fill=bg_color)

    mic_color = (255, 255, 255)
    mic_x = size // 2
    draw.rounded_rectangle([mic_x - 6, 14, mic_x + 6, 34], radius=4, fill=mic_color)
    draw.arc([mic_x - 12, 24, mic_x + 12, 46], start=0, end=180, fill=mic_color, width=2)
    draw.line([mic_x, 46, mic_x, 52], fill=mic_color, width=2)
    draw.line([mic_x - 6, 52, mic_x + 6, 52], fill=mic_color, width=2)
    return img


def _on_enhance_hotkey() -> None:
    if not _enabled:
        logger.debug("Enhance hotkey ignored because enhancer is paused.")
        return
    enhance_and_replace()


def _on_undo_hotkey() -> None:
    if not _enabled:
        return
    undo_last_enhancement()


def _refresh_runtime_bindings() -> None:
    hk_enhance = str(settings.get("hotkey_enhance", "ctrl+alt+e"))
    hk_undo = str(settings.get("hotkey_undo", "ctrl+alt+z"))
    statuses = hotkey_manager.update_bindings(
        {
            "enhance": (hk_enhance, _on_enhance_hotkey),
            "undo": (hk_undo, _on_undo_hotkey),
        }
    )
    for name, (ok, desc) in statuses.items():
        if not ok and desc != "Disabled":
            ui_manager.show_hud(f"⚠️ Hotkey {name}: {desc}", kind="warn", duration_ms=3000)

    if _tray_icon_ref is not None:
        model = settings.get("ollama_model", "qwen2.5:3b")
        mode = settings.get("active_mode", "auto")
        state = "Ready" if _enabled else "Paused"
        _tray_icon_ref.title = f"Handy Enhancer v{APP_VERSION} ({model} · {mode}) — {state}"


def _ensure_ollama_started() -> None:
    if is_ollama_running():
        return

    # Check if Ollama process is already booting (prevents spawning duplicate `ollama app.exe` bind-loops!)
    import psutil
    already_booting = False
    for proc in psutil.process_iter(["name"]):
        try:
            pname = (proc.info.get("name") or "").lower()
            if pname in ("ollama.exe", "ollama app.exe"):
                already_booting = True
                break
        except Exception:
            continue

    if not already_booting:
        logger.info("Ollama not running; launching single background instance...")
        local_app = os.environ.get("LOCALAPPDATA", "")
        ollama_exe_path = os.path.join(local_app, "Programs", "Ollama", "ollama.exe")
        ollama_app_path = os.path.join(local_app, "Programs", "Ollama", "ollama app.exe")
        env = os.environ.copy()
        # Read custom models dir configured inside Ollama Desktop's db.sqlite if present
        db_path = os.path.join(local_app, "Ollama", "db.sqlite")
        if "OLLAMA_MODELS" not in env and os.path.exists(db_path):
            try:
                import sqlite3
                conn = sqlite3.connect(db_path)
                row = conn.execute("SELECT models_path FROM settings LIMIT 1").fetchone()
                conn.close()
                if row and row[0] and os.path.exists(str(row[0])):
                    env["OLLAMA_MODELS"] = str(row[0])
            except Exception:
                pass
        try:
            if ollama_exe_path and os.path.exists(ollama_exe_path):
                subprocess.Popen(
                    [ollama_exe_path, "serve"],
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            elif ollama_app_path and os.path.exists(ollama_app_path):
                subprocess.Popen([ollama_app_path], env=env, creationflags=subprocess.DETACHED_PROCESS)
            else:
                subprocess.Popen(
                    ["ollama", "serve"],
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
        except Exception as exc:
            logger.warning("Could not auto-start Ollama: %s", exc)
            return
    else:
        logger.info("Ollama process detected booting; waiting for HTTP port 11434...")

    for _ in range(15):
        if is_ollama_running():
            break
        time.sleep(1.0)


# ──────────────────────────────────────────────
#  Tray Menu Callbacks
# ──────────────────────────────────────────────
def _set_enabled_state(target: bool | None = None) -> bool:
    global _enabled
    _enabled = (not _enabled) if target is None else bool(target)
    if _tray_icon_ref is not None:
        _tray_icon_ref.icon = _create_icon_image(_enabled)
    state = "Enabled" if _enabled else "Paused"
    ui_manager.show_hud(
        f"{'🟢' if _enabled else '⏸️'} Handy Enhancer {state}",
        kind="success" if _enabled else "warn",
        duration_ms=1300,
    )
    _refresh_runtime_bindings()
    return _enabled


def _toggle_enabled(icon: pystray.Icon, _item) -> None:
    _set_enabled_state(None)


def _set_mode(mode_key: str):
    def _handler(_icon, _item) -> None:
        settings.set("active_mode", mode_key, persist=True)
        _refresh_runtime_bindings()
        ui_manager.show_hud(f"🎯 Mode: {mode_key.replace('_', ' ').title()}", kind="enhancing", duration_ms=1400)
    return _handler


def _is_mode_checked(mode_key: str):
    return lambda _item: settings.get("active_mode", "auto") == mode_key


def _open_dashboard(_icon=None, _item=None) -> None:
    port = int(settings.get("proxy_port", 11435))
    webbrowser.open(f"http://127.0.0.1:{port}/dashboard")


def _quit_app(icon: pystray.Icon, _item) -> None:
    logger.info("Shutting down Handy Enhancer v2.0.")
    hotkey_manager.stop()
    stop_local_proxy()
    ui_manager.stop()
    icon.stop()


def main() -> None:
    global _tray_icon_ref

    if not acquire_single_instance_mutex():
        sys.exit(0)

    logger.info("=== Handy Enhancer v%s starting ===", APP_VERSION)

    # 1. Start single-threaded HUD & Tkinter manager
    ui_manager.start()
    set_on_settings_saved(_refresh_runtime_bindings)

    # 2. Ensure Ollama is alive & trigger background GPU VRAM warmup immediately
    _ensure_ollama_started()
    threading.Thread(target=warmup_model, name="VRAMWarmup", daemon=True).start()

    # 3. Start Local Zero-Click OpenAI Proxy for Handy v0.9.7 (127.0.0.1:11435/v1)
    if settings.get("enable_handy_proxy", True):
        set_proxy_callbacks(
            is_enabled_fn=lambda: _enabled,
            hud_notify_fn=ui_manager.show_hud,
            toggle_enabled_fn=_set_enabled_state,
        )
        start_local_proxy()

    # 4. Register native Win32 global hotkeys
    hk_enhance = str(settings.get("hotkey_enhance", "ctrl+alt+e"))
    hk_undo = str(settings.get("hotkey_undo", "ctrl+alt+z"))
    statuses = hotkey_manager.start(
        {
            "enhance": (hk_enhance, _on_enhance_hotkey),
            "undo": (hk_undo, _on_undo_hotkey),
        }
    )

    # 5. Build System Tray Menu
    mode_submenu = pystray.Menu(
        pystray.MenuItem("Auto (Detect Active App)", _set_mode("auto"), checked=_is_mode_checked("auto"), radio=True),
        pystray.MenuItem("Clean Dictation (Wispr Style)", _set_mode("clean_dictation"), checked=_is_mode_checked("clean_dictation"), radio=True),
        pystray.MenuItem("Prompt Architect (IDE / AI)", _set_mode("prompt_architect"), checked=_is_mode_checked("prompt_architect"), radio=True),
        pystray.MenuItem("Structured Notes (Markdown)", _set_mode("structured_notes"), checked=_is_mode_checked("structured_notes"), radio=True),
    )

    menu = pystray.Menu(
        pystray.MenuItem(
            text=lambda _item: "✅ Enabled" if _enabled else "⏸️ Paused",
            action=_toggle_enabled,
            default=True,
        ),
        pystray.MenuItem("🌐 Open Dashboard (24h Log & Playground)", _open_dashboard),
        pystray.MenuItem("⚙️ Control Center", lambda _i, _m: open_control_center()),
        pystray.MenuItem("🎯 Intent Mode", mode_submenu),
        pystray.MenuItem("↩️ Undo Last Enhancement", lambda _i, _m: threading.Thread(target=undo_last_enhancement, daemon=True).start()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", _quit_app),
    )

    model = settings.get("ollama_model", "qwen2.5:3b")
    icon = pystray.Icon(
        name="handy-enhancer-v3",
        icon=_create_icon_image(True),
        title=f"Handy Enhancer v{APP_VERSION} ({model}) — Ready",
        menu=menu,
    )
    _tray_icon_ref = icon
    set_tray_icon(icon)

    enh_ok, enh_desc = statuses.get("enhance", (False, ""))
    if enh_ok:
        ui_manager.show_hud(f"🎙️ Handy Enhancer v{APP_VERSION} Ready ({hk_enhance.upper()})", kind="success", duration_ms=2000)
    else:
        ui_manager.show_hud(f"⚠️ Hotkey Warning: {enh_desc}", kind="warn", duration_ms=3200)

    icon.run()


if __name__ == "__main__":
    err_log = os.path.join(BASE_DIR, "startup_error.log")
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        with open(err_log, "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        raise
