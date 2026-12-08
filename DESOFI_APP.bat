@echo off
chcp 65001 >nul
title DESOFI - app
REM ==== DESOFI - aplicación completa: monitoreo, voz, sesión, entrenar y ajustes ====
REM Antes: cierra el Monitor Serie de Arduino IDE (el puerto solo lo puede usar un programa).
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0\04_vision"
if not exist "%PY%" (
  echo No encuentro el entorno de Python en %PY%
  echo Corre primero 04_vision\instalar_tf.bat
  pause
  exit /b 1
)
echo DESOFI se abre en su propia ventana. Esta consola debe quedarse abierta: si la cierras, se cierra la app.
"%PY%" -u desofi_app.py %*
if errorlevel 1 pause
