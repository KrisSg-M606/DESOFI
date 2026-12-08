"""DESOFÍ · Instala el reconocimiento de voz en la laptop (Google + Vosk).

  1. pip install SpeechRecognition vosk rapidfuzz   (en el entorno desofi_env)
  2. Descarga el modelo vosk-model-small-es-0.42 (≈ 39 MB, Alpha Cephei, Apache 2.0) a C:\\DESOFI\\modelos
     (ruta sin acentos: Kaldi falla con «Desofí»). Si la descarga falla, bájalo con el navegador desde
     https://alphacephei.com/vosk/models y vuelve a correr esto: lo busca en Descargas.
  3. Revisa que los dos motores respondan y, si está la memoria con el dataset, prueba 2 clips por comando.

Uso:  9_instalar_voz_pc.bat   (o)   python instalar_voz_pc.py [--zip ruta.zip] [--sin-prueba]
"""
import argparse
import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
VIS = AQUI.parent / "04_vision"
MODELO = "vosk-model-small-es-0.42"
URL = f"https://alphacephei.com/vosk/models/{MODELO}.zip"
DESTINO = Path(os.environ.get("DESOFI_MODELOS", r"C:\DESOFI\modelos"))
PAQUETES = ["SpeechRecognition>=3.10", "vosk>=0.3.45", "rapidfuzz>=3.0"]


def paso(n, txt):
    print(f"\n[{n}/3] {txt}", flush=True)


def modelo_listo(carpeta):
    return (carpeta / "am" / "final.mdl").exists() and (carpeta / "conf" / "model.conf").exists()


def descargar(url, destino):
    tmp = destino.with_suffix(".zip.part")
    with urllib.request.urlopen(url, timeout=30) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        hecho, ult, t0 = 0, -1, time.time()
        while True:
            bloque = r.read(1 << 16)
            if not bloque:
                break
            f.write(bloque)
            hecho += len(bloque)
            pct = int(100 * hecho / total) if total else -1
            if pct != ult and (pct % 5 == 0 or pct < 0):
                ult = pct
                vel = hecho / 1e6 / max(0.1, time.time() - t0)
                print(f"\r  {hecho / 1e6:5.1f} / {total / 1e6:.1f} MB ({pct} %) · {vel:.1f} MB/s   ", end="", flush=True)
    print()
    if total and hecho != total:
        raise OSError(f"descarga incompleta ({hecho} de {total} bytes)")
    tmp.replace(destino)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", help="zip del modelo ya descargado (si la descarga automática falla)")
    ap.add_argument("--sin-prueba", action="store_true", help="no probar con el dataset al final")
    ap.add_argument("--datos", default=os.environ.get("DESOFI_DATOS", r"D:\DESOFI_datos"))
    a = ap.parse_args()
    print("DESOFÍ · Instalando el reconocimiento de voz en la laptop (Google + Vosk)")
    print(f"  Python: {sys.executable}")

    paso(1, "Paquetes de Python: " + ", ".join(p.split(">")[0] for p in PAQUETES))
    rc = subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *PAQUETES])
    if rc != 0:
        print("  ✗ pip falló. ¿Hay internet? Vuelve a correr este archivo.")
        return 1

    paso(2, f"Modelo de Vosk en español ({MODELO})")
    carpeta = DESTINO / MODELO
    if modelo_listo(carpeta):
        print(f"  ✓ ya estaba en {carpeta}")
    else:
        DESTINO.mkdir(parents=True, exist_ok=True)
        zip_ruta = Path(a.zip) if a.zip else None
        if not zip_ruta:
            for cand in (DESTINO / f"{MODELO}.zip", Path.home() / "Downloads" / f"{MODELO}.zip",
                         Path.home() / "Descargas" / f"{MODELO}.zip"):
                if cand.exists():
                    zip_ruta = cand
                    print(f"  Uso el zip que ya estaba: {cand}")
                    break
        if not zip_ruta:
            zip_ruta = DESTINO / f"{MODELO}.zip"
            print(f"  Descargando {URL}")
            try:
                descargar(URL, zip_ruta)
            except Exception as e:  # noqa: BLE001
                print(f"  ✗ No se pudo descargar ({e}).")
                print(f"    Bájalo con el navegador: {URL}")
                print("    Déjalo en Descargas y vuelve a correr 9_instalar_voz_pc.bat")
                return 1
        print(f"  Descomprimiendo en {DESTINO}…")
        try:
            with zipfile.ZipFile(zip_ruta) as z:
                z.extractall(DESTINO)
        except zipfile.BadZipFile:
            print(f"  ✗ {zip_ruta} está dañado. Bórralo y vuelve a correr esto.")
            return 1
        if not modelo_listo(carpeta):
            print(f"  ✗ No quedó el modelo en {carpeta}. Revisa el contenido del zip.")
            return 1
        if zip_ruta.parent == DESTINO:
            try:
                zip_ruta.unlink()
            except OSError:
                pass
        mb = sum(f.stat().st_size for f in carpeta.rglob("*") if f.is_file()) / 1e6
        print(f"  ✓ Modelo listo: {carpeta} ({mb:.0f} MB)")

    paso(3, "Revisión de los dos motores")
    reco = VIS / "reconocedor_voz.py"
    rc = subprocess.call([sys.executable, "-u", str(reco), "--revisar"], cwd=str(VIS))
    dataset = Path(a.datos) / "dataset_voz"
    if not a.sin_prueba and dataset.is_dir():
        print(f"\nPrueba rápida con el dataset de Diego ({dataset}), 2 clips por comando:")
        subprocess.call([sys.executable, "-u", str(reco), "--probar", str(dataset), "--por-clase", "2"], cwd=str(VIS))
    print("\nListo. La app de visión (DESOFI_INICIAR.bat o 13_DEMO_vision_con_ESP32.bat) ya usa Google + Vosk sola.")
    print("Para probar SOLO la voz con la ESP32 (sin cámara): 05_voz\\11_voz_pc_con_ESP32.bat")
    return 0 if rc == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
