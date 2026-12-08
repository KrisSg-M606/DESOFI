"""DESOFÍ · Descarga palabras en español del Multilingual Spoken Words Corpus (MSWC de MLCommons, CC-BY 4.0).

Lee los .tar.gz de Hugging Face EN STREAMING y guarda solo lo que sirve, así no ocupa gigas en disco:
  · clips de nuestros comandos de una palabra: sí, no, pausa, cancela, repite, sube, baja, ayuda, luz
    («estoy bien» y «cuánto llevo» son de dos palabras: MSWC no los tiene)
  · una muestra variada de otras palabras en español para la clase _otras (mejor que solo inglés)

Salida: <salida>/<clase>/mswc_<palabra>_<id>.wav (16 kHz, mono, 16 bits) + mswc_resumen.json + LEEME.txt
Se puede interrumpir y volver a correr: las partes terminadas se saltan.

Uso:
  python descargar_mswc.py --salida D:/DESOFI_datos/datasets_publicos/mswc_es
  python descargar_mswc.py --salida ... --carpeta-local D:/DESOFI_datos/datasets_publicos/mswc_descargas
      (si bajaste los .tar.gz con el navegador: 0.tar.gz, 1.tar.gz y 2.tar.gz de la partición test;
       los de dev renómbralos dev_0.tar.gz, dev_1.tar.gz, dev_2.tar.gz)
  python descargar_mswc.py --salida ... --particiones test dev     (el doble de clips, ≈ 3.5 GB de descarga)

Cita: Mazumder et al., «Multilingual Spoken Words Corpus», NeurIPS 2021 Datasets and Benchmarks. Licencia CC-BY 4.0.
"""
import argparse
import json
import os
import random
import re
import sys
import tarfile
import time
import urllib.request

BASE = "https://huggingface.co/datasets/MLCommons/ml_spoken_words/resolve/main/data/wav/es"
PARTES_CONOCIDAS = {"test": 3, "dev": 3}            # por si no se puede leer n_files.txt
MB_PARTES = {"test": 1730, "dev": 1730}              # solo para mostrar el tamaño
CLIPS_POR_PARTICION = 145000                         # medido: 2.tar.gz de test trae 11 846 clips en 141 MB

COMANDOS = {"si": "si", "sí": "si", "no": "no", "pausa": "pausa", "cancela": "cancela", "repite": "repite",
            "sube": "sube", "baja": "baja", "ayuda": "ayuda", "luz": "luz"}
# No van a _otras: son comandos, partes de comandos o variantes que se confunden con ellos
PARECIDAS = set(COMANDOS) | {
    "pausas", "pausar", "cancelar", "cancelo", "cancele", "cancelan", "repito", "repetir", "repita", "repiten",
    "subir", "subes", "subo", "suba", "suben", "bajar", "bajas", "bajo", "baje", "bajan", "ayudar", "ayudas",
    "ayudo", "ayude", "luces", "estoy", "bien", "cuánto", "cuanto", "cuánta", "cuanta", "llevo", "llevas", "sin"}
PATRON = re.compile(r"^(.+?)_common_voice_", re.UNICODE)


def palabra_de(nombre):
    """«sí_common_voice_es_123.wav» o «sí/common_voice_es_123.wav» → «sí»"""
    nombre = nombre.replace("\\", "/")
    base = nombre.rsplit("/", 1)[-1]
    m = PATRON.match(base)
    if m:
        return m.group(1).lower()
    if base.startswith("common_voice_") and "/" in nombre:
        return nombre.rsplit("/", 2)[-2].lower()
    return None


class Lector:
    """Envuelve la respuesta HTTP: cuenta bytes y muestra el avance."""

    def __init__(self, r, total, etiqueta):
        self.r, self.total, self.etiqueta, self.n, self.t0, self.ult = r, total, etiqueta, 0, time.time(), -1

    def read(self, k=-1):
        d = self.r.read(k)
        self.n += len(d)
        if self.total:
            pct = int(self.n * 100 / self.total)
            if pct != self.ult and (pct % 2 == 0 or pct == 100):
                self.ult = pct
                mbs = self.n / 1e6 / max(1e-3, time.time() - self.t0)
                falta = (self.total - self.n) / 1e6 / max(mbs, 1e-3)
                print(f"\r  {self.etiqueta}: {pct:3d} %  ({self.n / 1e6:6.0f} de {self.total / 1e6:.0f} MB · "
                      f"{mbs:4.1f} MB/s · faltan {falta / 60:4.1f} min)   ", end="", flush=True)
        return d


