"""DESOFÍ · Voz de la app por la BOCINA de DESOFÍ (7 dic 2026).

Antes, las frases que arma la app («Escuché: hora de estirarme. ¿Es correcto?», la guía de «Conóceme», el
recordatorio de descanso) salían por las bocinas de la laptop con la voz de Windows. Ahora:
  1. Se sintetizan a 16 kHz mono: primero con la voz neuronal de Edge (edge-tts, la misma de las frases del
     firmware si corriste 13_voces_neurales.bat), y si no hay internet, con la voz de Windows (System.Speech)
     guardada a WAV. Cada frase se guarda en logs/tts_cache para no volver a generarla.
  2. El audio viaja por el MISMO USB en pedazos de 384 muestras en base64: {"t":"pcm","i":0,"d":"..."} …
     {"t":"pcm","fin":1,"n":N}. La ESP32 los junta en la PSRAM y los reproduce por el MAX98357A con el mismo
     filtro, limitador y volumen que sus frases (firmware del 7 dic).
  3. Si DESOFÍ no está conectada, se reproduce en la laptop (se puede apagar en Ajustes).
"""
import base64
import hashlib
import json
import os
import queue
import subprocess
import tempfile
import threading
import time
import wave

import numpy as np

FS = 16000
TROZO = 384          # muestras por línea (≈ 1 KB de texto): cabe en el búfer de la ESP32
PAUSA_TROZO = 0.012  # s entre líneas: ~85 KB/s, sin desbordar el búfer USB de la ESP32
MAX_S = 11.5         # la ESP32 guarda hasta 12 s


def _pulir(x):
    x = np.asarray(x, dtype=np.float32)
    if not len(x):
        return np.zeros(0, np.int16)
    env = np.abs(x)
    voz = np.where(env > max(200.0, env.max() * 0.02))[0]
    if len(voz):
        m = int(0.08 * FS)
        x = x[max(0, voz[0] - m): voz[-1] + m]
    x = x / (np.abs(x).max() + 1e-9) * (0.89 * 32767)
    return np.clip(np.round(x), -32768, 32767).astype(np.int16)[: int(MAX_S * FS)]


def _leer_wav(ruta):
    with wave.open(ruta, "rb") as w:
        fs, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if fs != FS:
        t = np.arange(0, len(x) / fs, 1 / FS)
        x = np.interp(t, np.arange(len(x)) / fs, x)
    return x


def _guardar_wav(ruta, pcm):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FS)
        w.writeframes(pcm.tobytes())


# Voces para elegir en Ajustes. «juvenil» = tono más agudo y un poco más rápido.
PRESETS = {
    "dalia_juvenil": {"nombre": "Dalia juvenil (México)", "motor": "edge", "voz": "es-MX-DaliaNeural", "tono": "+25Hz", "velocidad": "+8%"},
    "dalia_dulce": {"nombre": "Dalia dulce (México)", "motor": "edge", "voz": "es-MX-DaliaNeural", "tono": "+40Hz", "velocidad": "+4%"},
    "sofia": {"nombre": "Sofía (Bolivia)", "motor": "edge", "voz": "es-BO-SofiaNeural", "tono": "+15Hz", "velocidad": "+6%"},
    "ximena": {"nombre": "Ximena joven (España)", "motor": "edge", "voz": "es-ES-XimenaNeural", "tono": "+10Hz", "velocidad": "+4%"},
    "paloma": {"nombre": "Paloma (EUA)", "motor": "edge", "voz": "es-US-PalomaNeural", "tono": "+20Hz", "velocidad": "+6%"},
    "salome": {"nombre": "Salomé (Colombia)", "motor": "edge", "voz": "es-CO-SalomeNeural", "tono": "+20Hz", "velocidad": "+6%"},
    "windows_juvenil": {"nombre": "Windows juvenil (sin internet)", "motor": "windows", "semitonos": 3.0, "rapidez": 1},
    "windows": {"nombre": "Windows (la de hoy, sin internet)", "motor": "windows", "semitonos": 0.0, "rapidez": 0},
}
FRASE_PRUEBA = "¡Hola! Soy DESOFÍ. Te noto un poquito cansado, ¿tomamos un descanso?"


