"""DESOFÍ · Prueba de punta a punta del enlace PC ↔ dispositivo, sin hardware.

Corre el firmware compilado para la computadora (build/fw_vivo, modo simulación)
y lo conecta por un puerto serie virtual (pty) con pc/desofi_enlace.py, el mismo
módulo que usará la aplicación de visión. Linux/macOS (usa pty).
Uso:  make enlace     (o: python3 prueba_enlace.py)
"""
import os
import pty
import subprocess
import sys
import threading
import time
import tty

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "pc"))
from desofi_enlace import EnlaceDESOFI  # noqa: E402

maestro, esclavo = pty.openpty()
tty.setraw(esclavo)
proc = subprocess.Popen([os.path.join(AQUI, "build", "fw_vivo")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)


def pc_a_fw():
    while True:
        try:
            d = os.read(maestro, 4096)
        except OSError:
            return
        if not d:
            return
        proc.stdin.write(d)


def fw_a_pc():
    while True:
        d = os.read(proc.stdout.fileno(), 4096)
        if not d:
            return
        os.write(maestro, d)


threading.Thread(target=pc_a_fw, daemon=True).start()
threading.Thread(target=fw_a_pc, daemon=True).start()

recibidos, textos = [], []
enlace = EnlaceDESOFI(os.ttyname(esclavo), al_recibir=recibidos.append, al_texto=textos.append, latido=False)


def esperar(cond, seg=6.0):
    t = time.time() + seg
    while time.time() < t:
        if cond():
            return True
        time.sleep(0.05)
    return False


def hay_msg(**k):
    return any(all(m.get(a) == b for a, b in k.items()) for m in recibidos)


def hay_cara(sub):
    return any(l.startswith("# cara:") and sub in l for l in textos)


fallas = 0


def revisar(nombre, ok):
    global fallas
    print(("  ok    " if ok else "  FALLA ") + nombre)
    fallas += 0 if ok else 1


try:
    revisar("el dispositivo saluda (hola)", esperar(lambda: hay_msg(t="hola", sim=1)))
    revisar("sin PC muestra «Esperando a la PC»", esperar(lambda: hay_cara("sin_conexion")))
    enlace.latido_activo = True
    enlace.estado(nivel=20)
    revisar("estado 20 → cara normal", esperar(lambda: hay_cara("normal")))
    revisar("el dispositivo manda latidos", esperar(lambda: hay_msg(t="latido"), 5))
    enlace.estado(nivel=72, perclos=0.3, bostezos=2, sesion=1800)
    revisar("estado 72 → cara de alerta con propuesta de pausa", esperar(lambda: hay_cara("alerta | ¿Pausa?")))
    enlace.voz("pausa", 0.91)
    revisar("comando «pausa» → mensaje de pausa de 300 s",
            esperar(lambda: hay_msg(t="comando", cmd="pausa") and hay_msg(t="pausa", seg=300)))
    revisar("la cara muestra la cuenta regresiva", esperar(lambda: hay_cara("pausa | 4:5")))
    enlace.voz("cancela")
    revisar("comando «cancela» → fin de la pausa", esperar(lambda: hay_msg(t="pausa", seg=0)))
    enlace.rostro(False)
    revisar("sin rostro → cara «buscando»", esperar(lambda: hay_cara("buscando")))
    enlace.rostro(True)
    enlace.voz("abracadabra", 0.9)
    revisar("comando desconocido → cara confundida", esperar(lambda: hay_cara("confundido")))
    desde = len(textos)
    enlace.latido_activo = False  # la PC deja de mandar latidos
    revisar("sin latido de la PC por 6 s → «sin conexión»",
            esperar(lambda: any("sin_conexion" in l for l in textos[desde:]), 10))
finally:
    proc.kill()
print(f"{'Todo bien' if not fallas else f'{fallas} falla(s)'}: {len(recibidos)} mensajes JSON y {len(textos)} líneas de registro")
sys.exit(1 if fallas else 0)
