"""DESOFÍ · Prepara el dataset del modelo de voz (13 clases) como MFCC de 49 x 10.

Fuentes:
  Propio     dataset_voz/<palabra>/<persona>_<palabra>_<nnn>.wav   (grabar_comandos.py, micrófono INMP441)
  Speech Commands v0.02 (opcional, se lee directo del .tar.gz, sin descomprimir):
             _background_noise_  → clase _ruido y ruido para mezclar
             palabras en inglés  → clase _otras (se excluye "no", que suena igual en español)
  MSWC español (opcional, carpeta de descargar_mswc.py, 3 dic):
             <clase>/mswc_*.wav  → más voces para sí, no, pausa, luz, ayuda… y palabras en español para _otras

Filtro: los clips de Speech Commands y de MSWC pasan por el mismo pasa-altos de 100 Hz que la ESP32.

Aumento de datos (solo para entrenar; cada muestra limpia también se guarda tal cual):
  tono/velocidad 0.85–1.18x (7 de cada 10) · desplazamiento en el tiempo ±100 ms · ganancia 0.5–2x ·
  ruido mezclado a 5–25 dB SNR

Ejemplo:
  python preparar_voz.py --propio D:/DESOFI_datos/dataset_voz ^
     --speech-commands D:/DESOFI_datos/datasets_publicos/speech_commands_v0.02.tar.gz ^
     --mswc D:/DESOFI_datos/datasets_publicos/mswc_es ^
     --salida datos_prep/voz_mfcc.npz
"""
import argparse
import io
import json
import os
import random
import sys
import tarfile
import wave

import numpy as np

from voz_mfcc import CUADROS, MUESTRAS, NMFCC, SR, mfcc, recortar_1s

CLASES = ["si", "no", "pausa", "cancela", "estoy_bien", "cuanto_llevo", "repite", "sube", "baja", "ayuda", "luz",
          "_ruido", "_otras"]
EXCLUIR_SC = {"no", "_background_noise_"}


