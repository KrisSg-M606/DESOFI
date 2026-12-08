"""DESOFÍ · Prepara el dataset de ojos (abierto / cerrado) para la CNN de ojos.

Junta tres fuentes en imágenes de 32 x 32 en grises y las separa POR PERSONA
(nadie aparece a la vez en entrenamiento y en prueba):

  MRL Eye   carpetas s0001 ... s0037; el 5.º campo del nombre es el estado (0 cerrado, 1 abierto)
  CEW       carpetas closedLeftEyes, closedRightEyes, openLeftEyes, openRightEyes (sin persona: va a entrenamiento)
  Propios   <carpeta>/<persona>/ojos/abiertos y ojos/cerrados (de captura_rostros.py)

Salida: un .npz con X_entrenamiento, y_entrenamiento, ... y un .json con el resumen.

Ejemplo (memoria en D:):
  python preparar_ojos.py ^
     --mrl D:/DESOFI_datos/datasets_publicos/MRL/mrlEyes_2018_01 ^
     --cew D:/DESOFI_datos/datasets_publicos/CEW ^
     --propios D:/DESOFI_datos/dataset_vision ^
     --salida D:/DESOFI_datos/ojos_32.npz
"""
import argparse
import json
import os
import random
import sys
import time

import cv2
import numpy as np

TAM = 32
EXT = (".png", ".jpg", ".jpeg", ".bmp")


