@echo off
chcp 65001 >nul
title DESOFI - app (demo)
REM ==== DESOFI - la app con datos simulados: sin cámara, sin ESP32 y sin modelos (plan B para la clase) ====
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0\04_vision"
"%PY%" -u desofi_app.py --demo
if errorlevel 1 pause
