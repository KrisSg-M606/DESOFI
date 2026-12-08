@echo off
REM Abre PowerShell en esta carpeta con el entorno de Python de DESOFI activo.
REM El entorno vive en C:\DESOFI\vision\desofi_env (no se mueve: guarda su ruta adentro).
cd /d "%~dp0"
start "DESOFI - entorno Python" powershell -NoExit -ExecutionPolicy Bypass -Command ". C:\DESOFI\vision\desofi_env\Scripts\Activate.ps1; Write-Host 'Entorno DESOFI activo. Carpeta del proyecto:' (Get-Location) -ForegroundColor Green"
