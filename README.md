<p align="center">
  <img src="assets/banner.jpg" alt="Handy Enhancer v3.0 Banner" width="100%"/>
</p>

<h1 align="center">🎙️ Handy Enhancer v3.0</h1>

<p align="center">
  <strong>Open-source, 100% local Wispr Flow alternative — Single-Pass AI Intent Brain, Zero-Click Handy Integration, 24h Web Dashboard, and Sub-Second RTX Latency ($0 forever).</strong>
</p>

<p align="center">
  <a href="https://github.com/ronithvardhan/handy-enhancer/releases/latest"><img src="https://img.shields.io/badge/Version-3.0.0-2ECC71?style=for-the-badge" alt="Version 3.0.0"/></a>
  <a href="https://github.com/ronithvardhan/handy-enhancer/archive/refs/heads/master.zip"><img src="https://img.shields.io/badge/Download-ZIP-89B4FA?style=for-the-badge" alt="Download ZIP"/></a>
  <a href="#-step-by-step-installation-any-windows-pc"><img src="https://img.shields.io/badge/Setup-5_Minutes-F9E2AF?style=for-the-badge" alt="Setup Time"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT_Open_Source-CBA6F7?style=for-the-badge" alt="MIT License"/></a>
</p>

---

## 🧠 What Is Handy Enhancer v3.0?