def preprocesar(ruta, ecualizar=True):
    """Lee la imagen, la pasa a grises 32 x 32 y ecualiza el histograma. Igual que en la inferencia."""
    img = cv2.imdecode(np.fromfile(ruta, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None or img.size == 0:
        return None
    img = cv2.resize(img, (TAM, TAM), interpolation=cv2.INTER_AREA)
    if ecualizar:
        img = cv2.equalizeHist(img)
    return img


def listar_mrl(raiz):
    """Busca las carpetas s0001 ... s0037 aunque estén dentro de otra subcarpeta."""
    muestras = []
    for carpeta, _, archivos in os.walk(raiz):
        persona = os.path.basename(carpeta)
        if not (len(persona) == 5 and persona[0].lower() == "s" and persona[1:].isdigit()):
            continue
        for nombre in archivos:
            if not nombre.lower().endswith(EXT):
                continue
            campos = os.path.splitext(nombre)[0].split("_")
            if len(campos) < 5 or campos[4] not in ("0", "1"):
                continue
            muestras.append((os.path.join(carpeta, nombre), int(campos[4]), "mrl_" + persona, "mrl"))
    return muestras


def listar_cew(raiz):
    """Busca en subcarpetas (CEW a veces viene dentro de dataset_B_Eye_Images/)."""
    muestras = []
    for carpeta, _, archivos in os.walk(raiz):
        s = os.path.basename(carpeta).lower()
        etiqueta = 0 if s.startswith("closed") else 1 if s.startswith("open") else None
        if etiqueta is None:
            continue
        for nombre in archivos:
            if nombre.lower().endswith(EXT):
                muestras.append((os.path.join(carpeta, nombre), etiqueta, "cew", "cew"))
    return muestras


def listar_propios(raiz):
    muestras = []
    for persona in sorted(os.listdir(raiz)):
        base = os.path.join(raiz, persona, "ojos")
        if persona.startswith("_") or not os.path.isdir(base):
            continue
        for sub, etiqueta in (("cerrados", 0), ("abiertos", 1)):
            carpeta = os.path.join(base, sub)
            if not os.path.isdir(carpeta):
                continue
            for nombre in os.listdir(carpeta):
                if nombre.lower().endswith(EXT):
                    muestras.append((os.path.join(carpeta, nombre), etiqueta, "propio_" + persona, "propio"))
    return muestras


def repartir_grupos(muestras, a):
    """Decide a qué conjunto va cada persona (grupo)."""
    asignacion = {}
    mrl = sorted({g for _, _, g, f in muestras if f == "mrl"})
    rnd = random.Random(a.semilla)
    rnd.shuffle(mrl)
    n_prueba = max(1, round(len(mrl) * a.frac_prueba)) if mrl else 0
    n_val = max(1, round(len(mrl) * a.frac_val)) if len(mrl) > 2 else 0
    for i, g in enumerate(mrl):
        asignacion[g] = "prueba" if i < n_prueba else "validacion" if i < n_prueba + n_val else "entrenamiento"
    for g in {g for _, _, g, f in muestras if f == "cew"}:
        asignacion[g] = "entrenamiento"
    propios = sorted({g for _, _, g, f in muestras if f == "propio"})
    for g in propios:
        asignacion[g] = a.propios_en
    for p in a.persona_prueba or []:
        if "propio_" + p in asignacion:
            asignacion["propio_" + p] = "prueba"
    return asignacion


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mrl", help="carpeta mrlEyes_2018_01 (con s0001 ... s0037)")
    ap.add_argument("--cew", help="carpeta de CEW (con closedLeftEyes, openLeftEyes, ...)")
    ap.add_argument("--propios", help="carpeta dataset_vision (con una subcarpeta por persona)")
    ap.add_argument("--salida", default="ojos_32.npz")
    ap.add_argument("--max-por-persona", type=int, default=1500,
                    help="tope de imágenes por persona de MRL para equilibrar (0 = sin tope)")
    ap.add_argument("--frac-prueba", type=float, default=0.15, help="fracción de personas de MRL para prueba")
    ap.add_argument("--frac-val", type=float, default=0.15, help="fracción de personas de MRL para validación")
    ap.add_argument("--propios-en", choices=["entrenamiento", "validacion", "prueba"], default="entrenamiento",
                    help="a qué conjunto van las personas propias")
    ap.add_argument("--persona-prueba", nargs="*", help="personas propias que van a prueba (p. ej. diego)")
    ap.add_argument("--sin-ecualizar", action="store_true", help="no ecualizar el histograma")
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()

    if not (a.mrl or a.cew or a.propios):
        sys.exit("Indica al menos una fuente: --mrl, --cew o --propios")

    muestras = []
    for nombre, ruta, fn in (("MRL", a.mrl, listar_mrl), ("CEW", a.cew, listar_cew), ("Propios", a.propios, listar_propios)):
        if not ruta:
            continue
        if not os.path.isdir(ruta):
            sys.exit(f"No existe la carpeta de {nombre}: {ruta}")
        m = fn(ruta)
        print(f"{nombre:8s} {len(m):6d} imágenes encontradas")
        muestras += m
    if not muestras:
        sys.exit("No se encontró ninguna imagen. Revisa las rutas.")

    # Tope por persona en MRL (algunas personas tienen 10 000 imágenes y otras 1 000).
    if a.max_por_persona > 0:
        rnd = random.Random(a.semilla)
        por_grupo = {}
        for m in muestras:
            por_grupo.setdefault(m[2], []).append(m)
        muestras = []
        for g, lista in por_grupo.items():
            if g.startswith("mrl_") and len(lista) > a.max_por_persona:
                lista = rnd.sample(lista, a.max_por_persona)
            muestras += lista

    asignacion = repartir_grupos(muestras, a)
    conjuntos = {c: {"X": [], "y": [], "g": [], "f": []} for c in ("entrenamiento", "validacion", "prueba")}
    t0, fallidas = time.time(), 0
    for i, (ruta, etiqueta, grupo, fuente) in enumerate(muestras, 1):
        img = preprocesar(ruta, not a.sin_ecualizar)
        if img is None:
            fallidas += 1
            continue
        c = conjuntos[asignacion[grupo]]
        c["X"].append(img); c["y"].append(etiqueta); c["g"].append(grupo); c["f"].append(fuente)
        if i % 5000 == 0 or i == len(muestras):
            print(f"  {i:6d}/{len(muestras)} procesadas ({time.time() - t0:.0f} s)")

    datos, resumen = {}, {"tam": TAM, "ecualizar": not a.sin_ecualizar, "semilla": a.semilla,
                          "fallidas": fallidas, "conjuntos": {}, "asignacion": asignacion}
    for nombre, c in conjuntos.items():
        X = np.array(c["X"], dtype=np.uint8).reshape(-1, TAM, TAM)
        y = np.array(c["y"], dtype=np.uint8)
        datos[f"X_{nombre}"], datos[f"y_{nombre}"] = X, y
        datos[f"grupo_{nombre}"] = np.array(c["g"])
        datos[f"fuente_{nombre}"] = np.array(c["f"])
        resumen["conjuntos"][nombre] = {
            "total": int(len(y)), "cerrados": int((y == 0).sum()), "abiertos": int((y == 1).sum()),
            "personas": sorted(set(c["g"])),
        }

    carpeta = os.path.dirname(os.path.abspath(a.salida))
    os.makedirs(carpeta, exist_ok=True)
    np.savez_compressed(a.salida, **datos)
    with open(os.path.splitext(a.salida)[0] + "_resumen.json", "w", encoding="utf-8") as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)

    print("\nConjunto        total  cerrados  abiertos  personas")
    for nombre, r in resumen["conjuntos"].items():
        print(f"{nombre:14s} {r['total']:6d}  {r['cerrados']:8d}  {r['abiertos']:8d}  {len(r['personas']):8d}")
    if fallidas:
        print(f"Aviso: {fallidas} imágenes no se pudieron leer y se omitieron.")
    print(f"\nGuardado: {a.salida}")


if __name__ == "__main__":
    main()
