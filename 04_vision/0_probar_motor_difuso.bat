@echo off
chcp 65001 >nul
REM ==== DESOFI - ajusta aqui la letra de la memoria si cambia ====
set DATOS=D:\DESOFI_datos
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
if not exist logs mkdir logs
if not exist modelos mkdir modelos
if not exist datos_prep mkdir datos_prep
if exist logs\motor_difuso.txt del logs\motor_difuso.txt
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; & '%PY%' -u motor_difuso.py --graficas 2>&1 | ForEach-Object { $l = \"$_\"; $l; Add-Content -Encoding UTF8 -Path logs\motor_difuso.txt -Value $l }"
if exist motor_difuso_funciones.png start "" motor_difuso_funciones.png
pause
