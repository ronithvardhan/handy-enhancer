@echo off
title Restarting Handy Enhancer v2.0...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'pythonw.exe' -and $_.CommandLine -match 'handy-enhancer' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 1 /nobreak >nul
start "" wscript.exe "%~dp0launch.vbs"
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:11435/dashboard"
