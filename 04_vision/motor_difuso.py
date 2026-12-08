"""DESOFÍ · Motor difuso de fatiga (Mamdani, reglas R1–R9) y árbol de decisión de comparación.

Entradas (las calcula desofi_vision.py a partir de las CNN):
  perclos     % del tiempo con ojos cerrados en la última ventana (60 s)          0–100
  parpadeos   parpadeos por minuto                                               0–60
  bostezos    bostezos en los últimos 5 minutos                                  0–10
  cierre_max  cierre de ojos más largo en los últimos 30 s, en segundos          0–10

Salida: fatiga de 0 a 100 y un estado:
  0–34 monitoreo · 35–59 precaucion · 60–79 alerta · 80–100 critico  (los mismos del firmware)

Inferencia: AND = mínimo, OR / agregación = máximo, implicación = recorte (min),
desdifusión = centroide. Todo hecho a mano con NumPy (sin librerías de lógica difusa).

Uso rápido (pruebas de escenarios y gráficas de las funciones de pertenencia):
  python motor_difuso.py
  python motor_difuso.py --graficas    (guarda motor_difuso_funciones.png)
"""
import argparse

import numpy as np

# ---------------------------------------------------------------- funciones de pertenencia


def trap(x, a, b, c, d):
    """Trapecio a ≤ b ≤ c ≤ d. Con a == b o c == d queda un hombro (abierto a un lado)."""
    x = np.asarray(x, dtype=float)
    sube = np.ones_like(x) if b == a else np.clip((x - a) / (b - a), 0, 1)
    baja = np.ones_like(x) if d == c else np.clip((d - x) / (d - c), 0, 1)
    return np.minimum(sube, baja)


def tri(x, a, b, c):
    return trap(x, a, b, b, c)


ENTRADAS = {
    "perclos": {"rango": (0, 100), "conjuntos": {
        "bajo": (0, 0, 8, 15), "medio": (8, 20, 20, 35), "alto": (25, 40, 100, 100)}},
    "parpadeos": {"rango": (0, 60), "conjuntos": {
        "pocos": (0, 0, 5, 10), "normal": (6, 10, 20, 26), "muchos": (20, 28, 60, 60)}},
    "bostezos": {"rango": (0, 10), "conjuntos": {
        "ninguno": (0, 0, 0.2, 1), "algunos": (0.2, 1.5, 1.5, 3), "frecuentes": (2, 3.5, 10, 10)}},
    "cierre_max": {"rango": (0, 10), "conjuntos": {
        "corto": (0, 0, 0.4, 0.8), "largo": (0.5, 1.0, 1.0, 1.6), "microsueno": (1.2, 1.5, 10, 10)}},
}
SALIDA = {"rango": (0, 100), "conjuntos": {
    "baja": (0, 0, 20, 40), "media": (25, 50, 50, 75), "alta": (60, 75, 75, 90), "critica": (80, 92, 100, 100)}}

# Cada regla: (nombre, [(variable, conjunto), ...] unidas con AND, conjunto de salida, explicación).
# "no X" es el complemento (1 − μ). Las reglas de nivel bajo exigen que NO haya signos de nivel alto,
# así una señal fuerte no se "diluye" en el centroide y la fatiga nunca baja cuando un signo empeora.
REGLAS = [
    ("R1", [("perclos", "bajo"), ("bostezos", "ninguno"), ("cierre_max", "corto")], "baja",
     "ojos abiertos casi siempre, sin bostezos ni cierres largos"),
    ("R2", [("perclos", "medio"), ("cierre_max", "corto"), ("bostezos", "no frecuentes"), ("parpadeos", "no muchos")],
     "media", "ojos cerrados una parte notable del tiempo, sin otros signos fuertes"),
    ("R3", [("perclos", "alto"), ("bostezos", "no frecuentes"), ("cierre_max", "no microsueno")], "alta",
     "los ojos pasan cerrados mucho tiempo"),
    ("R4", [("bostezos", "algunos"), ("perclos", "bajo"), ("cierre_max", "corto")], "media",
     "bostezos aislados con los ojos bien"),
    ("R5", [("bostezos", "frecuentes"), ("perclos", "no alto"), ("cierre_max", "no microsueno")], "alta",
     "bostezos frecuentes"),
    ("R6", [("perclos", "medio"), ("parpadeos", "muchos"), ("cierre_max", "no microsueno")], "alta",
     "ojos pesados y parpadeo acelerado"),
    ("R7", [("cierre_max", "largo"), ("perclos", "no alto")], "alta", "cierres de ojos de alrededor de 1 s"),
    ("R8", [("cierre_max", "microsueno")], "critica", "cierre de más de 1.5 s: posible microsueño"),
    ("R9", [("perclos", "alto"), ("bostezos", "frecuentes")], "critica", "ojos cerrados y bostezos a la vez"),
]

UNIVERSO = np.linspace(0, 100, 401)
ESTADOS = [(80, "critico"), (60, "alerta"), (35, "precaucion"), (0, "monitoreo")]  # mismos umbrales que el firmware


def estado_de(fatiga):
    for umbral, nombre in ESTADOS:
        if fatiga >= umbral:
            return nombre
    return "monitoreo"


def difusificar(valores):
    grados = {}
    for var, info in ENTRADAS.items():
        lo, hi = info["rango"]
        x = float(np.clip(valores[var], lo, hi))
        grados[var] = {c: float(trap(x, *p)) for c, p in info["conjuntos"].items()}
    return grados


def grado(grados, var, conjunto):
    if conjunto.startswith("no "):
        return 1.0 - grados[var][conjunto[3:]]
    return grados[var][conjunto]


