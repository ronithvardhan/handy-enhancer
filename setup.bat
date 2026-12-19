@echo off
title Handy Enhancer v3.0 — 1-Click Setup
echo ============================================================
echo   Handy Enhancer v3.0 - Automated Windows Setup
echo ============================================================
echo.

cd /d "%~dp0"

:: 1. Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ not found on PATH.
    echo Download from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

:: 2. Create virtual environment
if not exist "venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create venv.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Virtual environment already exists.
)

:: 3. Install dependencies
echo [2/4] Installing Python dependencies...
".\venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".\venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install requirements.
    pause
    exit /b 1
)

:: 4. Pull default Ollama model if Ollama is installed
echo [3/4] Checking Ollama and pulling qwen2.5:3b (local LLM)...
ollama --version >nul 2>&1
if errorlevel 1 (
    echo [WARN] Ollama CLI not found. Install Ollama from https://ollama.com then run:
    echo        ollama pull qwen2.5:3b
) else (
    ollama pull qwen2.5:3b
)

:: 5. Launch Handy Enhancer v3.0 & open Dashboard
echo [4/4] Launching Handy Enhancer v3.0...
start "" wscript.exe "%~dp0launch.vbs"
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:11435/dashboard"

echo.
echo ============================================================
echo   Setup Complete!
echo   - Green mic icon is now running in your Windows System Tray
echo   - Dashboard: http://127.0.0.1:11435/dashboard
echo   - Right-click tray icon -> Control Center -> Connect Handy
echo ============================================================
pause
