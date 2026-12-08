"""DESOFÍ · Voces neuronales para las frases de DESOFÍ (7 dic 2026).

Antes: las 7 frases se generaron con MBROLA (difonos: suena robótica). Ahora se generan con las voces
neuronales de Microsoft Edge (las mismas de «Leer en voz alta» de Edge) usando la librería libre edge-tts:
  - gratis, sin cuenta ni clave, voces naturales en español de México (Dalia, Jorge…), España, Colombia…
  - necesita internet SOLO al generar; luego los WAV y frases_voz.h quedan en el proyecto (la ESP32 no
    necesita internet para hablar).
  - Se manda a Microsoft únicamente el TEXTO de las frases (nada tuyo).

Qué genera (con respaldo de lo anterior en _viejo\\):
  04_vision\\voz_pc\\*.wav + frases.json     → las frases por la laptop (la app y desofi_vision.py)
  03_firmware\\...\\desofi_fw\\frases_voz.h   → las mismas frases dentro del firmware (16 kHz, 16 bits, mono)

Uso:
  python generar_voz_neural.py --muestras            escucha 6 voces con la misma frase (05_voz\\muestras_voces)
  python generar_voz_neural.py --voz es-MX-DaliaNeural            genera todo con esa voz
  python generar_voz_neural.py --voz es-MX-DaliaNeural --velocidad -5% --tono +2Hz
  python generar_voz_neural.py --solo-pc               no toca frases_voz.h (solo los WAV de la laptop)
Instalar (una vez):  pip install edge-tts miniaudio      (o 13_instalar_voces_neurales.bat)

Alternativa sin internet: Piper (https://github.com/rhasspy/piper), voces es_MX «claude» o es_ES «davefx»:
genera un WAV por frase y pásalo con --desde-wavs CARPETA (mismos nombres: hola.wav, cansado.wav, …).
"""
import argparse
import asyncio
import datetime as dt
import json
import os
import shutil
import sys
import wave

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
VOZ_PC = os.path.join(RAIZ, "04_vision", "voz_pc")
FW_H = os.path.join(RAIZ, "03_firmware", "DESOFI_banco_pruebas", "desofi_fw", "frases_voz.h")
VIEJO = os.path.join(RAIZ, "_viejo")
FS = 16000

# nombre (lo usa el firmware) → texto. Si existe frases_desofi.json junto a este script, se usa ese.
FRASES = [
    ("hola", "Hola, soy Desofí. Estoy lista para acompañarte."),
    ("cansado", "Te noto cansado. ¿Tomamos un descanso?"),
    ("descansa", "¡Descansa ya! Llevas mucho tiempo sin parar."),
    ("entendido", "Entendido."),
    ("no_entendi", "No te entendí. ¿Puedes repetirlo?"),
    ("pausa", "Pausa iniciada. Vuelvo contigo en cinco minutos."),
    ("regreso", "Ya pasaron cinco minutos. ¿Seguimos?"),
]
MUESTRAS = ["es-MX-DaliaNeural", "es-MX-JorgeNeural", "es-US-PalomaNeural", "es-CO-SalomeNeural",
            "es-ES-ElviraNeural", "es-AR-ElenaNeural"]
FRASE_MUESTRA = "Hola, soy Desofí. Te noto cansado. ¿Tomamos un descanso de cinco minutos?"


def tts_mp3(texto, voz, velocidad="+0%", tono="+0Hz", volumen="+0%"):
    import edge_tts

    async def _gen():
        c = edge_tts.Communicate(texto, voz, rate=velocidad, pitch=tono, volume=volumen)
        datos = bytearray()
        async for trozo in c.stream():
            if trozo["type"] == "audio":
                datos.extend(trozo["data"])
        return bytes(datos)
    return asyncio.run(_gen())


def mp3_a_pcm16k(mp3):
    import miniaudio
    d = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=FS)
    return np.frombuffer(d.samples, dtype=np.int16).astype(np.float32)


def leer_wav(ruta):
    with wave.open(ruta, "rb") as w:
        n, fs, ch, ancho = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
        x = np.frombuffer(w.readframes(n), dtype=np.int16 if ancho == 2 else np.uint8).astype(np.float32)
    if ancho == 1:
        x = (x - 128) * 256
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if fs != FS:  # remuestreo lineal (suficiente para voz)
        t = np.arange(0, len(x) / fs, 1 / FS)
        x = np.interp(t, np.arange(len(x)) / fs, x)
    return x


def pulir(x, margen_s=0.12, pico=0.89):
    """Quita silencio al inicio/fin, deja un margen, normaliza el pico y suaviza 5 ms en los bordes."""
    if not len(x):
        return np.zeros(0, np.int16)
    env = np.abs(x)
    umbral = max(200.0, env.max() * 0.02)
    voz = np.where(env > umbral)[0]
    if len(voz):
        m = int(margen_s * FS)
        x = x[max(0, voz[0] - m): min(len(x), voz[-1] + m)]
    x = x / (np.abs(x).max() + 1e-9) * (pico * 32767)
    r = int(0.005 * FS)
    if len(x) > 2 * r:
        rampa = np.linspace(0, 1, r)
        x[:r] *= rampa
        x[-r:] *= rampa[::-1]
    return np.clip(np.round(x), -32768, 32767).astype(np.int16)


def guardar_wav(ruta, pcm):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FS)
        w.writeframes(pcm.tobytes())


