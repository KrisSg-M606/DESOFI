"""DESOFÍ · Modelo personal de fatiga (7 dic 2026).

Problema: con umbrales generales, DESOFÍ no distinguía bien cuándo TÚ estás realmente cansado o
realmente activo (cada persona parpadea, abre los ojos y mueve la cabeza distinto).

Solución (aprendizaje supervisado con tus propios datos):
  1. «Mi estado normal» (2 min): trabajas como siempre → muestras con etiqueta 0 (activo).
  2. «Actuar cansado» (2 min): ojos pesados, parpadeo lento, bostezos, cabeceos → etiqueta 1 (cansado).
  3. Cada 0.5 s se calcula un vector de 9 características de los últimos 10 s (VentanaCorta).
  4. Se entrena una REGRESIÓN LOGÍSTICA (hecha aquí con NumPy: estandarización + descenso de gradiente
     con regularización L2) y se valida con 5 bloques de tiempo (validación cruzada sin mezclar segundos
     vecinos). El resultado es p(cansado) entre 0 y 1.
  5. En vivo, p(cansado) entra al motor difuso como una señal más (reglas R19 y R20 de fatiga_v2.py),
     y sus pesos se muestran en la interfaz: se ve qué característica pesa más para TI.
"""
import collections
import json
import math
import os

import numpy as np

CARACTERISTICAS = [
    ("perclos10", "ojos cerrados (% de 10 s)"),
    ("ear_rel", "apertura de ojos vs tu normal"),
    ("p_abierto", "ojos abiertos según la CNN"),
    ("parpadeos10", "parpadeos en 10 s"),
    ("cierre_max10", "cierre más largo (s)"),
    ("mar_max10", "boca más abierta (bostezo)"),
    ("boca_abierta_s", "segundos con la boca muy abierta"),
    ("caida_cabeza", "cabeza abajo (grados)"),
    ("mov_cabeza", "movimiento de cabeza"),
]
RUTA = os.path.join("modelos", "fatiga_personal.json")


class VentanaCorta:
    """Características de los últimos 10 s, cuadro a cuadro."""

    def __init__(self, ventana=10.0):
        self.v = ventana
        self.q = collections.deque()  # (t, cerrado, p_abierto, ear, mar, pitch, yaw)
        self.t_cierre = None
        self.cierres = collections.deque()  # (t_fin, dur)

    def paso(self, t, cerrado, p_abierto, rp):
        ear = rp["ear"] if rp else None
        mar = rp["mar"] if rp else None
        pitch = rp["pitch"] if rp else None
        yaw = rp["yaw"] if rp else None
        self.q.append((t, cerrado, p_abierto, ear, mar, pitch, yaw))
        if cerrado and self.t_cierre is None:
            self.t_cierre = t
        elif cerrado is False and self.t_cierre is not None:
            self.cierres.append((t, t - self.t_cierre))
            self.t_cierre = None
        while self.q and t - self.q[0][0] > self.v:
            self.q.popleft()
        while self.cierres and t - self.cierres[0][0] > self.v:
            self.cierres.popleft()

    def caracteristicas(self, t, calib=None):
        if len(self.q) < 10:
            return None
        cer = [c for _, c, *_ in self.q if c is not None]
        pa = [p for _, _, p, *_ in self.q if p is not None]
        ears = [q[3] for q in self.q if q[3] is not None]
        mars = [q[4] for q in self.q if q[4] is not None]
        pitches = [q[5] for q in self.q if q[5] is not None]
        yaws = [q[6] for q in self.q if q[6] is not None]
        ear_ab = (calib.ear_abierto if calib and calib.ear_abierto else 0.28)
        mc = calib.mar_cerrada if calib and calib.mar_cerrada is not None else 0.05
        ub = calib.umbral_bostezo() if calib else 0.45
        base_p = calib.pitch_base if calib and calib.pitch_base is not None else (float(np.median(pitches)) if pitches else 0.0)
        dt = (self.q[-1][0] - self.q[0][0]) / max(1, len(self.q) - 1) if len(self.q) > 1 else 1 / 30
        continuo = t - self.t_cierre if self.t_cierre is not None else 0.0
        return {
            "perclos10": 100.0 * sum(cer) / len(cer) if cer else 0.0,
            "ear_rel": float(np.mean(ears)) / ear_ab if ears else 1.0,
            "p_abierto": float(np.mean(pa)) if pa else 1.0,
            "parpadeos10": float(sum(1 for _, d in self.cierres if d < 0.5)),
            "cierre_max10": float(max([d for _, d in self.cierres] + [continuo, 0.0])),
            "mar_max10": float((max(mars) - mc) / max(1e-3, ub - mc)) if mars else 0.0,
            "boca_abierta_s": float(sum(1 for m in mars if m >= ub) * dt),
            "caida_cabeza": float(max(0.0, base_p - min(pitches))) if pitches else 0.0,
            "mov_cabeza": float(np.std(yaws) + np.std(pitches)) if len(yaws) > 3 else 0.0,
        }


