@echo off
chcp 65001 >nul
title DESOFI - voces neuronales
REM ==== Genera las frases de DESOFI con voz neuronal (edge-tts). Necesita internet solo para generar. ====
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYTHONUTF8=1
cd /d "%~dp0"
"%PY%" -m pip install --quiet edge-tts miniaudio
echo.
echo [1/2] Muestras de 6 voces en 05_voz\muestras_voces (se abre la carpeta)...
"%PY%" generar_voz_neural.py --muestras
echo.
set /p VOZ=Escribe la voz que te gusto (Enter = es-MX-DaliaNeural): 
if "%VOZ%"=="" set VOZ=es-MX-DaliaNeural
echo [2/2] Generando las 7 frases con %VOZ% (respaldo de las anteriores en _viejo)...
"%PY%" generar_voz_neural.py --voz %VOZ%
echo.
echo Si quedo bien: vuelve a subir desofi_fw a la ESP32 (Arduino IDE) para que DESOFI hable con la voz nueva.
pause