def evaluar(perclos, parpadeos, bostezos, cierre_max, detalle=False):
    """Devuelve la fatiga 0–100 (y, con detalle=True, el grado de activación de cada regla)."""
    grados = difusificar({"perclos": perclos, "parpadeos": parpadeos, "bostezos": bostezos, "cierre_max": cierre_max})
    agregada = np.zeros_like(UNIVERSO)
    activaciones = {}
    for nombre, antecedentes, consecuente, _ in REGLAS:
        fuerza = min(grado(grados, v, c) for v, c in antecedentes)
        activaciones[nombre] = round(fuerza, 3)
        if fuerza > 0:
            agregada = np.maximum(agregada, np.minimum(fuerza, trap(UNIVERSO, *SALIDA["conjuntos"][consecuente])))
    if agregada.sum() == 0:
        fatiga = 0.0  # ninguna regla activa: se asume sin fatiga
    else:
        fatiga = float((UNIVERSO * agregada).sum() / agregada.sum())
    fatiga = round(fatiga, 1)
    if detalle:
        return fatiga, {"reglas": activaciones, "grados": grados}
    return fatiga


# ---------------------------------------------------------------- árbol de decisión (línea base)


def arbol_decision(perclos, parpadeos, bostezos, cierre_max):
    """Árbol de umbrales fijos para comparar contra el motor difuso (mismas entradas, salida 0–100)."""
    if cierre_max >= 1.5:
        return 95.0
    if perclos >= 30:
        return 85.0 if bostezos >= 3 else 75.0
    if bostezos >= 3:
        return 70.0
    if perclos >= 15 or bostezos >= 1 or parpadeos >= 28 or cierre_max >= 0.8:
        return 50.0
    return 15.0


# ---------------------------------------------------------------- pruebas y gráficas

ESCENARIOS = [
    # nombre, perclos, parpadeos, bostezos, cierre_max, estado esperado
    ("Despierto, trabajando", 4, 15, 0, 0.3, "monitoreo"),
    ("Mirando fijo la pantalla", 2, 4, 0, 0.2, "monitoreo"),
    ("Un bostezo aislado", 6, 16, 1, 0.3, "precaucion"),
    ("Ojos pesados", 22, 22, 0, 0.6, "precaucion"),
    ("Ojos pesados + parpadeo rápido", 25, 32, 1, 0.7, "alerta"),
    ("Bostezos frecuentes", 10, 18, 4, 0.4, "alerta"),
    ("Cierres de 1 s", 15, 20, 1, 1.0, "alerta"),
    ("PERCLOS alto", 45, 12, 1, 0.9, "alerta"),
    ("Microsueño", 20, 10, 0, 2.0, "critico"),
    ("PERCLOS alto + bostezos", 50, 10, 5, 1.0, "critico"),
]


def probar():
    print(f"{'Escenario':32s} {'difuso':>7s} {'estado':>10s} {'árbol':>6s} {'estado':>10s} esperado")
    aciertos_d = aciertos_a = 0
    for nombre, p, b, y, c, esperado in ESCENARIOS:
        fd, fa = evaluar(p, b, y, c), arbol_decision(p, b, y, c)
        ed, ea = estado_de(fd), estado_de(fa)
        aciertos_d += ed == esperado
        aciertos_a += ea == esperado
        marca = "" if ed == esperado else "  <-- difuso distinto"
        print(f"{nombre:32s} {fd:7.1f} {ed:>10s} {fa:6.1f} {ea:>10s} {esperado}{marca}")
    n = len(ESCENARIOS)
    print(f"\nCoinciden con lo esperado: difuso {aciertos_d}/{n} · árbol {aciertos_a}/{n}")
    # Suavidad: el árbol salta en los umbrales; el difuso cambia de forma gradual.
    perclos = np.arange(0, 61, 1)
    d = np.array([evaluar(x, 15, 0, 0.3) for x in perclos])
    a = np.array([arbol_decision(x, 15, 0, 0.3) for x in perclos])
    print(f"Salto máximo al subir PERCLOS 1 %: difuso {np.abs(np.diff(d)).max():.1f} · árbol {np.abs(np.diff(a)).max():.1f}")
    return aciertos_d, n


def graficas(ruta="motor_difuso_funciones.png"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ejes = plt.subplots(2, 3, figsize=(13, 7))
    paneles = list(ENTRADAS.items()) + [("fatiga (salida)", SALIDA)]
    for eje, (var, info) in zip(ejes.flat, paneles):
        x = np.linspace(*info["rango"], 500)
        for c, p in info["conjuntos"].items():
            eje.plot(x, trap(x, *p), label=c)
        eje.set_title(var); eje.set_ylim(-0.05, 1.05); eje.grid(alpha=0.3); eje.legend(fontsize=8)
    # Superficie de control: PERCLOS vs bostezos (parpadeo normal, cierre corto).
    eje = ejes.flat[5]
    P, Y = np.meshgrid(np.linspace(0, 60, 41), np.linspace(0, 6, 31))
    Z = np.vectorize(lambda p, y: evaluar(p, 15, y, 0.3))(P, Y)
    im = eje.contourf(P, Y, Z, levels=20, cmap="RdYlGn_r")
    fig.colorbar(im, ax=eje, label="fatiga")
    eje.set_xlabel("PERCLOS %"); eje.set_ylabel("bostezos / 5 min"); eje.set_title("superficie de control")
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)
    print(f"Gráficas guardadas en {ruta}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--graficas", action="store_true")
    a = ap.parse_args()
    probar()
    if a.graficas:
        graficas()
