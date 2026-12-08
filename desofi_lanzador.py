"""DESOFÍ · lanzador del ejecutable (DESOFI.exe). Lo compila crear_ejecutable.bat con PyInstaller.

Abre 04_vision\\desofi_app.py con el Python del entorno (C:\\DESOFI\\vision\\desofi_env) SIN consola.
El .exe es pequeño porque no lleva TensorFlow adentro: usa el entorno que ya tienes instalado.
Va en la carpeta raíz de Desofí (junto a 04_vision). Si la app ya está abierta, solo abre otra ventana.
La consola de antes queda en 04_vision\\logs\\app\\consola.txt.
"""
import ctypes
import os
import subprocess
import sys

ENTORNO = r"C:\DESOFI\vision\desofi_env\Scripts"


def aviso(texto):
    ctypes.windll.user32.MessageBoxW(None, texto, "DESOFÍ", 0x10)


def main():
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    app = os.path.join(base, "04_vision", "desofi_app.py")
    py = os.path.join(ENTORNO, "pythonw.exe")
    if not os.path.exists(py):
        py = os.path.join(ENTORNO, "python.exe")
    if not os.path.exists(app):
        aviso(f"No encuentro {app}.\nDESOFI.exe debe estar en la carpeta raíz de Desofí (junto a 04_vision).")
        return 1
    if not os.path.exists(py):
        aviso(f"No encuentro el entorno de Python en {ENTORNO}.\nCorre primero 04_vision\\instalar_tf.bat.")
        return 1
    entorno = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    subprocess.Popen([py, "-u", app, *sys.argv[1:]], cwd=os.path.dirname(app), env=entorno,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
