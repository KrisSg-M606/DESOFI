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
if not exist "%DATOS%" (
  echo No encuentro %DATOS%. Conecta la memoria o cambia la letra en la linea "set DATOS=" de este archivo.
  pause
  exit /b 1
)
set SC=
if exist %DATOS%\datasets_publicos\speech_commands_v0.02.tar.gz set SC=--speech-commands %DATOS%\datasets_publicos\speech_commands_v0.02.tar.gz
set MS=
if exist %DATOS%\datasets_publicos\mswc_es\mswc_resumen.json set MS=--mswc %DATOS%\datasets_publicos\mswc_es
echo [1/3] Calculando MFCC del dataset de voz...
if exist logs\voz_preparar.txt del logs\voz_preparar.txt
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; & '%PY%' -u preparar_voz.py --propio %DATOS%\dataset_voz %SC% %MS% --salida datos_prep\voz_mfcc.npz 2>&1 | ForEach-Object { $l = \"$_\"; $l; Add-Content -Encoding UTF8 -Path logs\voz_preparar.txt -Value $l }"
echo [2/3] Entrenando la DS-CNN (evalua con cada persona fuera y luego entrena el modelo final)...
if exist logs\voz_entrenar.txt del logs\voz_entrenar.txt
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; & '%PY%' -u entrenar_voz.py --datos datos_prep\voz_mfcc.npz --carpeta-salida modelos 2>&1 | ForEach-Object { $l = \"$_\"; $l; Add-Content -Encoding UTF8 -Path logs\voz_entrenar.txt -Value $l }"
echo [3/3] Copiando los pesos al firmware...
if exist modelos\esp32\red_voz_pesos.h (copy /Y modelos\esp32\red_voz_pesos.h "%~dp0..\03_firmware\DESOFI_banco_pruebas\desofi_fw\" && echo Listo: vuelve a subir desofi_fw a la ESP32.) else (echo No se genero red_voz_pesos.h. Revisa logs\voz_entrenar.txt)
pause
