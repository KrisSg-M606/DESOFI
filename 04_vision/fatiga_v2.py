"""DESOFÍ · Fatiga v2 (7 dic 2026): más gradual y con más señales que solo «ojos cerrados».

Problema que resuelve: con el motor difuso original (motor_difuso.py, reglas R1–R9) un solo cierre de ojos
de 2 s activaba R8 «microsueño» y la fatiga saltaba a CRÍTICO al instante, aunque la persona solo hubiera
cerrado los ojos a propósito. Además la fatiga solo se veía con ojos cerrados, no con ojos «pesados».

Qué cambia (el motor original NO se toca; este módulo lo usa y le agrega capas):
  1. Microsueños por evidencia: un cierre aislado de 1.5–4 s llega a ALERTA, no a crítico. Crítico solo con
     2 o más microsueños en 60 s, un microsueño junto con otros signos (PERCLOS alto, ojos cansados,
     bostezos frecuentes) o un cierre continuo de más de 4 s (ya es quedarse dormido).
  2. Ojos cansados: la apertura media de los ojos (probabilidad de «abierto» de la CNN) comparada con tu
     propia línea base de los primeros minutos. Párpados caídos bajan la apertura sin llegar a «cerrado».
  3. Parpadeo lento: la duración media de los parpadeos (un parpadeo de fatiga dura más de 0.3–0.4 s).
  4. Voz arrastrada: cuántas palabras por segundo dices en los comandos, comparado con tu ritmo normal.
  5. Suavizado: la fatiga sube a lo más ~15 puntos por segundo y baja despacio; para entrar a CRÍTICO el
     valor crudo debe sostenerse ≥ 80 al menos 1.5 s.

Las reglas nuevas son Mamdani con las mismas funciones (trap, centroide) del motor original.
Uso:  python fatiga_v2.py     (escenarios de prueba: compara el motor original contra el v2)
"""
import collections
import math

import numpy as np

from motor_difuso import SALIDA, UNIVERSO, evaluar as evaluar_v1, trap

PARPADEO_MAX_S = 0.5