def abrir(url, intentos=3):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "DESOFI-UNITEC/1.0"})
            return urllib.request.urlopen(req, timeout=60)
        except Exception as e:  # noqa: BLE001
            if i == intentos - 1:
                raise
            print(f"  (reintento {i + 1}: {e})")
            time.sleep(3)


def n_partes(base, particion):
    try:
        return int(abrir(f"{base}/{particion}/n_files.txt").read().decode().strip())
    except Exception:  # noqa: BLE001
        return PARTES_CONOCIDAS.get(particion, 3)


def contar_existentes(salida):
    cuenta, palabras = {}, {}
    for clase in os.listdir(salida) if os.path.isdir(salida) else []:
        d = os.path.join(salida, clase)
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.endswith(".wav"):
                cuenta[clase] = cuenta.get(clase, 0) + 1
                if clase == "_otras":
                    w = f.split("_")[1] if f.count("_") >= 2 else "?"
                    palabras[w] = palabras.get(w, 0) + 1
    return cuenta, palabras


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--particiones", nargs="+", default=["test"], choices=["test", "dev", "train"])
    ap.add_argument("--comandos-max", type=int, default=400, help="clips por comando como máximo")
    ap.add_argument("--otras-max", type=int, default=2500, help="clips de otras palabras como máximo")
    ap.add_argument("--otras-por-palabra", type=int, default=4, help="máximo por palabra en _otras (variedad)")
    ap.add_argument("--carpeta-local", help="carpeta con los .tar.gz ya descargados con el navegador")
    ap.add_argument("--base", default=BASE, help="solo pruebas: otra dirección con la misma estructura")
    ap.add_argument("--semilla", type=int, default=7)
    a = ap.parse_args()
    if "train" in a.particiones:
        print("Aviso: «train» en WAV pesa decenas de GB. Usa test y dev.")
    rnd = random.Random(a.semilla)
    os.makedirs(a.salida, exist_ok=True)
    ruta_resumen = os.path.join(a.salida, "mswc_resumen.json")
    resumen = {"partes_listas": [], "partes_total": {}, "por_palabra_comando": {}}
    if os.path.exists(ruta_resumen):
        with open(ruta_resumen, encoding="utf-8") as f:
            resumen.update(json.load(f))
    cuenta, palabras_otras = contar_existentes(a.salida)
    # Los clips vienen en orden alfabético (a… en 0.tar.gz, tiene…útiles en 2.tar.gz): la probabilidad se calcula
    # para llegar al tope cerca del final, así _otras tiene palabras de toda la A a la Z y no solo de la A a la F.
    prob_otras = min(1.0, a.otras_max / (CLIPS_POR_PARTICION * len(a.particiones)))
    raros = []

    def guardar():
        resumen["por_clase"] = contar_existentes(a.salida)[0]
        resumen["fecha"] = time.strftime("%Y-%m-%d %H:%M")
        resumen["fuente"] = "MSWC (MLCommons) · español · WAV 16 kHz · CC-BY 4.0"
        with open(ruta_resumen, "w", encoding="utf-8") as f:
            json.dump(resumen, f, indent=2, ensure_ascii=False)

    with open(os.path.join(a.salida, "LEEME.txt"), "w", encoding="utf-8") as f:
        f.write("Clips de MSWC (Multilingual Spoken Words Corpus, MLCommons), español, licencia CC-BY 4.0.\n"
                "Mazumder et al., NeurIPS 2021 Datasets and Benchmarks. https://mlcommons.org/datasets/multilingual-spoken-words/\n"
                "Descargados y filtrados con 05_voz/descargar_mswc.py para el proyecto DESOFÍ (UNITEC).\n")

    try:
        for particion in a.particiones:
            n = n_partes(a.base, particion)
            resumen["partes_total"][particion] = n
            print(f"\nMSWC español · partición «{particion}»: {n} partes (≈ {MB_PARTES.get(particion, '?')} MB en total)")
            for k in range(n):
                clave = f"{particion}/{k}"
                if clave in resumen["partes_listas"]:
                    print(f"  {clave}: ya estaba, se salta")
                    continue
                for intento in range(3):
                    try:
                        local = None
                        if a.carpeta_local:
                            for nom in ([f"{k}.tar.gz", f"test_{k}.tar.gz"] if particion == "test" else [f"{particion}_{k}.tar.gz"]):
                                if os.path.isfile(os.path.join(a.carpeta_local, nom)):
                                    local = os.path.join(a.carpeta_local, nom)
                                    break
                        if local:
                            print(f"  {clave}: uso el archivo local {local}")
                            r = open(local, "rb")
                            total = os.path.getsize(local)
                        else:
                            r = abrir(f"{a.base}/{particion}/audio/{k}.tar.gz")
                            total = int(r.headers.get("Content-Length") or 0)
                        nuevos = 0
                        with tarfile.open(fileobj=Lector(r, total, clave), mode="r|gz") as tar:
                            for m in tar:
                                if not m.isfile() or not m.name.lower().endswith(".wav"):
                                    continue
                                w = palabra_de(m.name)
                                if w is None:
                                    if len(raros) < 5:
                                        raros.append(m.name)
                                    continue
                                if w in COMANDOS:
                                    clase = COMANDOS[w]
                                    if cuenta.get(clase, 0) >= a.comandos_max:
                                        continue
                                elif w not in PARECIDAS and cuenta.get("_otras", 0) < a.otras_max \
                                        and palabras_otras.get(w, 0) < a.otras_por_palabra and rnd.random() < prob_otras \
                                        and "_" not in w:
                                    clase = "_otras"
                                else:
                                    continue
                                datos = tar.extractfile(m).read()
                                if datos[:4] != b"RIFF":
                                    continue
                                ident = os.path.splitext(m.name.replace("\\", "/").rsplit("/", 1)[-1])[0].rsplit("_", 1)[-1]
                                seguro = re.sub(r"[^a-z0-9ñáéíóúü]", "", w)
                                dest = os.path.join(a.salida, clase, f"mswc_{seguro}_{ident}.wav")
                                if os.path.exists(dest):
                                    continue
                                os.makedirs(os.path.dirname(dest), exist_ok=True)
                                with open(dest, "wb") as f:
                                    f.write(datos)
                                cuenta[clase] = cuenta.get(clase, 0) + 1
                                nuevos += 1
                                if clase == "_otras":
                                    palabras_otras[w] = palabras_otras.get(w, 0) + 1
                                else:
                                    resumen["por_palabra_comando"][w] = resumen["por_palabra_comando"].get(w, 0) + 1
                        print(f"\n  {clave}: listo · {nuevos} clips nuevos")
                        resumen["partes_listas"].append(clave)
                        guardar()
                        break
                    except (OSError, EOFError, tarfile.TarError) as e:
                        print(f"\n  {clave}: se cortó la descarga ({e}). Reintento {intento + 1} de 3…")
                        time.sleep(5)
                else:
                    print(f"  {clave}: no se pudo descargar. Vuelve a correr el script más tarde (retoma donde se quedó).")
    except KeyboardInterrupt:
        print("\nInterrumpido. Lo descargado se queda; al volver a correr retoma donde se quedó.")
    guardar()
    if raros and not resumen.get("por_clase"):
        print("Aviso: no reconocí los nombres de los archivos. Ejemplos:", raros)
    print("\nClips guardados por clase:")
    for c, v in sorted(resumen["por_clase"].items()):
        print(f"  {c:10s} {v:5d}")
    pc = resumen.get("por_palabra_comando", {})
    if pc:
        print("Comandos encontrados en MSWC (esta y anteriores corridas): " + ", ".join(f"{w} {v}" for w, v in sorted(pc.items())))
    faltan = [c for c in sorted(set(COMANDOS.values())) if not resumen["por_clase"].get(c)]
    if faltan:
        print("Sin clips en MSWC (se quedan solo con sus grabaciones propias): " + ", ".join(faltan))
    completo = all(f"{p}/{k}" in resumen["partes_listas"]
                   for p in a.particiones for k in range(resumen["partes_total"].get(p, PARTES_CONOCIDAS.get(p, 3))))
    print("Descarga completa." if completo else "Descarga incompleta: vuelve a correr para terminar.")
    return 0 if completo else 2


if __name__ == "__main__":
    sys.exit(main())
