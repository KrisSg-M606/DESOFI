"""DESOFÍ · Evalúa la app de visión contra un video grabado con captura_rostros.py --grabar-video.

Cruza el registro de desofi_vision.py (--registro) con el <video>_segmentos.csv, que dice en qué
tramo estabas en cada modo (abiertos, cerrados, bostezo, hablando), y calcula qué tan seguido
acertaron la CNN de ojos, la CNN de bocas y el detector de rostros en una secuencia real.

Uso:
  python desofi_vision.py --video D:/.../videos/cristian_xxx.mp4 --registro reg_cristian.csv --sin-ventana ^
      --detector detector_rostro_v1.svm --cnn-ojos modelos/cnn_ojos_v1.keras --cnn-bocas modelos/cnn_bocas_v1.keras
  python evaluar_video.py --registro reg_cristian.csv --segmentos D:/.../videos/cristian_xxx_segmentos.csv
"""
import argparse
import csv
import json

ESPERADO_OJOS = {"abiertos": "abiertos", "cerrados": "cerrados", "hablando": "abiertos"}
ESPERADO_BOCA = {"abiertos": "cerrada", "cerrados": "cerrada", "bostezo": "bostezo", "hablando": "hablando"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registro", required=True)
    ap.add_argument("--segmentos", required=True)
    ap.add_argument("--umbral", type=float, default=0.5, help="p(abierto) por debajo = cerrado")
    ap.add_argument("--margen", type=float, default=0.5, help="segundos que se ignoran al inicio y fin de cada tramo")
    a = ap.parse_args()

    with open(a.segmentos, encoding="utf-8") as f:
        segs = [(r["modo"], float(r["seg_inicio"]) + a.margen, float(r["seg_fin"]) - a.margen) for r in csv.DictReader(f)]
    with open(a.registro, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    res = {}
    for fila in filas:
        t = float(fila["t"])
        modo = next((m for m, t0, t1 in segs if t0 <= t <= t1), None)
        if modo is None:
            continue
        r = res.setdefault(modo, {"muestras": 0, "con_rostro": 0, "ojos_ok": 0, "ojos_n": 0, "boca_ok": 0, "boca_n": 0})
        r["muestras"] += 1
        if fila["rostro"] != "1":
            continue
        r["con_rostro"] += 1
        if modo in ESPERADO_OJOS and fila["p_abierto"]:
            pred = "cerrados" if float(fila["p_abierto"]) < a.umbral else "abiertos"
            r["ojos_n"] += 1
            r["ojos_ok"] += pred == ESPERADO_OJOS[modo]
        if modo in ESPERADO_BOCA and fila["boca"]:
            r["boca_n"] += 1
            r["boca_ok"] += fila["boca"] == ESPERADO_BOCA[modo]

    if not res:
        raise SystemExit("Ninguna fila del registro cae dentro de un tramo. ¿Es el mismo video?")
    print(f"{'modo':10s} {'muestras':>8s} {'rostro %':>9s} {'ojos %':>7s} {'boca %':>7s}")
    tot = {"m": 0, "r": 0, "on": 0, "ok": 0, "bn": 0, "bk": 0}
    for modo, r in res.items():
        pct = lambda a_, b_: f"{100 * a_ / b_:6.1f}" if b_ else "     -"
        print(f"{modo:10s} {r['muestras']:8d} {pct(r['con_rostro'], r['muestras']):>9s} "
              f"{pct(r['ojos_ok'], r['ojos_n']):>7s} {pct(r['boca_ok'], r['boca_n']):>7s}")
        tot["m"] += r["muestras"]; tot["r"] += r["con_rostro"]; tot["on"] += r["ojos_n"]
        tot["ok"] += r["ojos_ok"]; tot["bn"] += r["boca_n"]; tot["bk"] += r["boca_ok"]
    resumen = {"por_modo": res,
               "rostro_detectado": round(tot["r"] / tot["m"], 4) if tot["m"] else None,
               "exactitud_ojos": round(tot["ok"] / tot["on"], 4) if tot["on"] else None,
               "exactitud_boca": round(tot["bk"] / tot["bn"], 4) if tot["bn"] else None}
    print(f"\nTOTAL: rostro {resumen['rostro_detectado']} · ojos {resumen['exactitud_ojos']} · boca {resumen['exactitud_boca']}")
    salida = a.registro.rsplit(".", 1)[0] + "_evaluacion.json"
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)
    print(f"Guardado: {salida}")


if __name__ == "__main__":
    main()