class IndicadoresV2:
    """Igual que Indicadores de desofi_vision.py, más apertura, duración de parpadeo y microsueños."""

    def __init__(self):
        self.ojos = collections.deque()       # (t, cerrado)
        self.apertura = collections.deque()   # (t, p_abierto)
        self.cierres = collections.deque()    # (t_fin, duración)
        self.bostezos = collections.deque()
        self.inicio_cierre = None
        self.inicio_bostezo = None
        self.bostezo_contado = False
        self.t0 = None
        self.base = []                        # aperturas de los primeros minutos (línea base personal)
        self.base_ap = None
        self.voz = collections.deque()        # (t, palabras_por_segundo)
        self.cabeceos, self.cabeza_baja = 0, 0.0  # los pone el motor con rostro_puntos.Cabeceo (68 puntos)
        self.voz_base = []

    # ---------- cámara
    def actualizar(self, t, cerrado, bostezo, p_abierto=None, bostezo_min_s=1.0):
        if self.t0 is None:
            self.t0 = t
        if cerrado is None:
            self.inicio_cierre = None
        else:
            self.ojos.append((t, cerrado))
            if cerrado and self.inicio_cierre is None:
                self.inicio_cierre = t
            elif not cerrado and self.inicio_cierre is not None:
                self.cierres.append((t, t - self.inicio_cierre))
                self.inicio_cierre = None
        if p_abierto is not None and cerrado is False:
            self.apertura.append((t, float(p_abierto)))
            if t - self.t0 < 180:            # 3 primeros minutos: línea base
                self.base.append(float(p_abierto))
                if len(self.base) >= 60:
                    self.base_ap = float(np.percentile(self.base, 60))
            elif self.base_ap is not None:   # después se adapta muy despacio (días distintos, otra luz)
                self.base_ap = 0.999 * self.base_ap + 0.001 * float(p_abierto)
        if bostezo:
            if self.inicio_bostezo is None:
                self.inicio_bostezo, self.bostezo_contado = t, False
            elif not self.bostezo_contado and t - self.inicio_bostezo >= bostezo_min_s:
                self.bostezos.append(t)
                self.bostezo_contado = True
        else:
            self.inicio_bostezo = None
        for cola, ventana in ((self.ojos, 60), (self.apertura, 60), (self.cierres, 60)):
            while cola and t - cola[0][0] > ventana:
                cola.popleft()
        while self.bostezos and t - self.bostezos[0] > 300:
            self.bostezos.popleft()
        while self.voz and t - self.voz[0][0] > 600:
            self.voz.popleft()

    # ---------- voz
    def voz_comando(self, t, texto, segundos):
        """Ritmo de habla de un comando: palabras por segundo (sin los 0.5 s de silencio de los bordes)."""
        palabras = len([p for p in (texto or "").split() if p.strip()])
        dur = max(0.3, float(segundos or 0) - 0.5)
        if palabras < 1 or dur > 6:
            return None
        pps = palabras / dur
        self.voz.append((t, pps))
        if len(self.voz_base) < 8:
            self.voz_base.append(pps)
        return pps

    # ---------- salida
    def valores(self, t):
        perclos = 100.0 * sum(c for _, c in self.ojos) / len(self.ojos) if self.ojos else 0.0
        ventana = min(60.0, max(10.0, t - (self.t0 or t)))
        parpadeos_d = [d for _, d in self.cierres if 0.05 <= d < PARPADEO_MAX_S]
        parpadeos = len(parpadeos_d) * 60.0 / ventana
        recientes = [d for tf, d in self.cierres if t - tf <= 30]
        continuo = t - self.inicio_cierre if self.inicio_cierre is not None else 0.0
        if continuo:
            recientes.append(continuo)
        micro = sum(1 for _, d in self.cierres if d >= 1.5) + (1 if continuo >= 1.5 else 0)
        dur_parp = float(np.mean(parpadeos_d[-8:])) if len(parpadeos_d) >= 3 else 0.15
        ojos_cansados = 0.0
        if self.base_ap and len(self.apertura) >= 20:
            media = float(np.mean([p for _, p in self.apertura]))
            ojos_cansados = max(0.0, min(100.0, (self.base_ap - media) / max(self.base_ap, 1e-3) * 250.0))
        voz_lenta = 0.0
        if len(self.voz_base) >= 3 and self.voz:
            base = float(np.median(self.voz_base))
            ult = [p for tt, p in self.voz if t - tt <= 600][-3:]
            if ult and base > 0:
                voz_lenta = max(0.0, min(100.0, (base - float(np.mean(ult))) / base * 200.0))
        return {"perclos": round(perclos, 1), "parpadeos": round(parpadeos, 1), "bostezos": len(self.bostezos),
                "cierre_max": round(max(recientes, default=0.0), 2), "cierre_continuo": round(continuo, 2),
                "microsuenos": micro, "dur_parpadeo": round(dur_parp, 2), "ojos_cansados": round(ojos_cansados, 1),
                "voz_lenta": round(voz_lenta, 1), "linea_base": round(self.base_ap, 2) if self.base_ap else None,
                "cabeceos": int(self.cabeceos), "cabeza_baja": round(float(self.cabeza_baja), 1)}


# ------------------------------------------------------------------ reglas v2
def _g(x, a, b, c, d):
    return float(trap(float(x), a, b, c, d))