Voice dictation tools like **[Handy](https://handy.computer)** transcribe speech locally for free, but raw speech is messy (*"hello hi how are you doing um basically i want to like build a website..."*). Cloud tools like **Wispr Flow** cost $15/month and upload your voice to external servers.

**Handy Enhancer v3.0** runs **100% locally on your computer** via Ollama and gives your voice dictation a real **AI Intent Brain**:

- **🧠 Single-Pass AI Intent Brain (`auto_brain`)**: Reads what you actually said and automatically routes it into one of 3 modes in **one single LLM call** (~350–550 ms):
  1. **`Prompt Architect`** *(AI/IDE tasks)*: Strips small-talk greetings & mic-checks (`"hello hi how are you doing"`), removes fillers, and outputs a crisp imperative technical prompt — **never answers the prompt**.
  2. **`Clean Dictation`** *(Chats, Emails, Human replies)*: Keeps natural greetings/voice, removes fillers, and resolves **mid-sentence self-corrections** (`"meet at 4 pm wait no 5:30 pm"` → `"meet at 5:30 PM"`).
  3. **`Structured Notes`** *(Obsidian, Notion, Docs)*: Converts spoken thoughts into clean Markdown bullets or headings.
- **⚡ Zero-Click 1-Step Handy Integration (`127.0.0.1:11435/v1`)**: Hooks directly into Handy v0.9.7's built-in Custom Post-Processor. Hold **`Left Ctrl + Left Shift`** → speak → release → polished text pastes **once cleanly**.
- **⌨️ Manual Rewrite & Instant Undo Hotkeys**:
  - **`Right Shift + Left Ctrl`**: Rewrite highlighted text (or active prompt box) in any app while preserving your original clipboard.
  - **`Ctrl + Alt + Z`**: Instantly undo the last enhancement.
- **🌐 Local Web Dashboard (`http://127.0.0.1:11435/dashboard`)**:
  - **Prompt Playground** to test prompts and modes directly.
  - Side-by-side **Raw vs. Enhanced** feed with latency, backend, brain route (`auto→prompt_architect`), and **Error/Fallback Inspector**.
  - **24-Hour Auto-Delete**: History automatically purges entries older than 24 hours for privacy.
- **📖 Personal Dictionary & Voice Snippets**: Custom entity spellings + voice macros (`"insert my github"` → your URL) synced directly to Handy's local ASR vocabulary.
- **🚀 Optional Hybrid Cloud Turbo**: 100% local Ollama by default (`qwen2.5:3b`), with an optional Groq/Gemini API toggle in Control Center (auto-falls back to local Ollama offline).

---

## 📥 Download Handy Enhancer v3.0

Choose either method:

1. **Direct ZIP Download (No Git Required)**:
   - 👉 [**Download Handy Enhancer v3.0.0 (ZIP)**](https://github.com/ronithvardhan/handy-enhancer/archive/refs/heads/master.zip) or grab a tagged archive from [**Releases**](https://github.com/ronithvardhan/handy-enhancer/releases).
   - Extract the ZIP anywhere (e.g., `C:\Users\<YourName>\handy-enhancer`).
2. **Git Clone**:
   ```powershell
   git clone https://github.com/ronithvardhan/handy-enhancer.git
   cd handy-enhancer
   ```

---

## 🛠️ Step-by-Step Installation (Any Windows PC)

This open-source guide works on any Windows 10 / 11 machine.

### Step 1 — Install Prerequisites (3 Free Tools)

1. **Python 3.10+** — Download from [python.org/downloads](https://www.python.org/downloads/).
   > ⚠️ During installation, check **"Add Python to PATH"**.
2. **Ollama** (Local LLM engine) — Download and install from [ollama.com](https://ollama.com).
3. **Handy** (Optional, for 1-step voice dictation) — Download from [handy.computer](https://handy.computer).
   > Note: Handy Enhancer also works standalone without Handy using **`Right Shift + Left Ctrl`** on any text!

---

### Step 2 — Run Setup (Choose Option A or Option B)

#### Option A: 1-Click Automated Setup (Recommended for Everyone)
1. Open the extracted `handy-enhancer` folder.
2. Double-click **`setup.bat`**.
3. Wait 1–2 minutes while it automatically:
   - Creates an isolated Python `venv`
   - Installs dependencies (`requirements.txt`)
   - Pulls the fast local `qwen2.5:3b` model (~1.9 GB) via Ollama
   - Launches Handy Enhancer silently in your system tray
   - Opens the live Web Dashboard at `http://127.0.0.1:11435/dashboard`!

#### Option B: Manual Terminal Setup (For Developers)
```powershell
cd handy-enhancer

# 1. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Pull the default local model
ollama pull qwen2.5:3b

# 4. Run Handy Enhancer
python main.py
```

---

### Step 3 — Connect Handy for Zero-Click 1-Step Mode (Optional, 1 Click)

1. Look for the **green microphone icon** 🟢 in your Windows System Tray (bottom-right taskbar).
2. Right-click the icon → click **⚙️ Control Center**.
3. In the **⚡ General & Speed** tab, click **Connect Handy Bridge**.
   - Automatically configures Handy's `Custom` post-processor to `http://127.0.0.1:11435/v1`.
   - Maps **`Left Ctrl + Left Shift`** directly to Handy's *Transcribe with Post-Processing* shortcut.
   - Syncs your Personal Dictionary terms into Handy's ASR vocabulary.
   - Creates a backup (`settings_store.json.bak`) automatically before touching Handy's config.

---

### Step 4 — Auto-Start on Windows Login (Optional)

Run this once in PowerShell inside the `handy-enhancer` folder to start Handy Enhancer silently every time you turn on your PC:

```powershell
$startupDir = [Environment]::GetFolderPath('Startup')
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$startupDir\Handy Enhancer.lnk")
$shortcut.TargetPath = (Resolve-Path ".\launch.vbs").Path
$shortcut.WorkingDirectory = (Get-Location).Path
$shortcut.Description = "Handy Enhancer v3.0"
$shortcut.Save()
```

---

## 🎮 Daily Controls & Shortcuts

| Action | Shortcut / Access | What Happens |
|---|---|---|
| **Handy ONLY (Raw Speech)** | **`Left Ctrl + Left Shift`** | Fast raw transcription via Handy without AI enhancement |
| **Handy + AI Enhancer (1-Step)** | **`Left Ctrl + Left Alt + Left Shift`** | Speak → release → AI Brain classifies & pastes enhanced text directly |
| **Rewrite Text Anywhere** | **`Right Shift + Left Ctrl`** | Rewrites highlighted text (or active prompt box) without overwriting your clipboard |
| **Instant Undo** | **`Ctrl + Alt + Z`** | Reverts the last enhancement back to original text |
| **24h Web Dashboard + On/Off** | `http://127.0.0.1:11435/dashboard` *(or Tray → 🌐 Open Dashboard)* | Toggle Enhancer On/Off, test prompts, inspect Raw vs. Enhanced & errors |
| **Customize Everything** | Tray → **⚙️ Control Center** | Change models, hotkeys, dictionary, snippets, app overrides, Hybrid Cloud API |
| **1-Click Restart** | Double-click **`Restart_Handy_Enhancer.bat`** | Cleanly restarts the background daemon and opens the Dashboard |

---

## 📁 Project Architecture

| Module | Responsibility |
|---|---|
| [`main.py`](main.py) | System tray daemon, Win32 single-instance mutex, VRAM boot warmup, Ollama `db.sqlite` model-path auto-detection |
| [`prompt_templates.py`](prompt_templates.py) | Single-Pass AI Intent Brain (`auto_brain`), 3 intent modes, `<raw_transcript>` XML sandboxing, anti-answer guardrails, `<3 ms` fast-path |
| [`ollama_client.py`](ollama_client.py) | Persistent HTTP session Ollama client (`keep_alive: -1`, `num_ctx: 1024`), 404 model fallback, optional Hybrid Cloud Turbo |
| [`local_proxy.py`](local_proxy.py) | Local OpenAI-compatible proxy (`127.0.0.1:11435/v1`), Dashboard REST API (`/api/history`, `/api/enhance`), 1-click Handy bridge |
| [`dashboard.py`](dashboard.py) | Zero-dependency dark-mode Web Dashboard (`http://127.0.0.1:11435/dashboard`) |
| [`win_hotkeys.py`](win_hotkeys.py) | Hybrid Win32 `RegisterHotKey` + stateless `GetAsyncKeyState` `WH_KEYBOARD_LL` hotkey engine |
| [`enhancer.py`](enhancer.py) | Fast `GetClipboardSequenceNumber()` selection rewrite, async clipboard restore, Undo |
| [`app_context.py`](app_context.py) | `<3 ms` foreground process & window-title profiler (Antigravity, Cursor, VS Code, browsers, WhatsApp, Obsidian) |
| [`dictionary.py`](dictionary.py) | Personal entity replacements, voice snippets, and Handy ASR `custom_words` sync |
| [`prompt_history.py`](prompt_history.py) | 24-hour auto-expiring history store + 30-min domain-scoped LLM memory + Undo buffer |
| [`hud.py`](hud.py) & [`settings_ui.py`](settings_ui.py) | Thread-safe single-queue dark floating HUD (`WS_EX_NOACTIVATE`) & 4-tab Control Center GUI |
| [`setup.bat`](setup.bat) & [`Restart_Handy_Enhancer.bat`](Restart_Handy_Enhancer.bat) | 1-click installer and 1-click restart utilities |
| [`tests/test_suite.py`](tests/test_suite.py) | Automated unit + live Ollama adversarial & proxy test suite |

---

## 🔧 Troubleshooting

| Issue | Fix |
|---|---|
| **Dashboard says "Can't connect"** | Double-click `Restart_Handy_Enhancer.bat` — starts the tray daemon and opens the Dashboard. |
| **First dictation after boot is slow** | Ollama loads the model into GPU VRAM once at startup (`keep_alive: -1`). Every subsequent prompt runs in ~300–550 ms. |
| **Low VRAM laptop (< 4 GB GPU)** | Open **⚙️ Control Center** → switch model to `qwen2.5:1.5b` (`ollama pull qwen2.5:1.5b`), or enable **Hybrid Cloud** with a free Groq API key. |
| **Run automated self-tests** | `.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v` |

---

## 🤝 Contributing & Open-Source License

This project and setup guide are **100% open source** under the **[MIT License](LICENSE)**. Fork, customize, share, or open a Pull Request anytime:

```powershell
git checkout -b feature/my-improvement
git commit -m "Add my improvement"
git push origin feature/my-improvement
```

<p align="center">
  <strong>Built with 🎙️ by <a href="https://github.com/ronithvardhan">Ronith Vardhan</a></strong>
</p>
