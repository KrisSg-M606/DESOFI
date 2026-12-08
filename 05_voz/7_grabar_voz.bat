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
echo Nombre SIN acentos, espacios ni guion bajo. Para otra sesion de la misma persona usa otro nombre
echo (ej. diegocasa): asi el entrenamiento mide si el modelo funciona en una sesion que no vio.
set /p PERSONA=Nombre de quien graba: 
set /p PUERTO=Puerto de la ESP32 (por ejemplo COM5): 
set REP=20
set /p REP=Tomas por palabra (Enter = 20; 10 si hay prisa): 
echo Antes: sube la prueba 04_microfono a la ESP32 y CIERRA el Monitor Serie de Arduino.
"%PY%" "%~dp0..\03_firmware\DESOFI_banco_pruebas\pc\grabar_comandos.py" --puerto %PUERTO% --persona %PERSONA% --repeticiones %REP% --carpeta %DATOS%\dataset_voz
pause
