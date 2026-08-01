<p align="center">
  <img src="assets/banner.jpg" alt="Handy Enhancer Banner" width="100%"/>
</p>

<h1 align="center">🎙️ Handy Enhancer</h1>

<p align="center">
  <strong>Turn messy voice transcriptions into perfect AI prompts — locally, privately, for free.</strong>
</p>

<p align="center">
  <a href="#-quickstart"><img src="https://img.shields.io/badge/Setup-5_Minutes-2ECC71?style=for-the-badge" alt="Setup Time"/></a>
  <a href="#-how-it-works"><img src="https://img.shields.io/badge/Cost-$0_Forever-2ECC71?style=for-the-badge" alt="Cost"/></a>
  <a href="#-tech-stack"><img src="https://img.shields.io/badge/Privacy-100%25_Local-2ECC71?style=for-the-badge" alt="Privacy"/></a>
  <img src="https://img.shields.io/badge/Platform-Windows-blue?style=for-the-badge" alt="Platform"/>
  <img src="https://img.shields.io/badge/Python-3.10+-yellow?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
</p>

---

## 🧠 The Problem

You use **[Handy](https://github.com/KhushrajRathod/HandyAI)** for voice dictation — it's open-source, offline, and free. But Whisper gives you *raw* transcription:

> "um so basically i want to like understand how uh transformers work in deep learning you know like the attention thing"

Meanwhile, tools like **Wispr Flow** ($15/month, cloud-based) magically transform your voice into polished AI prompts. But they cost money and send your voice to their servers.

**What if you could have Wispr Flow's intelligence with Handy's privacy — at $0?**

That's Handy Enhancer.

---

## ✨ What It Does

Handy Enhancer sits silently in your system tray. After Handy pastes your raw voice transcription into any app (ChatGPT, Claude, Gemini, Notepad — anything), you press **one hotkey** and it:

1. 🎯 **Grabs** the raw text from the active input field
2. 🧹 **Strips** filler words ("um", "uh", "like", "basically", "you know")
3. ✍️ **Restructures** into a clean, well-formed prompt
4. 📋 **Replaces** the messy text with the polished version — in-place

All in ~5 seconds. All on your machine. No internet needed.

### Before & After

| Raw Voice (Handy + Whisper) | Enhanced (Handy Enhancer) |
|:---|:---|
| *"um so basically i want to like understand how uh transformers work in deep learning you know like the attention thing"* | *"Explain the core principles of the Transformer architecture within deep learning, focusing on the self-attention mechanism and its role in processing sequential data."* |
| *"hey can you like write me a python script that uh takes a csv file and like cleans it up removes duplicates and stuff"* | *"Write a Python script that reads a CSV file, removes duplicate rows, and outputs the cleaned data to a new file."* |
| *"so i was thinking about building like a to do app but with like ai features you know like auto categorization and stuff like that"* | *"Design a to-do application with AI-powered features, including automatic task categorization and intelligent organization."* |

---

## 🚀 Quickstart

### Prerequisites

| Requirement | Why |
|:---|:---|
| **Python 3.10+** | Runtime |
| **[Ollama](https://ollama.com)** | Runs the local LLM |
| **[Handy](https://github.com/KhushrajRathod/HandyAI)** | Voice transcription (or any voice-to-text tool) |

### Step 1 — Install Ollama & Pull the Model

```bash
# Install Ollama from https://ollama.com, then:
ollama pull gemma3:4b
```

> **Why `gemma3:4b`?** It's fast (~5s on most hardware), tiny (~2.5GB), and smart enough for prompt cleanup. You can swap it for any model in `config.py`.

### Step 2 — Clone & Setup

```bash
git clone https://github.com/ronithvardhan/handy-enhancer.git
cd handy-enhancer

# Create virtual environment
python -m venv venv
.\venv\Scripts\Activate    # Windows

# Install dependencies
pip install -r requirements.txt
```

### Step 3 — Run

```bash
# Make sure Ollama is running
ollama serve

# Launch the tray app
python main.py
```

A **green microphone icon** 🟢 appears in your system tray. You're ready.

### Step 4 — Use It

1. Speak using Handy → it pastes raw text into your chat app
2. Press **`Ctrl+Shift+E`**
3. Wait ~5 seconds
4. ✨ Raw text is replaced with a polished prompt

---

## 🏗️ How It Works

```
┌─────────────┐     ┌──────────────────┐     ┌───────────────────┐
│  You Speak   │────▶│  Handy + Whisper  │────▶│  Raw text pasted  │
│  🎤          │     │  (transcription)  │     │  in ChatGPT etc.  │
└─────────────┘     └──────────────────┘     └────────┬──────────┘
                                                       │
                                            Press Ctrl+Shift+E
                                                       │
                                              ┌────────▼──────────┐
                                              │  Handy Enhancer    │
                                              │  (system tray app) │
                                              ├────────────────────┤
                                              │ 1. Ctrl+A → Ctrl+C │
                                              │    (grab raw text)  │
                                              │ 2. Send to Ollama   │
                                              │    (local LLM)      │
                                              │ 3. Get enhanced     │
                                              │    prompt back       │
                                              │ 4. Ctrl+V           │
                                              │    (replace text)    │
                                              └────────┬──────────┘
                                                       │
                                              ┌────────▼──────────┐
                                              │  ✅ Clean prompt   │
                                              │  in your chat app  │
                                              └───────────────────┘
```

The enhancer works by:
- **Selecting** the text in whatever input you're focused on (`Ctrl+A`)
- **Copying** it to the clipboard (`Ctrl+C`)
- Sending it to a **local LLM** (Ollama) with a carefully engineered system prompt
- **Pasting** the enhanced version back over the selected text (`Ctrl+V`)

No cloud. No API keys. No subscriptions. Everything runs on your machine.

---

## 📁 Project Structure

```
handy-enhancer/
├── main.py               # System tray app + hotkey listener
├── enhancer.py           # Core: grab text → enhance → replace
├── ollama_client.py      # Ollama REST API wrapper
├── prompt_templates.py   # System prompt for the LLM
├── config.py             # Hotkey, model, timing settings
├── launch.vbs            # Silent launcher (no console window)
├── requirements.txt      # Python dependencies
└── assets/               # Images for README
```

| Module | Responsibility |
|:---|:---|
| **`main.py`** | Creates system tray icon (green mic), registers `Ctrl+Shift+E` hotkey, manages enable/disable toggle |
| **`enhancer.py`** | The brain — grabs text from active input, sends to Ollama, replaces with enhanced version |
| **`ollama_client.py`** | Thin wrapper around Ollama's REST API (`/api/chat`). Handles timeouts, connection errors, graceful fallbacks |
| **`prompt_templates.py`** | The system prompt that instructs the LLM to act as a "silent prompt-engineering engine" |
| **`config.py`** | One place to change hotkey, model, or paste delay |

---

## ⚙️ Configuration

Edit [`config.py`](config.py) to customize:

```python
# Global hotkey to trigger enhancement
HOTKEY = "ctrl+shift+e"

# Ollama model to use (any Ollama model works)
OLLAMA_MODEL = "gemma3:4b"

# Delay before simulating paste (increase if paste is unreliable)
PASTE_DELAY = 0.1
```

### Alternative Models

| Model | Size | Speed | Quality |
|:---|:---|:---|:---|
| `gemma3:1b` | ~1GB | ⚡ Fastest | Good for simple cleanup |
| **`gemma3:4b`** | **~2.5GB** | **⚡ Fast** | **Best balance (default)** |
| `llama3.2:3b` | ~2GB | ⚡ Fast | Great alternative |
| `mistral:7b` | ~4GB | 🔄 Medium | Higher quality |
| `gemma3:12b` | ~7GB | 🐢 Slower | Best quality |

Switch models by changing `OLLAMA_MODEL` in `config.py` and pulling the model:
```bash
ollama pull llama3.2:3b
```

---

## 🖥️ Auto-Start on Boot (Windows)

Want Handy Enhancer to launch automatically when you log in?

### Option A — Use the included launcher

The repo includes `launch.vbs`, a silent Windows launcher. Create a shortcut to it in your Startup folder:

```powershell
$startupDir = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startupDir "Handy Enhancer.lnk"
$WScriptShell = New-Object -ComObject WScript.Shell
$shortcut = $WScriptShell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = "$env:USERPROFILE\handy-enhancer\launch.vbs"
$shortcut.WorkingDirectory = "$env:USERPROFILE\handy-enhancer"
$shortcut.Description = "Handy Enhancer - Voice prompt enhancer"
$shortcut.Save()
```

### Option B — Manual shortcut

1. Press `Win+R`, type `shell:startup`, hit Enter
2. Right-click → New → Shortcut
3. Target: `C:\Users\<you>\handy-enhancer\launch.vbs`

### Removing Auto-Start

```powershell
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\Handy Enhancer.lnk"
```

---

## 🔧 System Tray Features

Once running, look for the **green microphone icon** in your system tray:

| Action | What Happens |
|:---|:---|
| **Right-click → ✅ Enabled** | Toggle enhancer on/off (icon turns grey when disabled) |
| **Right-click → Quit** | Shut down the app |
| **Double-click icon** | Quick toggle on/off |
| **Balloon notifications** | Toast alerts for "Enhancing…", "✅ Done", errors |

---

## 🤔 FAQ

<details>
<summary><strong>Does this work without Handy?</strong></summary>

Yes! Handy Enhancer works with **any text in any input field**. You can type messy text manually, or use any voice-to-text tool. Just make sure the text is in a focused input box when you press the hotkey.
</details>

<details>
<summary><strong>Why not just intercept the clipboard automatically?</strong></summary>

Handy's copy→paste cycle happens in milliseconds. Reliably intercepting it without race conditions would require forking Handy's source. A manual hotkey trigger is simple, predictable, and works 100% of the time.
</details>

<details>
<summary><strong>Why Ctrl+A? Won't it select the whole page?</strong></summary>

In web-based chat apps (ChatGPT, Claude, Gemini), `Ctrl+A` inside the message input textarea selects only that textarea's content — not the full page. This is standard browser behavior.
</details>

<details>
<summary><strong>Can I change the hotkey?</strong></summary>

Yes! Edit `HOTKEY` in `config.py`. The `keyboard` library supports any combo like `"ctrl+alt+e"`, `"f9"`, `"ctrl+shift+space"`, etc.
</details>

<details>
<summary><strong>What if Ollama is slow on my machine?</strong></summary>

Try a smaller model like `gemma3:1b`. If you have a GPU, Ollama will use it automatically. You can also increase the timeout in `ollama_client.py` (default: 30 seconds).
</details>

<details>
<summary><strong>Is this truly private?</strong></summary>

100%. Ollama runs models locally on your hardware. No data leaves your machine. No API keys, no accounts, no telemetry.
</details>

---

## 🛠️ Tech Stack

| Component | Choice | Why |
|:---|:---|:---|
| LLM Runtime | [Ollama](https://ollama.com) | Dead-simple local LLM server |
| Default Model | `gemma3:4b` | Fast, small, smart enough |
| Language | Python 3.10+ | Ecosystem + rapid prototyping |
| Hotkey | [`keyboard`](https://github.com/boppreh/keyboard) | Global hotkey hooks on Windows |
| System Tray | [`pystray`](https://github.com/moses-palmer/pystray) | Cross-platform tray icons |
| Clipboard | [`pyperclip`](https://github.com/asweigart/pyperclip) | Simple clipboard read/write |
| Icon Gen | [Pillow](https://python-pillow.org/) | Dynamic tray icon creation |

---

## 💸 Wispr Flow vs Handy Enhancer

| Feature | Wispr Flow | Handy Enhancer |
|:---|:---|:---|
| **Price** | $15/month | **Free forever** |
| **Privacy** | Cloud-based | **100% local** |
| **Internet** | Required | **Not needed** |
| **Quality** | Excellent | Great (tunable via model) |
| **Speed** | ~2s | ~5s (depends on hardware) |
| **Open Source** | No | **Yes** |
| **Customizable** | No | **Fully** (prompts, models, hotkey) |

---

## 🤝 Contributing

This project was born from a simple itch: *"Why am I paying $15/month for something a local LLM can do?"*

If you've got ideas to make it better:

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/amazing-idea`)
3. Commit your changes (`git commit -m 'Add amazing idea'`)
4. Push to the branch (`git push origin feature/amazing-idea`)
5. Open a Pull Request

Some ideas for contributions:
- 🐧 Linux / macOS support
- 🎨 Custom tray icon themes
- 📝 Multiple prompt templates (code mode, email mode, etc.)
- 🔄 Auto-detect when Handy finishes pasting
- 📊 Enhancement history/log viewer

---

## 📜 License

MIT — do whatever you want with it.

---

<p align="center">
  <strong>Built with 🎤 and ☕ by <a href="https://github.com/ronithvardhan">Ronith Vardhan</a></strong>
  <br/>
  <sub>Because good prompts shouldn't cost $15/month.</sub>
</p>
