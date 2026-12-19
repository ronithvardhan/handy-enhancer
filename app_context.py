"""
app_context.py — Sub-3ms Win32 Foreground Application, Window Title & Intent Mode Profiler.
Fixes Bug #13 (missing modern IDEs/AI apps, ignored window titles, late focus capture).
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import re
import psutil

from config import settings

# Process -> (domain, friendly_name, default_mode, is_terminal)
PROCESS_PROFILE_MAP: dict[str, tuple[str, str, str, bool]] = {
    # AI IDEs & Code Editors
    "antigravity.exe": ("coding", "Antigravity IDE", "prompt_architect", False),
    "cursor.exe": ("coding", "Cursor IDE", "prompt_architect", False),
    "windsurf.exe": ("coding", "Windsurf IDE", "prompt_architect", False),
    "code.exe": ("coding", "VS Code", "prompt_architect", False),
    "zed.exe": ("coding", "Zed Editor", "prompt_architect", False),
    "pycharm64.exe": ("coding", "PyCharm", "prompt_architect", False),
    "idea64.exe": ("coding", "IntelliJ IDEA", "prompt_architect", False),
    "devenv.exe": ("coding", "Visual Studio", "prompt_architect", False),
    "sublime_text.exe": ("coding", "Sublime Text", "clean_dictation", False),

    # Terminals (is_terminal=True -> never send blind Ctrl+C SIGINT!)
    "windowsterminal.exe": ("coding", "Windows Terminal", "prompt_architect", True),
    "cmd.exe": ("coding", "Command Prompt", "clean_dictation", True),
    "powershell.exe": ("coding", "PowerShell", "clean_dictation", True),
    "pwsh.exe": ("coding", "PowerShell 7", "clean_dictation", True),
    "wezterm-gui.exe": ("coding", "WezTerm", "prompt_architect", True),
    "alacritty.exe": ("coding", "Alacritty", "prompt_architect", True),
    "mintty.exe": ("coding", "Git Bash", "clean_dictation", True),

    # Native AI Desktop Clients
    "claude.exe": ("ai_chat", "Claude Desktop", "prompt_architect", False),
    "chatgpt.exe": ("ai_chat", "ChatGPT Desktop", "prompt_architect", False),
    "perplexity.exe": ("ai_chat", "Perplexity", "prompt_architect", False),

    # Notes & Documentation
    "obsidian.exe": ("notes", "Obsidian", "structured_notes", False),
    "notion.exe": ("notes", "Notion", "structured_notes", False),
    "onenote.exe": ("notes", "OneNote", "structured_notes", False),
    "winword.exe": ("notes", "Microsoft Word", "clean_dictation", False),
    "notepad.exe": ("notes", "Notepad", "clean_dictation", False),

    # Team & Personal Communication
    "slack.exe": ("communication", "Slack", "clean_dictation", False),
    "discord.exe": ("communication", "Discord", "clean_dictation", False),
    "whatsapp.root.exe": ("communication", "WhatsApp", "clean_dictation", False),
    "whatsapp.exe": ("communication", "WhatsApp", "clean_dictation", False),
    "telegram.exe": ("communication", "Telegram", "clean_dictation", False),
    "teams.exe": ("communication", "Microsoft Teams", "clean_dictation", False),
    "ms-teams.exe": ("communication", "Microsoft Teams", "clean_dictation", False),
    "outlook.exe": ("communication", "Outlook", "clean_dictation", False),
    "olk.exe": ("communication", "Outlook", "clean_dictation", False),
}

BROWSER_PROCESSES = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "arc.exe",
    "vivaldi.exe",
    "zen.exe",
}

# Browser tab keyword -> (domain, friendly_label, default_mode)
BROWSER_TITLE_RULES: list[tuple[str, str, str, str]] = [
    ("chatgpt", "ai_chat", "ChatGPT", "prompt_architect"),
    ("claude", "ai_chat", "Claude", "prompt_architect"),
    ("gemini", "ai_chat", "Google Gemini", "prompt_architect"),
    ("ai studio", "ai_chat", "Google AI Studio", "prompt_architect"),
    ("perplexity", "ai_chat", "Perplexity", "prompt_architect"),
    ("deepseek", "ai_chat", "DeepSeek", "prompt_architect"),
    ("grok", "ai_chat", "Grok", "prompt_architect"),
    ("copilot", "ai_chat", "Copilot", "prompt_architect"),
    ("poe", "ai_chat", "Poe", "prompt_architect"),
    ("v0", "ai_chat", "v0.dev", "prompt_architect"),
    ("bolt.new", "ai_chat", "Bolt.new", "prompt_architect"),
    ("lovable", "ai_chat", "Lovable", "prompt_architect"),
    ("github", "coding", "GitHub", "clean_dictation"),
    ("colab", "coding", "Google Colab", "prompt_architect"),
    ("notion", "notes", "Notion Web", "structured_notes"),
    ("google docs", "notes", "Google Docs", "clean_dictation"),
    ("overleaf", "notes", "Overleaf", "clean_dictation"),
    ("gmail", "communication", "Gmail", "clean_dictation"),
    ("whatsapp", "communication", "WhatsApp Web", "clean_dictation"),
    ("linkedin", "communication", "LinkedIn", "clean_dictation"),
    ("slack", "communication", "Slack Web", "clean_dictation"),
    ("discord", "communication", "Discord Web", "clean_dictation"),
]


@dataclass
class AppContext:
    hwnd: int
    process_name: str
    window_title: str
    domain: str
    app_name: str
    recommended_mode: str
    is_terminal: bool = False

    @property
    def effective_mode(self) -> str:
        """Resolve final mode factoring in user manual mode and per-app overrides."""
        global_mode = settings.get("active_mode", "auto")
        if global_mode and global_mode != "auto":
            return global_mode

        overrides: dict[str, str] = settings.get("app_mode_overrides", {}) or {}
        proc_lower = self.process_name.lower()
        if proc_lower in overrides:
            return overrides[proc_lower]

        for key, mode_val in overrides.items():
            if key.lower() in self.window_title.lower() or key.lower() in self.app_name.lower():
                return mode_val

        return self.recommended_mode


def _sanitize_window_title(raw_title: str) -> str:
    """Strip unread badges and noisy browser suffixes for clean LLM context."""
    title = re.sub(r"^\(\d+\)\s*", "", raw_title or "").strip()
    title = re.sub(
        r"\s*[-—|]\s*(Google Chrome|Microsoft​? Edge|Brave|Mozilla Firefox|Opera|Arc)$",
        "",
        title,
        flags=re.IGNORECASE,
    )
    return title[:95].strip()


def capture_active_context() -> AppContext:
    """
    Atomically captures foreground HWND, process, window title, domain, and mode in <3ms.
    Call this IMMEDIATELY upon hotkey press or HTTP proxy arrival.
    """
    try:
        user32 = ctypes.windll.user32
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd:
            return AppContext(0, "unknown", "", "general", "General Application", "clean_dictation", False)

        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        raw_title = buf.value or ""
        clean_title = _sanitize_window_title(raw_title)
        title_lower = raw_title.lower()

        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return AppContext(hwnd, "unknown", clean_title, "general", "General Application", "clean_dictation", False)

        proc_name = psutil.Process(pid.value).name().lower()

        if proc_name in BROWSER_PROCESSES:
            for kw, domain, label, mode in BROWSER_TITLE_RULES:
                if kw in title_lower:
                    return AppContext(hwnd, proc_name, clean_title, domain, label, mode, False)
            return AppContext(hwnd, proc_name, clean_title, "general", "Web Browser", "clean_dictation", False)

        if proc_name in PROCESS_PROFILE_MAP:
            domain, label, mode, is_term = PROCESS_PROFILE_MAP[proc_name]
            return AppContext(hwnd, proc_name, clean_title, domain, label, mode, is_term)

        # Heuristic for Antigravity / Electron forks running under custom names
        if "antigravity" in title_lower:
            return AppContext(hwnd, proc_name, clean_title, "coding", "Antigravity IDE", "prompt_architect", False)

        return AppContext(hwnd, proc_name, clean_title, "general", proc_name, "clean_dictation", False)

    except Exception:
        return AppContext(0, "unknown", "", "general", "General Application", "clean_dictation", False)


def get_active_app_context() -> tuple[str, str]:
    """Backward-compatible helper returning (domain, app_name)."""
    ctx = capture_active_context()
    return ctx.domain, ctx.app_name
