@echo off
chcp 65001 >nul
REM ==== DESOFI - instala el reconocimiento de voz en la laptop: Google + Vosk (una sola vez, con internet) ====
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
if not exist logs mkdir logs
echo Instala SpeechRecognition (Google), vosk y rapidfuzz en desofi_env y baja el modelo de Vosk (39 MB) a C:\DESOFI\modelos
echo Tarda 1-3 minutos. Necesita internet.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; & '%PY%' -u instalar_voz_pc.py %* 2>&1 | ForEach-Object { $l = \"$_\"; $l; Add-Content -Encoding UTF8 -Path logs\instalar_voz_pc.txt -Value $l }"
echo.
echo Registro: 05_voz\logs\instalar_voz_pc.txt
pause
