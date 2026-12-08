"""DESOFÍ · Prueba de punta a punta de la grabadora del dataset, sin hardware.

Compila la prueba 04_microfono para la computadora con un micrófono falso
(tono de 440 Hz), la conecta por un puerto serie virtual con
pc/grabar_comandos.py y revisa el WAV que resulta. Linux/macOS (usa pty).
Uso:  make grabadora
"""
import math
import os
import pty
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import tty
import wave

AQUI = os.path.dirname(os.path.abspath(__file__))
m, e = pty.openpty()
tty.setraw(e)
p = subprocess.Popen([os.path.join(AQUI, "build", "mic_vivo")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)


def pc_a_esp():
    while True:
        try:
            d = os.read(m, 4096)
        except OSError:
            return
        if not d:
            return
        p.stdin.write(d)


def esp_a_pc():
    while True:
        d = os.read(p.stdout.fileno(), 65536)
        if not d:
            return
        while d:
            d = d[os.write(m, d[:4096]):]


threading.Thread(target=pc_a_esp, daemon=True).start()
threading.Thread(target=esp_a_pc, daemon=True).start()
tmp = tempfile.mkdtemp(prefix="desofi_ds_")
try:
    g = subprocess.run([sys.executable, os.path.join(AQUI, "..", "pc", "grabar_comandos.py"), "--puerto", os.ttyname(e),
                        "--persona", "prueba", "--repeticiones", "1", "--palabras", "pausa", "--ms", "1500", "--carpeta", tmp],
                       input="\n\n", capture_output=True, text=True, timeout=90)
    w = wave.open(os.path.join(tmp, "pausa", "prueba_pausa_001.wav"))
    n = w.getnframes()
    x = struct.unpack("<%dh" % n, w.readframes(n))[2000:]
    rms = 20 * math.log10(math.sqrt(sum(v * v for v in x) / len(x)) / 32768)
    cruces = sum(1 for i in range(1, len(x)) if (x[i - 1] < 0) != (x[i] < 0))
    f = cruces / 2 / (len(x) / 16000)
    ok = w.getframerate() == 16000 and n == 24000 and abs(f - 440) < 5 and -36 < rms < -34  # +12 dB (>>14) desde el 26 nov; antes −23 con >>12
    print(f"  WAV {w.getframerate()} Hz · {n} muestras · tono {f:.0f} Hz · {rms:.1f} dBFS  → {'ok' if ok else 'FALLA'}")
finally:
    p.kill()
    shutil.rmtree(tmp, ignore_errors=True)
sys.exit(0 if ok else 1)
