"""
win_hotkeys.py — Hybrid Win32 Global Hotkey Manager.
  - Standard key chords (e.g. 'ctrl+alt+z') -> Native Win32 RegisterHotKey()
  - Side-specific modifier-only chords (e.g. 'right shift+left ctrl') -> Lightweight WH_KEYBOARD_LL hook
    tracking exact left/right virtual keys (never collides with Handy's 'left ctrl+left shift').
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import queue
import threading
import time
from typing import Callable

from config import logger

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_APP_REBIND = 0x8001

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Side-specific modifier virtual keys
SIDE_SPECIFIC_MOD_VK: dict[str, int] = {
    "left shift": 0xA0,
    "lshift": 0xA0,
    "right shift": 0xA1,
    "rshift": 0xA1,
    "left ctrl": 0xA2,
    "lctrl": 0xA2,
    "left control": 0xA2,
    "right ctrl": 0xA3,
    "rctrl": 0xA3,
    "right control": 0xA3,
    "left alt": 0xA4,
    "lalt": 0xA4,
    "right alt": 0xA5,
    "ralt": 0xA5,
    "left win": 0x5B,
    "right win": 0x5C,
}
ALL_MOD_VKS = frozenset(SIDE_SPECIFIC_MOD_VK.values())

GENERIC_MOD_TOKENS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "super": MOD_WIN,
    "meta": MOD_WIN,
}

VK_MAP: dict[str, int] = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "pause": 0x13,
    "capslock": 0x14,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
    ";": 0xBA,
    "=": 0xBB,
    ",": 0xBC,
    "-": 0xBD,
    ".": 0xBE,
    "/": 0xBF,
    "`": 0xC0,
    "[": 0xDB,
    "\\": 0xDC,
    "]": 0xDD,
    "'": 0xDE,
}
for _ch_code in range(ord("a"), ord("z") + 1):
    VK_MAP[chr(_ch_code)] = ord(chr(_ch_code).upper())
for _dig_code in range(ord("0"), ord("9") + 1):
    VK_MAP[chr(_dig_code)] = _dig_code
for _fn in range(1, 25):
    VK_MAP[f"f{_fn}"] = 0x70 + (_fn - 1)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL


def is_modifier_chord(combo: str) -> bool:
    """True when every token in `combo` is a modifier key (e.g. 'right shift+left ctrl')."""
    if not combo or not combo.strip():
        return False
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        return False
    return all(p in SIDE_SPECIFIC_MOD_VK or p in GENERIC_MOD_TOKENS for p in parts)


def parse_modifier_chord(combo: str) -> frozenset[int]:
    """
    Parses a side-specific modifier-only chord (e.g. 'right shift+left ctrl')
    into a frozenset of Win32 virtual-key codes ({0xA1, 0xA2}).
    """
    if not combo or not combo.strip():
        raise ValueError("Empty modifier chord")
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    vks: set[int] = set()
    for p in parts:
        if p in SIDE_SPECIFIC_MOD_VK:
            vks.add(SIDE_SPECIFIC_MOD_VK[p])
        elif p in GENERIC_MOD_TOKENS:
            raise ValueError(
                f"Generic modifier '{p}' in '{combo}' is ambiguous; use side-specific names like 'right shift+left ctrl'."
            )
        else:
            raise ValueError(f"Non-modifier token '{p}' in modifier chord '{combo}'")
    if len(vks) < 2:
        raise ValueError(f"Modifier chord '{combo}' must contain at least 2 distinct side-specific modifiers.")
    return frozenset(vks)


def parse_hotkey_string(combo: str) -> tuple[int, int]:
    """
    Converts standard hotkey string (e.g. 'ctrl+alt+e', 'ctrl+alt+z', 'f8')
    into Win32 (fsModifiers, vk) tuple. Raises ValueError if invalid or modifier-only.
    """
    if not combo or not combo.strip():
        raise ValueError("Empty hotkey string")

    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    mods = MOD_NOREPEAT
    vk = 0

    for part in parts:
        if part in ("ctrl", "control", "left ctrl", "right ctrl", "lctrl", "rctrl", "left control", "right control"):
            mods |= MOD_CONTROL
        elif part in ("alt", "left alt", "right alt", "lalt", "ralt"):
            mods |= MOD_ALT
        elif part in ("shift", "left shift", "right shift", "lshift", "rshift"):
            mods |= MOD_SHIFT
        elif part in ("win", "windows", "super", "meta", "left win", "right win"):
            mods |= MOD_WIN
        elif part in VK_MAP:
            if vk != 0:
                raise ValueError(f"Multiple primary keys in hotkey '{combo}'")
            vk = VK_MAP[part]
        else:
            raise ValueError(f"Unsupported key token '{part}' in '{combo}'")

    if vk == 0:
        raise ValueError(
            f"Modifier-only chord '{combo}' requires WH_KEYBOARD_LL handler (use side-specific names like 'right shift+left ctrl')."
        )
    return mods, vk


class Win32HotkeyManager:
    """Thread-affine hybrid RegisterHotKey + WH_KEYBOARD_LL pump with live runtime rebinding."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._ready = threading.Event()
        self._cmd_queue: queue.Queue[dict[str, tuple[str, Callable[[], None]]]] = queue.Queue()
        self._status_lock = threading.Lock()
        self._statuses: dict[str, tuple[bool, str]] = {}
        self._active_ids: dict[int, Callable[[], None]] = {}

        # Low-level hook state for side-specific modifier chords
        self._hook_handle: wintypes.HHOOK | None = None
        self._hook_proc_ref: HOOKPROC | None = None
        self._mod_chords: list[tuple[frozenset[int], Callable[[], None], str]] = []
        self._pressed_mods: set[int] = set()
        self._armed_chords: set[frozenset[int]] = set()
        self._last_chord_fire: float = 0.0

    def start(self, bindings: dict[str, tuple[str, Callable[[], None]]]) -> dict[str, tuple[bool, str]]:
        if self._thread and self._thread.is_alive():
            return self.update_bindings(bindings)

        self._ready.clear()
        self._cmd_queue.put(bindings)
        self._thread = threading.Thread(target=self._pump_loop, name="Win32HotkeyPump", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)
        return self.get_statuses()

    def update_bindings(
        self, bindings: dict[str, tuple[str, Callable[[], None]]]
    ) -> dict[str, tuple[bool, str]]:
        if not self._thread or not self._thread.is_alive() or not self._thread_id:
            return self.start(bindings)

        done_evt = threading.Event()
        self._cmd_queue.put(bindings)
        self._rebind_done = done_evt
        user32.PostThreadMessageW(self._thread_id, WM_APP_REBIND, 0, 0)
        done_evt.wait(timeout=2.0)
        return self.get_statuses()

    def stop(self) -> None:
        if self._thread and self._thread.is_alive() and self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(timeout=1.5)

    def get_statuses(self) -> dict[str, tuple[bool, str]]:
        with self._status_lock:
            return dict(self._statuses)

    def _uninstall_hook(self) -> None:
        if self._hook_handle:
            user32.UnhookWindowsHookEx(self._hook_handle)
            self._hook_handle = None
        self._pressed_mods.clear()
        self._armed_chords.clear()

    def _install_hook(self) -> bool:
        if self._hook_handle:
            return True

        def _ll_callback(nCode: int, wParam: wintypes.WPARAM, lParam: wintypes.LPARAM) -> int:
            if nCode >= 0 and self._mod_chords:
                kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = int(kb.vkCode)
                if vk in ALL_MOD_VKS:
                    # Stateless hardware query via GetAsyncKeyState (impossible to get stuck!)
                    down_now = {m for m in ALL_MOD_VKS if (user32.GetAsyncKeyState(m) & 0x8000)}
                    if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        down_now.add(vk)
                        for chord_vks, cb, _name in self._mod_chords:
                            if down_now == chord_vks and chord_vks not in self._armed_chords:
                                now = time.monotonic()
                                if now - self._last_chord_fire > 0.35:
                                    self._last_chord_fire = now
                                    self._armed_chords.add(chord_vks)
                                    threading.Thread(target=cb, name="ModChordWorker", daemon=True).start()
                    elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                        down_now.discard(vk)
                        for chord_vks in list(self._armed_chords):
                            if not chord_vks.issubset(down_now):
                                self._armed_chords.discard(chord_vks)
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        self._hook_proc_ref = HOOKPROC(_ll_callback)
        h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc_ref, None, 0)
        if not h:
            err = ctypes.get_last_error()
            logger.error("Failed to install WH_KEYBOARD_LL hook: err=%d", err)
            return False
        self._hook_handle = h
        return True

    def _apply_bindings_on_pump_thread(
        self, bindings: dict[str, tuple[str, Callable[[], None]]]
    ) -> None:
        for hk_id in list(self._active_ids.keys()):
            user32.UnregisterHotKey(None, hk_id)
        self._active_ids.clear()
        self._mod_chords.clear()
        self._uninstall_hook()

        new_statuses: dict[str, tuple[bool, str]] = {}
        next_id = 101

        for name, (combo, callback) in bindings.items():
            if not combo or not combo.strip():
                new_statuses[name] = (False, "Disabled")
                continue

            if is_modifier_chord(combo):
                try:
                    chord_vks = parse_modifier_chord(combo)
                except ValueError as exc:
                    new_statuses[name] = (False, str(exc))
                    logger.warning("Invalid modifier chord for %s (%s): %s", name, combo, exc)
                    continue
                self._mod_chords.append((chord_vks, callback, name))
                new_statuses[name] = (True, f"Active LL-Hook ({combo.upper()})")
                logger.info("Registered side-specific modifier chord: %s -> %s (%s)", name, combo.upper(), sorted(chord_vks))
                continue

            try:
                mods, vk = parse_hotkey_string(combo)
            except ValueError as exc:
                new_statuses[name] = (False, str(exc))
                logger.warning("Invalid hotkey for %s (%s): %s", name, combo, exc)
                continue

            ok = bool(user32.RegisterHotKey(None, next_id, mods, vk))
            if ok:
                self._active_ids[next_id] = callback
                new_statuses[name] = (True, f"Active ({combo.upper()})")
                logger.info("Win32 RegisterHotKey succeeded: %s -> %s (id=%d)", name, combo.upper(), next_id)
                next_id += 1
            else:
                err = ctypes.get_last_error()
                msg = f"Conflict on {combo.upper()} (Win32 err {err})"
                new_statuses[name] = (False, msg)
                logger.warning("Win32 RegisterHotKey failed for %s (%s): err=%d", name, combo, err)

        if self._mod_chords:
            if not self._install_hook():
                for _vks, _cb, name in self._mod_chords:
                    new_statuses[name] = (False, "Failed to install WH_KEYBOARD_LL hook")

        with self._status_lock:
            self._statuses = new_statuses

    def _pump_loop(self) -> None:
        self._thread_id = int(kernel32.GetCurrentThreadId())
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        try:
            initial = self._cmd_queue.get_nowait()
            self._apply_bindings_on_pump_thread(initial)
        except queue.Empty:
            pass
        finally:
            self._ready.set()

        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break

            if msg.message == WM_HOTKEY:
                hk_id = int(msg.wParam)
                cb = self._active_ids.get(hk_id)
                if cb:
                    threading.Thread(target=cb, name=f"HotkeyWorker-{hk_id}", daemon=True).start()
            elif msg.message == WM_APP_REBIND:
                while not self._cmd_queue.empty():
                    try:
                        b = self._cmd_queue.get_nowait()
                        self._apply_bindings_on_pump_thread(b)
                    except queue.Empty:
                        break
                done_evt = getattr(self, "_rebind_done", None)
                if done_evt:
                    done_evt.set()

        for hk_id in list(self._active_ids.keys()):
            user32.UnregisterHotKey(None, hk_id)
        self._active_ids.clear()
        self._uninstall_hook()


hotkey_manager = Win32HotkeyManager()