def escribir_h(ruta, frases_pcm, voz):
    lineas = [f"// DESOFÍ · frases de voz femenina (voz neuronal {voz}, generadas con edge-tts el {dt.date.today()})",
              "// 16 kHz, 16 bits, mono. Generado con 05_voz/generar_voz_neural.py. NO editar a mano.",
              "#pragma once", "#include <stdint.h>"]
    for nombre, _, pcm in frases_pcm:
        lineas.append(f"static const int16_t VOZ_{nombre.upper()}[{len(pcm)}] = {{{','.join(map(str, pcm.tolist()))}}};")
    lineas.append("struct FraseVoz { const char *nombre; const char *texto; const int16_t *datos; uint32_t n; };")
    lineas.append("static const FraseVoz FRASES[] = {")
    lineas.append(",\n".join(f'  {{"{n}", "{t}", VOZ_{n.upper()}, {len(p)}}}' for n, t, p in frases_pcm))
    lineas.append("};")
    lineas.append(f"static const int NFRASES = {len(frases_pcm)};")
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas) + "\n")
    os.replace(tmp, ruta)


def respaldar(rutas, motivo="antes_voz_neural"):
    os.makedirs(VIEJO, exist_ok=True)
    sello = dt.date.today().isoformat()
    for r in rutas:
        if os.path.isfile(r):
            base, ext = os.path.splitext(os.path.basename(r))
            destino = os.path.join(VIEJO, f"{base}_{sello}_{motivo}{ext}")
            if not os.path.exists(destino):
                shutil.copy2(r, destino)
        elif os.path.isdir(r):
            destino = os.path.join(VIEJO, f"{os.path.basename(r)}_{sello}_{motivo}")
            if not os.path.exists(destino):
                shutil.copytree(r, destino)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voz", default="es-MX-DaliaNeural", help="nombre de la voz (edge-tts --list-voices | findstr es-)")
    ap.add_argument("--velocidad", default="+0%", help="p. ej. -8%% más lenta, +5%% más rápida")
    ap.add_argument("--tono", default="+0Hz", help="p. ej. +3Hz más aguda")
    ap.add_argument("--muestras", action="store_true", help="solo genera muestras de varias voces para elegir")
    ap.add_argument("--solo-pc", action="store_true", help="no reescribe frases_voz.h del firmware")
    ap.add_argument("--desde-wavs", help="usar WAV ya hechos (Piper, grabaciones) en vez de edge-tts")
    a = ap.parse_args()

    if a.muestras:
        carpeta = os.path.join(AQUI, "muestras_voces")
        os.makedirs(carpeta, exist_ok=True)
        for voz in MUESTRAS:
            try:
                pcm = pulir(mp3_a_pcm16k(tts_mp3(FRASE_MUESTRA, voz, a.velocidad, a.tono)))
                guardar_wav(os.path.join(carpeta, f"{voz}.wav"), pcm)
                print(f"  {voz:24s} {len(pcm) / FS:4.1f} s")
            except Exception as e:  # noqa: BLE001
                print(f"  {voz:24s} falló: {e}")
        print(f"\nEscúchalas en {carpeta} y luego:  python generar_voz_neural.py --voz <la que te guste>")
        if os.name == "nt":
            os.startfile(carpeta)  # noqa: S606
        return

    textos = FRASES
    propio = os.path.join(AQUI, "frases_desofi.json")
    if os.path.exists(propio):
        with open(propio, encoding="utf-8") as f:
            textos = list(json.load(f).items())
        print(f"Usando los textos de {propio}")

    frases_pcm = []
    for nombre, texto in textos:
        try:
            if a.desde_wavs:
                x = leer_wav(os.path.join(a.desde_wavs, nombre + ".wav"))
            else:
                x = mp3_a_pcm16k(tts_mp3(texto, a.voz, a.velocidad, a.tono))
        except Exception as e:  # noqa: BLE001
            sys.exit(f"No pude generar «{nombre}»: {e}\n¿Hay internet? ¿Instalaste edge-tts y miniaudio?")
        pcm = pulir(x)
        frases_pcm.append((nombre, texto, pcm))
        print(f"  {nombre:11s} {len(pcm) / FS:4.1f} s  «{texto}»")

    total_kb = sum(len(p) for _, _, p in frases_pcm) * 2 / 1024
    print(f"Total: {total_kb:.0f} KB de audio en el firmware")
    if total_kb > 1500:
        print("AVISO: pasa de 1.5 MB; la partición de 3 MB aún alcanza, pero revisa el tamaño al compilar.")

    respaldar([VOZ_PC] + ([] if a.solo_pc else [FW_H]))
    os.makedirs(VOZ_PC, exist_ok=True)
    mapa = {}
    for nombre, texto, pcm in frases_pcm:
        guardar_wav(os.path.join(VOZ_PC, nombre + ".wav"), pcm)
        mapa[texto] = nombre + ".wav"
    with open(os.path.join(VOZ_PC, "frases.json"), "w", encoding="utf-8") as f:
        json.dump(mapa, f, ensure_ascii=False, indent=1)
    with open(os.path.join(VOZ_PC, "LEEME.txt"), "w", encoding="utf-8") as f:
        f.write(f"Frases de DESOFÍ con voz neuronal {a.voz} (edge-tts, {dt.date.today()}). Las mismas de frases_voz.h.\n"
                "Se regeneran con 05_voz\\generar_voz_neural.py. Las anteriores (MBROLA) están en _viejo\\.\n")
    print(f"WAV de la laptop: {VOZ_PC}")
    if not a.solo_pc:
        escribir_h(FW_H, frases_pcm, a.voz if not a.desde_wavs else "WAV propios")
        print(f"Firmware: {FW_H}\n→ Vuelve a subir desofi_fw a la ESP32 para que DESOFÍ hable con la voz nueva.")


if __name__ == "__main__":
    main()