def evaluar_v2(perclos, parpadeos, bostezos, cierre_max, cierre_continuo=0.0, microsuenos=0, dur_parpadeo=0.15,
               ojos_cansados=0.0, voz_lenta=0.0, cabeceos=0, cabeza_baja=0.0, personal=None, detalle=False, **_):
    """Fatiga cruda 0–100 (sin suavizar)."""
    P = {"bajo": _g(perclos, 0, 0, 8, 15), "medio": _g(perclos, 8, 20, 20, 35), "alto": _g(perclos, 25, 40, 100, 100)}
    B = {"ninguno": _g(bostezos, 0, 0, 0.2, 1), "algunos": _g(bostezos, 0.2, 1.5, 1.5, 3), "frecuentes": _g(bostezos, 2, 3.5, 10, 10)}
    PA = {"muchos": _g(parpadeos, 20, 28, 60, 60)}
    C = {"corto": _g(cierre_max, 0, 0, 0.4, 0.8), "largo": _g(cierre_max, 0.5, 1.0, 1.0, 1.6), "micro": _g(cierre_max, 1.2, 1.5, 10, 10)}
    M = {"uno": _g(microsuenos, 0.5, 1, 1, 1.5), "varios": _g(microsuenos, 1, 2, 10, 10)}
    DORMIDO = _g(cierre_continuo, 3.0, 4.5, 60, 60)
    OC = {"medio": _g(ojos_cansados, 10, 30, 30, 55), "alto": _g(ojos_cansados, 35, 60, 100, 100)}
    LENTO = _g(dur_parpadeo, 0.25, 0.4, 5, 5)
    VOZ = _g(voz_lenta, 15, 40, 100, 100)
    CAB = {"uno": _g(cabeceos, 0.5, 1, 1, 1.5), "varios": _g(cabeceos, 1, 2, 10, 10)}
    CAIDA = _g(cabeza_baja, 2.0, 4.0, 60, 60)  # cabeza abajo más de 4 s seguidos
    # modelo personal (fatiga_personal.py): p(cansado) aprendida con TUS sesiones normal / cansado
    PERS = {"medio": _g(personal or 0, 0.45, 0.65, 0.65, 0.85), "alto": _g(personal or 0, 0.7, 0.9, 1.0, 1.0)}
    PERS_BAJO = _g(personal if personal is not None else 0.5, 0, 0, 0.15, 0.3)
    no = lambda x: 1.0 - x  # noqa: E731
    reglas = [
        ("R1", min(P["bajo"], B["ninguno"], C["corto"], no(OC["medio"]), no(OC["alto"]), no(LENTO), no(VOZ), no(CAB["uno"]), no(CAB["varios"]), no(CAIDA), no(PERS["medio"]), no(PERS["alto"])), "baja"),
        ("R2", min(P["medio"], no(C["micro"])), "media"),
        ("R3", P["alto"], "alta"),
        ("R4", min(B["algunos"], P["bajo"]), "media"),
        ("R5", B["frecuentes"], "alta"),
        ("R6", min(P["medio"], PA["muchos"]), "alta"),
        ("R7", C["largo"], "alta"),
        ("R8a", min(M["uno"], no(P["alto"]), no(OC["alto"]), no(B["frecuentes"]), no(DORMIDO)), "alta"),  # aislado → alerta
        ("R8b", M["varios"], "critica"),
        ("R8c", min(M["uno"], max(P["alto"], OC["alto"], B["frecuentes"])), "critica"),
        ("R8d", DORMIDO, "critica"),
        ("R9", min(P["alto"], B["frecuentes"]), "critica"),
        ("R10", min(OC["medio"], C["corto"], no(VOZ)), "media"),
        ("R11", min(OC["alto"], max(LENTO, B["algunos"], P["medio"])), "alta"),
        ("R12", min(LENTO, no(OC["alto"])), "media"),
        ("R13", min(VOZ, no(OC["medio"]), no(OC["alto"])), "media"),
        ("R14", min(VOZ, max(OC["medio"], OC["alto"], P["medio"], LENTO)), "alta"),
        ("R15", min(CAB["uno"], no(M["uno"]), no(OC["alto"])), "alta"),            # un cabeceo aislado → alerta
        ("R16", CAB["varios"], "critica"),                                       # 2+ cabeceos en 5 min
        ("R17", min(CAB["uno"], max(M["uno"], OC["alto"], B["frecuentes"], P["alto"])), "critica"),
        ("R18", CAIDA, "critica"),                                               # se quedó con la cabeza abajo
        ("R19", min(PERS["medio"], no(PERS["alto"])), "media"),                 # tu modelo personal ve algo de cansancio
        ("R20", min(PERS["alto"], max(P["medio"], P["alto"], OC["medio"], OC["alto"], LENTO, B["algunos"], B["frecuentes"])), "alta"),
        ("R21", min(PERS["alto"], no(P["medio"]), no(P["alto"]), no(OC["medio"]), no(OC["alto"])), "media"),
        ("R22", min(PERS_BAJO, P["bajo"], C["corto"], B["ninguno"]), "baja"),   # tu modelo personal te ve activo
        ("R14b", min(VOZ, max(OC["medio"], OC["alto"]), no(C["micro"])), "alta"),
    ]
    agregada = np.zeros_like(UNIVERSO)
    for _, fuerza, cons in reglas:
        if fuerza > 0:
            agregada = np.maximum(agregada, np.minimum(fuerza, trap(UNIVERSO, *SALIDA["conjuntos"][cons])))
    f = 0.0 if agregada.sum() == 0 else float((UNIVERSO * agregada).sum() / agregada.sum())
    if detalle:
        return round(f, 1), {n: round(x, 2) for n, x, _ in reglas}
    return round(f, 1)


