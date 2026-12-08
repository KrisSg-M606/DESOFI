@echo off
chcp 65001 >nul
title DESOFI - crear ejecutable
REM ==== Crea DESOFI.exe (con el icono de DESOFI) y un acceso directo en el Escritorio ====
REM El .exe solo abre la app sin consola; usa el entorno C:\DESOFI\vision\desofi_env (no lleva TensorFlow adentro).
set PY=C:\DESOFI\vision\desofi_env\Scripts\python.exe
set PYW=C:\DESOFI\vision\desofi_env\Scripts\pythonw.exe
cd /d "%~dp0"
if not exist "%PY%" (
  echo No encuentro el entorno de Python en %PY%
  pause
  exit /b 1
)
echo [1/3] Instalando PyInstaller en el entorno (solo la primera vez)...
"%PY%" -m pip install --quiet pyinstaller
echo [2/3] Compilando DESOFI.exe ...
"%PY%" -m PyInstaller --noconfirm --onefile --noconsole --name DESOFI --icon "%~dp0desofi.ico" --distpath "%~dp0." --workpath "%~dp0logs\pyinstaller" --specpath "%~dp0logs\pyinstaller" "%~dp0desofi_lanzador.py"
set DESTINO=%~dp0DESOFI.exe
if not exist "%DESTINO%" (
  echo No se pudo crear el .exe: hago un acceso directo con pythonw ^(tambien sin consola^).
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\DESOFI.lnk'); $s.TargetPath='%PYW%'; $s.Arguments='desofi_app.py'; $s.WorkingDirectory='%~dp004_vision'; $s.IconLocation='%~dp0desofi.ico'; $s.Save()"
  pause
  exit /b 1
)
echo [3/3] Acceso directo en el Escritorio...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\DESOFI.lnk'); $s.TargetPath='%DESTINO%'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0desofi.ico'; $s.Description='DESOFI - detector de somnolencia'; $s.Save()"
echo.
echo Listo: %DESTINO%
echo Tambien quedo "DESOFI" en tu Escritorio. Para salir de la app usa el boton "Cerrar DESOFI".
pause