def subir_tono(x, semitonos):
    """Sube el tono sin cambiar la duración: estira el audio (WSOLA, ventanas con traslape que buscan la
    mejor coincidencia) y luego lo remuestrea. Suficiente para +2…+4 semitonos de voz."""
    if not semitonos or len(x) < 2048:
        return x
    f = 2 ** (semitonos / 12.0)
    n, hop_out, tol = 1024, 256, 160
    hop_in = hop_out / f
    win = np.hanning(n)
    largo = int(len(x) * f) + n
    y = np.zeros(largo)
    norm = np.zeros(largo)
    pos_in, pos_out, prev = 0.0, 0, None
    while int(pos_in) + n + tol < len(x) and pos_out + n < largo:
        c = int(pos_in)
        if prev is not None:
            ini, fin = max(0, c - tol), min(len(x) - n, c + tol)
            mejor, best = c, -1e18
            for k in range(ini, fin, 8):
                v = float(np.dot(x[k:k + n // 2], prev))
                if v > best:
                    best, mejor = v, k
            c = mejor
        seg = x[c:c + n]
        y[pos_out:pos_out + n] += seg * win
        norm[pos_out:pos_out + n] += win
        prev = x[c + hop_out:c + hop_out + n // 2] if c + hop_out + n // 2 <= len(x) else x[c:c + n // 2]
        pos_in += hop_in
        pos_out += hop_out
    y = y[:pos_out] / np.maximum(norm[:pos_out], 1e-3)
    t = np.linspace(0, len(y) - 1, int(len(y) / f))
    return np.interp(t, np.arange(len(y)), y)


def _edge(texto, voz, tono="+0Hz", velocidad="+0%"):
    import asyncio

    import edge_tts
    import miniaudio

    async def gen():
        datos = bytearray()
        async for t in edge_tts.Communicate(texto, voz, rate=velocidad, pitch=tono).stream():
            if t["type"] == "audio":
                datos.extend(t["data"])
        return bytes(datos)
    mp3 = asyncio.run(asyncio.wait_for(gen(), timeout=8))
    d = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=FS)
    return np.frombuffer(d.samples, dtype=np.int16).astype(np.float32)


def _windows(texto, rapidez=0):
    if os.name != "nt":
        raise RuntimeError("System.Speech solo existe en Windows")
    ruta = os.path.join(tempfile.gettempdir(), f"desofi_tts_{os.getpid()}.wav")
    t = texto.replace("'", "").replace('"', "")
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "foreach ($v in $s.GetInstalledVoices()) { if ($v.VoiceInfo.Culture.Name -like 'es-*') { $s.SelectVoice($v.VoiceInfo.Name); break } }; "
          "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono); "
          f"$s.Rate = {int(rapidez)}; $s.SetOutputToWaveFile('{ruta}', $f); $s.Speak('{t}'); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], timeout=20,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
    return _leer_wav(ruta)


class VozSalida:
    """decir(texto) no bloquea: una cola y un hilo sintetizan y mandan el audio en orden."""

    def __init__(self, app, carpeta_cache):
        self.app, self.cache = app, carpeta_cache
        os.makedirs(carpeta_cache, exist_ok=True)
        self.cola = queue.Queue(maxsize=6)
        self.ultimo_motor = None
        threading.Thread(target=self._hilo, daemon=True).start()

    def decir(self, texto, escuchar=False):
        """escuchar=True: al terminar de mandar el audio se pide a la ESP32 que escuche la respuesta sin botón
        (la ESP32 espera a que termine de sonar antes de abrir el micrófono)."""
        if not texto:
            return
        try:
            self.cola.put_nowait((texto, escuchar, None))
        except queue.Full:
            pass

    def preset(self, clave=None):
        clave = clave or self.app.cfg.get("voz_preset") or "dalia_juvenil"
        return clave, PRESETS.get(clave, PRESETS["dalia_juvenil"])

    def sintetizar(self, texto, clave=None):
        """Una sola voz para todo: la del preset elegido en Ajustes (también se usa para las frases del firmware)."""
        clave, pr = self.preset(clave)
        firma = json.dumps(pr, sort_keys=True)
        ruta = os.path.join(self.cache, hashlib.md5(f"{firma}|{texto}".encode("utf-8")).hexdigest()[:16] + ".wav")
        if os.path.exists(ruta):
            return _leer_wav(ruta).astype(np.int16)
        pcm, motor = None, None
        if pr["motor"] == "edge":
            try:
                pcm, motor = _edge(texto, pr["voz"], pr.get("tono", "+0Hz"), pr.get("velocidad", "+0%")), "edge-tts"
            except Exception as e:  # noqa: BLE001  (sin internet o sin la librería)
                print(f"Voz: edge-tts no disponible ({type(e).__name__}); uso la voz de Windows juvenil")
                pr = PRESETS["windows_juvenil"]
        if pcm is None:
            pcm, motor = subir_tono(_windows(texto, pr.get("rapidez", 0)), pr.get("semitonos", 0)), "Windows"
        pcm = _pulir(pcm)
        if motor == "edge-tts" or pr["motor"] == "windows":
            _guardar_wav(ruta, pcm)
        self.ultimo_motor = motor
        return pcm

    def probar(self, clave):
        """Dice la frase de prueba con un preset (por la salida elegida)."""
        try:
            self.cola.put_nowait((FRASE_PRUEBA, False, clave))
        except queue.Full:
            pass

    def _hilo(self):
        while True:
            texto, escuchar, clave = self.cola.get()
            try:
                pcm = self.sintetizar(texto, clave)
                destino = self.app.cfg.get("salida_audio") or "desofi"
                enviado = False
                if destino in ("desofi", "ambos"):
                    enviado = self.enviar_desofi(pcm)
                if destino in ("pc", "ambos") or (not enviado and self.app.cfg.get("audio_respaldo_pc", True)):
                    self.tocar_pc(pcm)
                if escuchar:
                    self.app.pedir_escucha(5)
            except Exception as e:  # noqa: BLE001
                print(f"Voz: no pude decir «{texto[:40]}…»: {e}")

    def enviar_desofi(self, pcm):
        m = self.app.motor
        enlace = getattr(m, "enlace", None) if m else None
        if enlace is None or self.app.demo:
            return False
        e = enlace.e
        try:
            datos = pcm.astype("<i2").tobytes()
            paso = TROZO * 2
            for i, k in enumerate(range(0, len(datos), paso)):
                e.enviar(t="pcm", i=i, d=base64.b64encode(datos[k:k + paso]).decode("ascii"))
                time.sleep(PAUSA_TROZO)
            e.enviar(t="pcm", fin=1, n=len(pcm))
            return True
        except Exception as ex:  # noqa: BLE001
            print(f"Voz: no pude mandar el audio a DESOFÍ: {ex}")
            return False

    @staticmethod
    def tocar_pc(pcm):
        if os.name != "nt":
            return
        import winsound
        ruta = os.path.join(tempfile.gettempdir(), f"desofi_pc_{os.getpid()}.wav")
        _guardar_wav(ruta, pcm)
        winsound.PlaySound(ruta, winsound.SND_FILENAME)