# Para el panel «¿Por qué decidió esto?»: qué significa cada regla, en palabras
REGLAS_TEXTO = {
    "R1": "ojos abiertos, sin bostezos ni otras señales → fatiga baja",
    "R2": "PERCLOS medio (ojos cerrados una parte del tiempo) → fatiga media",
    "R3": "PERCLOS alto: los ojos pasan mucho tiempo cerrados → fatiga alta",
    "R4": "algunos bostezos con los ojos bien → fatiga media",
    "R5": "bostezos frecuentes → fatiga alta",
    "R6": "PERCLOS medio y muchos parpadeos → fatiga alta",
    "R7": "cierres de ojos largos (≈1 s) → fatiga alta",
    "R8a": "un microsueño aislado (cierre de 1.5–4 s) → alerta, no crítico",
    "R8b": "dos o más microsueños en un minuto → crítico",
    "R8c": "microsueño junto con otra señal (PERCLOS, ojos cansados o bostezos) → crítico",
    "R8d": "ojos cerrados más de 4 s seguidos → crítico",
    "R9": "PERCLOS alto y bostezos frecuentes → crítico",
    "R10": "párpados algo caídos respecto a tu normal → fatiga media",
    "R11": "párpados muy caídos y parpadeo lento o bostezos → fatiga alta",
    "R12": "parpadeo lento (más de 0.35 s) → fatiga media",
    "R13": "voz más lenta que tu ritmo normal → fatiga media",
    "R14": "voz lenta junto con ojos cansados o parpadeo lento → fatiga alta",
    "R14b": "voz lenta y párpados caídos → fatiga alta",
    "R15": "un cabeceo (la cabeza cae con los ojos cerrados) → alerta",
    "R16": "dos o más cabeceos en cinco minutos → crítico",
    "R17": "cabeceo junto con otra señal → crítico",
    "R18": "cabeza caída con los ojos cerrados varios segundos → crítico",
    "R19": "tu modelo personal ve algo de cansancio → fatiga media",
    "R20": "tu modelo personal te ve cansado y hay otra señal → fatiga alta",
    "R21": "tu modelo personal te ve cansado (sin otras señales) → fatiga media",
    "R22": "tu modelo personal te ve activo y los ojos están bien → fatiga baja",
}
CONSECUENTE = {"R1": "baja", "R2": "media", "R3": "alta", "R4": "media", "R5": "alta", "R6": "alta", "R7": "alta", "R8a": "alta",
               "R8b": "critica", "R8c": "critica", "R8d": "critica", "R9": "critica", "R10": "media", "R11": "alta", "R12": "media",
               "R13": "media", "R14": "alta", "R14b": "alta", "R15": "alta", "R16": "critica", "R17": "critica", "R18": "critica",
               "R19": "media", "R20": "alta", "R21": "media", "R22": "baja"}


def explicar(fuerzas, maximo=4):
    """Reglas activas ordenadas por fuerza, para mostrarlas en la interfaz."""
    activas = sorted(((n, f) for n, f in fuerzas.items() if f >= 0.05), key=lambda x: -x[1])[:maximo]
    return [{"regla": n, "fuerza": round(float(f), 2), "salida": CONSECUENTE.get(n, ""), "texto": REGLAS_TEXTO.get(n, n)}
            for n, f in activas]


class Suavizador:
    """Sube como máximo `sube` puntos por segundo, baja con constante de tiempo `baja_tau`; crítico sostenido."""

    def __init__(self, sube=15.0, baja_tau=20.0, critico_s=1.5):
        self.f, self.t, self.sube, self.baja_tau, self.critico_s = 0.0, None, sube, baja_tau, critico_s
        self.t_alto = None

    def paso(self, t, crudo):
        if self.t is None:
            self.f, self.t = crudo, t
            return self.f
        dt = max(0.0, t - self.t)
        self.t = t
        if crudo >= 80:
            self.t_alto = self.t_alto or t
        else:
            self.t_alto = None
        objetivo = crudo
        if crudo >= 80 and (t - self.t_alto) < self.critico_s:
            objetivo = min(crudo, 79.0)  # todavía no es crítico sostenido
        if objetivo > self.f:
            self.f = min(objetivo, self.f + self.sube * dt)
        else:
            self.f = objetivo + (self.f - objetivo) * math.exp(-dt / self.baja_tau)
        return round(self.f, 1)


