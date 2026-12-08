@echo off
chcp 65001 >nul
title DESOFI - crear acceso directo
REM ==== Crea el acceso directo DESOFI (con el icono) en el Escritorio y en esta carpeta ====
REM Lo hace Windows mismo (PowerShell), asi funciona aunque lo muevas o copies.
set PYW=C:\DESOFI\vision\desofi_env\Scripts\pythonw.exe
cd /d "%~dp0"
if not exist "%PYW%" (
  echo No encuentro %PYW%
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "foreach ($d in @([Environment]::GetFolderPath('Desktop'), '%~dp0')) {" ^
  "  $s = $ws.CreateShortcut((Join-Path $d 'DESOFI.lnk'));" ^
  "  $s.TargetPath = '%PYW%';" ^
  "  $s.Arguments = 'desofi_app.py';" ^
  "  $s.WorkingDirectory = '%~dp004_vision';" ^
  "  $s.IconLocation = '%~dp0desofi.ico,0';" ^
  "  $s.Description = 'DESOFI - detector de somnolencia';" ^
  "  $s.Save(); Write-Host ('Listo: ' + (Join-Path $d 'DESOFI.lnk')) }"
echo.
echo Ya puedes abrir DESOFI con doble clic desde tu Escritorio (sin consola).
echo Si el icono se ve en blanco, espera unos segundos o presiona F5 en el Escritorio.
pause