def leer_wav(fuente):
    with wave.open(fuente, "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            return None
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    if sr != SR:  # remuestreo lineal simple (Speech Commands ya viene a 16 kHz)
        t = np.linspace(0, len(a) - 1, int(len(a) * SR / sr))
        a = np.interp(t, np.arange(len(a)), a).astype(np.int16)
    return a


# Pasa-altos Butterworth de 2.º orden en 100 Hz: los MISMOS coeficientes que convertir() de la
# prueba 04 y convertirVoz() del firmware. Las grabaciones propias ya vienen filtradas por la
# ESP32; los clips de Speech Commands se filtran aquí para que todo el dataset suene igual.
HPF_B = (0.972613898, -1.945227797, 0.972613898)
HPF_A = (1.0, -1.944477658, 0.945977936)


def pasa_altos(a):
    if a is None:
        return None
    x = a.astype(np.float64)
    try:
        from scipy.signal import lfilter
        y = lfilter(HPF_B, HPF_A, x)
    except ImportError:  # respaldo sin SciPy (más lento)
        y = np.zeros_like(x)
        x1 = x2 = y1 = y2 = 0.0
        b0, b1, b2 = HPF_B
        _, a1, a2 = HPF_A
        for i, v in enumerate(x):
            o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, v, y1, o
            y[i] = o
    return np.clip(y, -32768, 32767).astype(np.int16)


def mezclar(señal, ruido, snr_db, rnd):
    s = señal.astype(np.float32)
    if len(ruido) < len(s):
        ruido = np.tile(ruido, len(s) // len(ruido) + 1)
    ini = rnd.randrange(0, len(ruido) - len(s) + 1)
    r = ruido[ini: ini + len(s)].astype(np.float32)
    ps, pr = np.mean(s ** 2) + 1e-9, np.mean(r ** 2) + 1e-9
    r *= np.sqrt(ps / (pr * 10 ** (snr_db / 10)))
    return np.clip(s + r, -32768, 32767).astype(np.int16)


def cambiar_voz(x, factor):
    """Remuestrea la grabación: factor > 1 = voz más aguda y rápida, < 1 = más grave y lenta. Con ±15 % una sola
    persona «suena» como varias (técnica de perturbación de velocidad/tono para que el modelo no aprenda la voz
    de quien grabó, sino la palabra). Regresa a 1 s centrando la palabra."""
    n = len(x)
    y = np.interp(np.arange(0, n, factor), np.arange(n), x).astype(np.float32)
    if len(y) >= n:
        ini = (len(y) - n) // 2
        return y[ini: ini + n]
    falta = n - len(y)
    return np.pad(y, (falta // 2, falta - falta // 2))


def aumentar(a, ruidos, rnd):
    x = a.astype(np.float32)
    if rnd.random() < 0.7:  # 3 dic: 7 de cada 10 copias con otro tono/velocidad
        x = cambiar_voz(x, rnd.uniform(0.85, 1.18))
    corr = rnd.randint(-1600, 1600)  # ±100 ms
    x = np.roll(x, corr)
    if corr > 0:
        x[:corr] = 0
    elif corr < 0:
        x[corr:] = 0
    x *= rnd.uniform(0.5, 2.0)
    x = np.clip(x, -32768, 32767).astype(np.int16)
    if ruidos and rnd.random() < 0.8:
        x = mezclar(x, rnd.choice(ruidos), rnd.uniform(5, 25), rnd)
    return x


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--propio", required=True, help="carpeta dataset_voz (una subcarpeta por palabra)")
    ap.add_argument("--speech-commands", help="speech_commands_v0.02.tar.gz (o la carpeta ya descomprimida)")
    ap.add_argument("--mswc", help="carpeta de descargar_mswc.py (clips de MSWC en español, una subcarpeta por clase)")
    ap.add_argument("--aumentos-mswc", type=int, default=1, help="copias aumentadas por clip de comando de MSWC")
    ap.add_argument("--salida", default="datos_prep/voz_mfcc.npz")
    ap.add_argument("--aumentos", type=int, default=6, help="copias aumentadas por grabación propia")
    ap.add_argument("--otras-sc", type=int, default=1500, help="palabras de Speech Commands para _otras")
    ap.add_argument("--ruido-sc", type=int, default=600, help="recortes de 1 s de ruido de Speech Commands")
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()
    rnd = random.Random(a.semilla)
    nrnd = np.random.default_rng(a.semilla)

    # ---- grabaciones propias
    propias = []  # (audio_1s, clase, persona)
    for ic, clase in enumerate(CLASES):
        carpeta = os.path.join(a.propio, clase)
        if not os.path.isdir(carpeta):
            continue
        for f in sorted(os.listdir(carpeta)):
            if not f.lower().endswith(".wav"):
                continue
            audio = leer_wav(os.path.join(carpeta, f))
            if audio is None:
                continue
            persona = f.split("_")[0].lower()
            propias.append((recortar_1s(audio), ic, persona))
    if not propias:
        sys.exit(f"No hay grabaciones en {a.propio}. Graba con grabar_comandos.py primero.")
    print(f"Grabaciones propias: {len(propias)} · personas: {sorted({p for _, _, p in propias})}")

    # ---- Speech Commands
    ruidos_largos, otras_sc = [], []
    if a.speech_commands:
        print("Leyendo Speech Commands (puede tardar unos minutos)...")
        if os.path.isdir(a.speech_commands):
            entradas = []
            for d, _, fs in os.walk(a.speech_commands):
                entradas += [os.path.join(d, f) for f in fs if f.endswith(".wav")]
            nombre = lambda e: os.path.relpath(e, a.speech_commands).replace("\\", "/")
            abrir = lambda e: open(e, "rb")
        else:
            tar = tarfile.open(a.speech_commands, "r:gz")
            entradas = [m for m in tar.getmembers() if m.isfile() and m.name.endswith(".wav")]
            nombre = lambda m: m.name.lstrip("./")
            abrir = lambda m: io.BytesIO(tar.extractfile(m).read())
        ruido_e = [e for e in entradas if nombre(e).startswith("_background_noise_/")]
        palabras_e = [e for e in entradas if nombre(e).split("/")[0] not in EXCLUIR_SC and "/" in nombre(e)]
        # En un .tar.gz ir hacia atrás obliga a descomprimir desde el inicio: todo se lee en el orden del archivo,
        # en una sola pasada (ruido + palabras elegidas). Leídos al azar, 1500 clips tardarían horas.
        orden = (lambda e: e.offset_data) if not os.path.isdir(a.speech_commands) else (lambda e: e)
        elegidas = rnd.sample(palabras_e, min(a.otras_sc, len(palabras_e)))
        es_ruido = {nombre(e) for e in ruido_e}
        for e in sorted(ruido_e + elegidas, key=orden):
            w = pasa_altos(leer_wav(abrir(e)))
            if w is None:
                continue
            if nombre(e) in es_ruido:
                ruidos_largos.append(w)
            else:
                hablante = os.path.basename(nombre(e)).split("_")[0]
                otras_sc.append((recortar_1s(w), "sc_" + hablante))
        print(f"  ruido de fondo: {len(ruidos_largos)} archivos · palabras para _otras: {len(otras_sc)}")

    # ---- MSWC en español (voces de miles de personas de Common Voice)
    mswc = []  # (audio_1s, clase)
    if a.mswc and os.path.isdir(a.mswc):
        for ic, clase in enumerate(CLASES):
            carpeta = os.path.join(a.mswc, clase)
            if not os.path.isdir(carpeta):
                continue
            for f in sorted(os.listdir(carpeta)):
                if f.lower().endswith(".wav"):
                    try:
                        w = pasa_altos(leer_wav(os.path.join(carpeta, f)))
                    except (wave.Error, EOFError):
                        w = None
                    if w is not None and len(w):
                        mswc.append((recortar_1s(w), ic))
        cuenta_m = {}
        for _, c in mswc:
            cuenta_m[CLASES[c]] = cuenta_m.get(CLASES[c], 0) + 1
        print(f"MSWC español: {len(mswc)} clips · " + ", ".join(f"{k} {v}" for k, v in sorted(cuenta_m.items())))
    elif a.mswc:
        print(f"Aviso: no existe {a.mswc}; se entrena sin MSWC.")

    ruidos = list(ruidos_largos) + [x for x, c, _ in propias if CLASES[c] == "_ruido"]

    X, y, grupo, aumentada = [], [], [], []

    def agregar(audio, clase, g, aum):
        X.append(mfcc(audio)); y.append(clase); grupo.append(g); aumentada.append(aum)

    i_ruido, i_otras = CLASES.index("_ruido"), CLASES.index("_otras")
    for n, (audio, clase, persona) in enumerate(propias, 1):
        agregar(audio, clase, persona, False)
        for _ in range(a.aumentos):
            agregar(aumentar(audio, ruidos, rnd), clase, persona, True)
        if n % 200 == 0:
            print(f"  {n}/{len(propias)} grabaciones propias procesadas")
    for audio, clase in mswc:  # grupo «mswc»: siempre en entrenamiento, nunca cuenta como persona propia
        gan = (audio.astype(np.float32) * rnd.uniform(0.3, 2.0)).clip(-32768, 32767).astype(np.int16)
        agregar(gan, clase, "mswc", False)
        if clase != i_otras:
            for _ in range(a.aumentos_mswc):
                agregar(aumentar(audio, ruidos, rnd), clase, "mswc", True)
    for audio, g in otras_sc:
        agregar((audio.astype(np.float32) * rnd.uniform(0.3, 2.0)).clip(-32768, 32767).astype(np.int16), i_otras, g, False)
    for k in range(a.ruido_sc if ruidos_largos else 0):
        r = rnd.choice(ruidos_largos)
        ini = rnd.randrange(0, max(1, len(r) - MUESTRAS))
        trozo = (r[ini: ini + MUESTRAS].astype(np.float32) * rnd.uniform(0.05, 1.5)).clip(-32768, 32767).astype(np.int16)
        agregar(trozo, i_ruido, "sc_ruido", False)
    # silencio casi absoluto (ruido eléctrico muy bajo)
    for k in range(100):
        agregar((nrnd.normal(0, rnd.uniform(2, 40), MUESTRAS)).astype(np.int16), i_ruido, "sintetico", False)

    X = np.array(X, dtype=np.float32).reshape(-1, CUADROS, NMFCC)
    y = np.array(y, dtype=np.uint8)
    os.makedirs(os.path.dirname(os.path.abspath(a.salida)), exist_ok=True)
    np.savez_compressed(a.salida, X=X, y=y, grupo=np.array(grupo), aumentada=np.array(aumentada))
    cuenta = {CLASES[i]: int((y == i).sum()) for i in range(len(CLASES))}
    with open(os.path.splitext(a.salida)[0] + "_resumen.json", "w", encoding="utf-8") as f:
        json.dump({"clases": CLASES, "por_clase": cuenta, "total": int(len(y)), "clips_mswc": len(mswc),
                   "personas_propias": sorted({p for _, _, p in propias})}, f, indent=2, ensure_ascii=False)
    print("\nMuestras por clase (incluye aumentadas):")
    for c, n in cuenta.items():
        print(f"  {c:14s} {n:6d}")
    print(f"Guardado: {a.salida}")


if __name__ == "__main__":
    main()