# ------------------------------------------------------------------ pruebas
ESCENARIOS = [
    # nombre, perclos, parpadeos, bostezos, cierre_max, continuo, micro, dur_parp, ojos_cansados, voz_lenta, esperado
    ("Despierto, trabajando", 4, 15, 0, 0.3, 0, 0, 0.15, 0, 0, "monitoreo"),
    ("Cierra los ojos 2 s a propósito", 8, 15, 0, 2.0, 0, 1, 0.15, 0, 0, "alerta"),
    ("Dos microsueños en un minuto", 15, 12, 0, 1.9, 0, 2, 0.2, 10, 0, "critico"),
    ("Se queda dormido (5 s cerrados)", 20, 10, 0, 5.0, 5.0, 1, 0.2, 0, 0, "critico"),
    ("Ojos pesados (párpados caídos)", 10, 16, 0, 0.4, 0, 0, 0.2, 45, 0, "precaucion"),
    ("Ojos pesados + parpadeo lento", 12, 14, 1, 0.5, 0, 0, 0.45, 65, 0, "alerta"),
    ("Voz arrastrada sola", 4, 15, 0, 0.3, 0, 0, 0.15, 0, 60, "precaucion"),
    ("Voz arrastrada + ojos pesados", 10, 15, 0, 0.4, 0, 0, 0.3, 40, 60, "alerta"),
    ("Microsueño + ojos muy cansados", 18, 12, 1, 1.8, 0, 1, 0.4, 70, 0, "critico"),
    ("Bostezos frecuentes", 10, 18, 4, 0.4, 0, 0, 0.2, 0, 0, "alerta"),
    ("Dos bostezos en 5 min", 6, 16, 2, 0.3, 0, 0, 0.18, 0, 0, "precaucion"),
]
ESCENARIOS_CABEZA = [  # nombre, cabeceos, cabeza_baja, microsueños, ojos_cansados, esperado
    ("Un cabeceo (la cabeza cae y regresa)", 1, 0, 0, 0, "alerta"),
    ("Dos cabeceos en 5 min", 2, 0, 0, 0, "critico"),
    ("Cabeceo + microsueño", 1, 0, 1, 0, "critico"),
    ("Cabeza abajo 5 s", 0, 5.0, 0, 0, "critico"),
]


def estado(f):
    return "critico" if f >= 80 else "alerta" if f >= 60 else "precaucion" if f >= 35 else "monitoreo"


if __name__ == "__main__":
    print(f"{'Escenario':36s} {'v1':>6s} {'estado v1':>11s} {'v2':>6s} {'estado v2':>11s} esperado")
    ok1 = ok2 = 0
    for n, p, b, y, c, co, mi, dp, oc, vl, esp in ESCENARIOS:
        f1 = evaluar_v1(p, b, y, c)
        f2 = evaluar_v2(p, b, y, c, co, mi, dp, oc, vl)
        ok1 += estado(f1) == esp
        ok2 += estado(f2) == esp
        print(f"{n:36s} {f1:6.1f} {estado(f1):>11s} {f2:6.1f} {estado(f2):>11s} {esp}{'' if estado(f2) == esp else '  <--'}")
    for n, cab, baja, mi, oc, esp in ESCENARIOS_CABEZA:
        f2 = evaluar_v2(6, 15, 0, 1.6 if mi else 0.3, 0, mi, 0.18, oc, 0, cabeceos=cab, cabeza_baja=baja)
        ok2 += estado(f2) == esp
        print(f"{n:36s} {'—':>6s} {'(sin dato)':>11s} {f2:6.1f} {estado(f2):>11s} {esp}{'' if estado(f2) == esp else '  <--'}")
    total = len(ESCENARIOS) + len(ESCENARIOS_CABEZA)
    print(f"\nCoinciden: motor original {ok1}/{len(ESCENARIOS)} · v2 {ok2}/{total}")
    s = Suavizador()
    serie = [s.paso(i * 0.5, 95 if 4 <= i < 6 else 10) for i in range(20)]
    print("Suavizado de un pico de 1 s a 95:", serie[:12])