def _vector(f):
    return np.array([float(f.get(k, 0.0)) for k, _ in CARACTERISTICAS], dtype=np.float64)


def _entrenar(X, y, l2=0.05, iters=1500, lr=0.2):
    mu, sd = X.mean(0), X.std(0) + 1e-6
    Z = (X - mu) / sd
    w, b = np.zeros(Z.shape[1]), 0.0
    pesos = np.where(y == 1, 0.5 / max(1, y.mean()), 0.5 / max(1e-9, 1 - y.mean())) / len(y)  # clases balanceadas
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        g = p - y
        w -= lr * (Z.T @ (g * pesos) + l2 * w / len(y))
        b -= lr * float((g * pesos).sum())
    return mu, sd, w, b


def _predecir(m, X):
    Z = (X - m[0]) / m[1]
    return 1 / (1 + np.exp(-(Z @ m[2] + m[3])))


def entrenar(muestras, ruta=RUTA):
    """muestras: lista de (dict de características, etiqueta 0/1) en orden de tiempo."""
    X = np.stack([_vector(f) for f, _ in muestras])
    y = np.array([int(e) for _, e in muestras], dtype=np.float64)
    n0, n1 = int((y == 0).sum()), int((y == 1).sum())
    if n0 < 40 or n1 < 40:
        raise ValueError(f"faltan muestras: normal {n0}, cansado {n1} (mínimo 40 de cada una; haz las dos sesiones)")
    # validación cruzada por bloques de tiempo dentro de cada clase
    aciertos, total = 0, 0
    idx0, idx1 = np.where(y == 0)[0], np.where(y == 1)[0]
    for k in range(5):
        prueba = np.concatenate([np.array_split(idx0, 5)[k], np.array_split(idx1, 5)[k]])
        ent = np.setdiff1d(np.arange(len(y)), prueba)
        m = _entrenar(X[ent], y[ent])
        pred = _predecir(m, X[prueba]) >= 0.5
        aciertos += int((pred == (y[prueba] == 1)).sum())
        total += len(prueba)
    mu, sd, w, b = _entrenar(X, y)
    modelo = {"tipo": "regresion_logistica", "caracteristicas": [k for k, _ in CARACTERISTICAS],
              "mu": mu.tolist(), "sd": sd.tolist(), "w": w.tolist(), "b": b,
              "exactitud_cv": round(aciertos / total, 3), "n_normal": n0, "n_cansado": n1}
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(modelo, f, indent=1)
    return modelo


def explicar_pesos(modelo, maximo=4):
    nombres = dict(CARACTERISTICAS)
    orden = sorted(zip(modelo["caracteristicas"], modelo["w"]), key=lambda kv: -abs(kv[1]))[:maximo]
    return [{"nombre": nombres.get(k, k), "peso": round(float(w), 2)} for k, w in orden]


class ModeloPersonal:
    def __init__(self, ruta=RUTA):
        self.m = None
        self.p = 0.0
        if os.path.exists(ruta):
            try:
                with open(ruta, encoding="utf-8") as f:
                    d = json.load(f)
                self.m = (np.array(d["mu"]), np.array(d["sd"]), np.array(d["w"]), float(d["b"]))
                self.info = d
            except (OSError, ValueError, KeyError):
                self.m = None

    def __bool__(self):
        return self.m is not None

    def paso(self, f):
        """p(cansado) suavizada (EMA de ~3 s con evaluaciones cada 0.5 s)."""
        if self.m is None or f is None:
            return None
        crudo = float(_predecir(self.m, _vector(f)[None, :])[0])
        if math.isfinite(crudo):
            self.p = 0.85 * self.p + 0.15 * crudo
        return round(self.p, 3)


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    muestras = []
    for e in (0, 1):
        for _ in range(200):
            muestras.append(({"perclos10": rng.normal(5 + 30 * e, 5), "ear_rel": rng.normal(1 - 0.3 * e, 0.08),
                              "p_abierto": rng.normal(0.9 - 0.3 * e, 0.1), "parpadeos10": rng.normal(3 - e, 1),
                              "cierre_max10": rng.normal(0.2 + 1.2 * e, 0.3), "mar_max10": rng.normal(0.2 + 0.6 * e, 0.3),
                              "boca_abierta_s": max(0, rng.normal(1.5 * e, 0.7)), "caida_cabeza": max(0, rng.normal(4 + 10 * e, 4)),
                              "mov_cabeza": rng.normal(6 - 2 * e, 2)}, e))
    m = entrenar(muestras, ruta="/tmp/fatiga_personal_prueba.json")
    print("exactitud (validación cruzada):", m["exactitud_cv"], explicar_pesos(m))
