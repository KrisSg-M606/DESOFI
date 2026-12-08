@echo off
chcp 65001 >nul
REM ==== DESOFI - ajusta aqui la letra de la memoria si cambia ====
set DATOS=D:\DESOFI_datos
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
set OJOS=modelos\cnn_ojos_v1.keras
if exist modelos\cnn_ojos_v2.keras set OJOS=modelos\cnn_ojos_v2.keras
if not exist logs mkdir logs
if not exist modelos mkdir modelos
if not exist datos_prep mkdir datos_prep
if not exist "%DATOS%" (
  echo No encuentro %DATOS%. Conecta la memoria o cambia la letra en la linea "set DATOS=" de este archivo.
  pause
  exit /b 1
)
if exist modelos\detector_rostro_v1.svm (set DET=--detector modelos\detector_rostro_v1.svm) else (set DET=--sin-detector)
if exist modelos\cnn_bocas_v1.keras (set BOC=--cnn-bocas modelos\cnn_bocas_v1.keras) else (set BOC=)
for %%f in ("%DATOS%\dataset_vision\cristian\videos\*.mp4") do (
  echo Procesando %%~nxf (tarda casi lo mismo que dura el video^)...
  "%PY%" desofi_vision.py %DET% --cnn-ojos %OJOS% %BOC% --video "%%f" --registro logs\reg_%%~nf.csv --sin-ventana
  "%PY%" evaluar_video.py --registro logs\reg_%%~nf.csv --segmentos "%%~dpnf_segmentos.csv"
)
pause
