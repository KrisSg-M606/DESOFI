"""DESOFÍ · Prepara el dataset de bocas (cerrada / bostezo / hablando) para la CNN de bostezos.

Lee una o varias carpetas con la estructura de captura_rostros.py y etiquetar_yawdd.py:
  <carpeta>/<persona>/boca/cerrada | bostezo | hablando/*.png
Pasa cada recorte a 48 x 48 en grises (ecualizado) y separa POR PERSONA.

Reparto:
  --persona-prueba  personas que van a prueba   (p. ej. diego yawdd_12_maleglasses)
  --persona-val     personas que van a validación
  Si no se indican, se reparte al azar ~15 % de las personas a prueba y ~15 % a validación.

Ejemplo:
  python preparar_bocas.py --carpetas D:/DESOFI_datos/dataset_vision D:/DESOFI_datos/dataset_yawdd ^
     --persona-prueba diego --salida D:/DESOFI_datos/bocas_48.npz
"""
import argparse
import json
import os
import random
import sys

import cv2
import numpy as np

TAM = 48
CLASES = ["cerrada", "bostezo", "hablando"]
EXT = (".png", ".jpg", ".jpeg", ".bmp")


def preprocesar(ruta, ecualizar=True):
    img = cv2.imdecode(np.fromfile(ruta, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None or img.size == 0:
        return None
    img = cv2.resize(img, (TAM, TAM), interpolation=cv2.INTER_AREA)
    return cv2.equalizeHist(img) if ecualizar else img


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--carpetas", nargs="+", required=True)
    ap.add_argument("--salida", default="bocas_48.npz")
    ap.add_argument("--persona-prueba", nargs="*", default=[])
    ap.add_argument("--persona-val", nargs="*", default=[])
    ap.add_argument("--max-por-clase-persona", type=int, default=400, help="tope por persona y clase (0 = sin tope)")
    ap.add_argument("--sin-ecualizar", action="store_true")
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()
    rnd = random.Random(a.semilla)

    muestras = {}  # persona -> lista de (ruta, clase)
    for raiz in a.carpetas:
        if not os.path.isdir(raiz):
            sys.exit(f"No existe la carpeta: {raiz}")
        for persona in sorted(os.listdir(raiz)):
            base = os.path.join(raiz, persona, "boca")
            if persona.startswith("_") or not os.path.isdir(base):
                continue
            for ic, clase in enumerate(CLASES):
                carpeta = os.path.join(base, clase)
                if not os.path.isdir(carpeta):
                    continue
                lista = [os.path.join(carpeta, f) for f in os.listdir(carpeta) if f.lower().endswith(EXT)]
                if a.max_por_clase_persona and len(lista) > a.max_por_clase_persona:
                    lista = rnd.sample(lista, a.max_por_clase_persona)
                muestras.setdefault(persona, []).extend((r, ic) for r in lista)
    if not muestras:
        sys.exit("No se encontró ningún recorte de boca.")

    personas = sorted(muestras)
    asignacion = {p: "entrenamiento" for p in personas}
    for p in a.persona_prueba:
        asignacion[p] = "prueba"
    for p in a.persona_val:
        asignacion[p] = "validacion"
    if not a.persona_prueba and not a.persona_val and len(personas) >= 3:
        libres = personas[:]
        rnd.shuffle(libres)
        n = max(1, round(len(libres) * 0.15))
        for p in libres[:n]:
            asignacion[p] = "prueba"
        for p in libres[n:2 * n]:
            asignacion[p] = "validacion"
    faltan = [p for p in a.persona_prueba + a.persona_val if p not in muestras]
    if faltan:
        print(f"Aviso: no hay recortes de {faltan}")

    conj = {c: {"X": [], "y": [], "g": []} for c in ("entrenamiento", "validacion", "prueba")}
    fallidas = 0
    for p in personas:
        for ruta, ic in muestras[p]:
            img = preprocesar(ruta, not a.sin_ecualizar)
            if img is None:
                fallidas += 1
                continue
            c = conj[asignacion[p]]
            c["X"].append(img); c["y"].append(ic); c["g"].append(p)

    datos, resumen = {}, {"tam": TAM, "clases": CLASES, "ecualizar": not a.sin_ecualizar,
                          "asignacion": asignacion, "fallidas": fallidas, "conjuntos": {}}
    print(f"\n{'Conjunto':14s} {'total':>6s} " + " ".join(f"{c:>9s}" for c in CLASES) + "  personas")
    for nombre, c in conj.items():
        X = np.array(c["X"], dtype=np.uint8).reshape(-1, TAM, TAM)
        y = np.array(c["y"], dtype=np.uint8)
        datos[f"X_{nombre}"], datos[f"y_{nombre}"], datos[f"grupo_{nombre}"] = X, y, np.array(c["g"])
        cuenta = [int((y == i).sum()) for i in range(len(CLASES))]
        resumen["conjuntos"][nombre] = {"total": int(len(y)), "por_clase": dict(zip(CLASES, cuenta)),
                                        "personas": sorted(set(c["g"]))}
        print(f"{nombre:14s} {len(y):6d} " + " ".join(f"{n:9d}" for n in cuenta) + f"  {len(set(c['g'])):8d}")

    os.makedirs(os.path.dirname(os.path.abspath(a.salida)), exist_ok=True)
    np.savez_compressed(a.salida, **datos)
    with open(os.path.splitext(a.salida)[0] + "_resumen.json", "w", encoding="utf-8") as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)
    print(f"\nGuardado: {a.salida}")


if __name__ == "__main__":
    main()
