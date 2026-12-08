"""DESOFÍ · Carcasas para embeber el circuito (v2, 3 dic 2026)

Genera dos variantes de la carcasa redonda («luna») con las medidas de las fichas técnicas:
  A  Cableado directo: cada módulo soldado con cables, sin placa. La ESP32 y la bocina van lado a lado.
  B  Placa perforada: la ESP32 sobre zócalos hembra en una placa perforada de 70 x 70 mm,
     encima de la bocina; los módulos llegan con conectores (se pueden cambiar sin soldar).

Salidas: STL por pieza, renders PNG y un informe de choques y holguras.
Unidades: mm. Origen: centro de la base, z hacia arriba.
Requiere: pip install manifold3d trimesh matplotlib numpy
"""
import json
import math
import os
import sys

import numpy as np
from manifold3d import Manifold

SEG = 96
OUT = sys.argv[1] if len(sys.argv) > 1 and __name__ == "__main__" else "salida"

# ----------------------------------------------------------------------- medidas (fichas técnicas)
MED = {
    "esp32": dict(L=70.0, W=28.0, pcb=1.6, arriba=3.5, pines=8.5),     # clon DevKitC-1 (oficial 62.74 x 25.4)
    "bocina": dict(L=70.0, W=31.0, H=17.0, tor_x=63.0, tor_y=24.0, d_tor=3.4),  # CQRobot / Adafruit 3351
    "pantalla": dict(D=38.0, L=45.5, H=4.5, D_act=32.4, tab_w=20.0),   # módulo redondo GC9A01 de 7 pines
    "anillo": dict(De=68.0, Di=54.0, H=3.3),                           # WS2812B x16
    "amp": dict(L=19.4, W=17.8, H=3.0, bornera=8.0),                   # MAX98357A
    "mic": dict(L=14.0, W=14.0, H=3.0),                                # módulo INMP441
    "boton": dict(lado=6.0, H=5.0),                                    # pulsador 6 x 6 (12 x 12 no cabe: ver informe)
    "capacitor": dict(D=10.0, H=13.0),                                 # 1000 µF 25 V
    "perfboard": dict(L=70.0, W=70.0, H=1.6),                          # placa perforada recortada a 7 x 7 cm
    "zocalo": dict(H=8.5),                                             # tira hembra 2.54 mm
}

# ----------------------------------------------------------------------- carcasa
R = 52.0          # radio exterior (Ø104)
WALL = 2.4
RIN = R - WALL
TOL = 0.3
T_BASE = 3.0
T_LID = 3.0
PIEL = 0.8        # espesor de la tapa sobre el anillo (deja pasar la luz si se imprime en PLA blanco)
PIEL_PANT = 1.2   # (no se usa en v2)
HUNDIDO = 1.4     # la cara de la pantalla queda 1.4 mm bajo la tapa (debajo del anillo)
PATAS = 4.0       # altura de las patas (salida del sonido por abajo)

VARIANTES = {
    "A_cableado_directo": dict(z_tapa=42.0),   # z de la cara inferior de la tapa
    "B_placa_perforada": dict(z_tapa=58.0),
}


def cil(r, h, z=0.0, x=0.0, y=0.0, r2=None, seg=SEG):
    return Manifold.cylinder(h, r, r if r2 is None else r2, seg).translate((x, y, z))


def caja(sx, sy, sz, x=0.0, y=0.0, z=0.0):
    """Caja centrada en x, y; base en z."""
    return Manifold.cube((sx, sy, sz)).translate((x - sx / 2, y - sy / 2, z))


def polar(r, ang_deg):
    a = math.radians(ang_deg)
    return r * math.cos(a), r * math.sin(a)


def tubo(ro, ri, h, z=0.0):
    return cil(ro, h, z) - cil(ri, h + 0.02, z - 0.01)


# ------------------------------------------------- posiciones de los componentes (comunes)
B = MED["bocina"]
E = MED["esp32"]
BOC_Y = -(B["W"] / 2 + 0.5)              # la bocina ocupa y ∈ [-31.5, -0.5]
ESP_Y = 1.5 + E["W"] / 2                 # la ESP32 ocupa y ∈ [1.5, 29.5] en la variante A
ESP_X = 4.0                              # corrida hacia el lado del USB (x+)
ANG_BOTONES = [90, 126, 162, 54, 18]     # HABLAR al frente (y+), luego SILENCIAR, VOL-, VOL+, TOQUE
NOMBRE_BOTONES = ["HABLAR", "SILENCIAR", "VOL-", "VOL+", "TOQUE"]
R_BOTON = 42.0
ANG_MIC = 90.0                           # micrófono al frente, lejos de la bocina
ANG_AMP = 180.0                          # amplificador en la pared izquierda, a 90° del micrófono
ESP_Y_B = 18.0                           # centro de la ESP32 en la variante B (sobre la placa)
def ang_usb(variante):
    """Ángulo de la pared frente al USB-C, que está en el extremo x+ de la ESP32, centrado en su ancho."""
    y = ESP_Y if variante.startswith("A") else ESP_Y_B
    return math.degrees(math.asin(y / R))


def base():
    p = cil(R, T_BASE)
    # anillo que entra en el cuerpo
    p += tubo(RIN - TOL, RIN - TOL - 1.6, 3.0, T_BASE)
    # patas
    for a in (45, 135, 225, 315):
        x, y = polar(40, a)
        p += cil(5, PATAS, -PATAS, x, y)
    # rejilla bajo la bocina (la bocina va boca abajo)
    hoyos = None
    for i in range(-11, 12):
        for j in range(-4, 5):
            x, y = i * 2.6 * 2, BOC_Y + j * 2.6
            if abs(x) <= 29 and abs(j * 2.6) <= 10.5:
                h = cil(1.15, T_BASE + 0.2, -0.1, x, y, seg=16)
                hoyos = h if hoyos is None else hoyos + h
    p -= hoyos
    # pernos que entran en los orificios de la bocina (Ø3.4)
    for sx in (-1, 1):
        for sy in (-1, 1):
            p += cil(1.5, 5.0, T_BASE, sx * B["tor_x"] / 2, BOC_Y + sy * B["tor_y"] / 2, seg=24)
    return p


def cuna_esp32():
    """Dos topes en los extremos cortos de la ESP32: la placa descansa a 9 mm (los pines cuelgan libres)."""
    z0 = T_BASE
    alto = E["pines"] + 0.5
    p = None
    for sx in (-1, 1):
        x = ESP_X + sx * (E["L"] / 2 + 1.5)
        b = caja(5.0, E["W"] + 4, alto + 3.0, x, ESP_Y, z0)
        b -= caja(5.2, E["W"] + 0.6, 3.1, x - sx * 1.5, ESP_Y, z0 + alto)  # escalón donde apoya la placa
        p = b if p is None else p + b
    return p


def cuerpo(z_tapa, variante):
    h = z_tapa - T_BASE
    p = tubo(R, RIN, h, T_BASE)
    # anillo de 48 orificios alrededor de la parte baja (salida de sonido 360°)
    for k in range(48):
        x, y = polar(R - WALL / 2, k * 7.5)
        rot = Manifold.cylinder(WALL + 2, 1.4, 1.4, 16).rotate((0, 90, 0)).rotate((0, 0, k * 7.5))
        p -= rot.translate((x - (WALL + 2) / 2 * math.cos(math.radians(k * 7.5)),
                            y - (WALL + 2) / 2 * math.sin(math.radians(k * 7.5)), T_BASE + 6))
    # slot del USB-C (13 x 7) frente al conector nativo de la ESP32
    if variante.startswith("A"):
        z_usb = T_BASE + E["pines"] + 0.5 + E["pcb"] + 1.6
    else:
        z_usb = z_placa_B() + MED["perfboard"]["H"] + MED["zocalo"]["H"] + E["pcb"] + 1.6
    ux, uy = polar(R, ang_usb(variante))
    slot = caja(10, 13, 7, 0, 0, -3.5).rotate((0, 0, ang_usb(variante))).translate((ux, uy, z_usb))
    p -= slot
    # puerto acústico del micrófono (Ø2) y soporte de dos rieles en la pared
    z_mic = T_BASE + 18
    mx, my = polar(R - WALL / 2, ANG_MIC)
    p -= Manifold.cylinder(WALL + 2, 1.0, 1.0, 16).rotate((90, 0, 0)).rotate((0, 0, ANG_MIC - 90)).translate(
        (mx, my, z_mic)).translate((0, 0, 0))
    for s in (-1, 1):
        rx, ry = polar(RIN - 1.2, ANG_MIC + s * 10.5)
        p += caja(2.4, 2.4, 16, rx, ry, z_mic - 8)
    # aro de sello entre la pared y la cara del micrófono (la cara queda en r = 48.9)
    sello = Manifold.cylinder(0.8, 3.0, 3.0, 24) - Manifold.cylinder(1.0, 1.0, 1.0, 16).translate((0, 0, -0.1))
    sx, sy = polar(48.95, ANG_MIC)
    p += sello.rotate((-90, 0, 0)).rotate((0, 0, ANG_MIC - 90)).translate((sx, sy, z_mic))
    # rieles del amplificador en la pared
    for s in (-1, 1):
        rx, ry = polar(RIN - 1.2, ANG_AMP + s * 13.0)
        p += caja(2.4, 2.4, 20, rx, ry, T_BASE + 3)
    # repisas para la placa perforada (variante B), en las 4 esquinas de la placa de 70 x 70
    if variante.startswith("B"):
        zp = z_placa_B()
        for a in (45, 135, 225, 315):
            rx, ry = polar(RIN - 3.0, a)
            p += caja(6, 6, 1.8, rx, ry, zp - 1.8)
    return p


def z_placa_B():
    return T_BASE + B["H"] + 3.0


def tapa(z_tapa):
    p = cil(R, T_LID, z_tapa)
    p += tubo(RIN - TOL, RIN - TOL - 1.6, 3.0, z_tapa - 3.0)          # anillo que entra en el cuerpo
    P = MED["pantalla"]
    # ventana con bisel: la pantalla queda hundida 4.3 mm, por debajo del plano del anillo
    p -= cil(P["D_act"] / 2 + 0.3, T_LID + 1, z_tapa - 0.5, r2=P["D_act"] / 2 + 2.0)
    # marco que sostiene la pantalla bajo la tapa (3 postes con escalón)
    zp = z_tapa - HUNDIDO - P["H"]
    for ang in (210, 330, 90 + 180):
        x, y = polar(P["D"] / 2 + 1.6, ang)
        poste = cil(1.6, z_tapa - zp, zp, x, y, seg=24) - cil(P["D"] / 2 + 0.3, P["H"] + 0.01, zp - 0.005)
        p += poste
    A = MED["anillo"]
    p -= tubo(A["De"] / 2 + 0.3, A["Di"] / 2 - 0.3, T_LID - PIEL, z_tapa - 0.01)  # canal del anillo
    for ang in ANG_BOTONES:                                               # botones con émbolo impreso
        x, y = polar(R_BOTON, ang)
        p -= cil(2.7, T_LID + 1, z_tapa - 0.5, x, y, seg=32)
        lado = MED["boton"]["lado"]
        marco = caja(lado + 4, lado + 4, 6.5, x, y, z_tapa - 6.5) - caja(lado + 0.4, lado + 0.4, 6.7, x, y, z_tapa - 6.6)
        marco = marco.rotate((0, 0, 0))
        p += marco
    return p


def embolo():
    return cil(2.45, T_LID + 1.5, 0, seg=32) + cil(3.6, 1.0, 0, seg=32)


# ----------------------------------------------------------------------- componentes (volúmenes)
def componentes(variante, z_tapa):
    c = {}
    boc = caja(B["L"], B["W"], B["H"], 0, BOC_Y, T_BASE)
    for sx in (-1, 1):
        for sy in (-1, 1):
            boc -= cil(B["d_tor"] / 2, B["H"] + 1, T_BASE - 0.5, sx * B["tor_x"] / 2, BOC_Y + sy * B["tor_y"] / 2, seg=24)
    c["bocina"] = boc
    P = MED["pantalla"]
    zp = z_tapa - HUNDIDO - P["H"]
    c["pantalla"] = cil(P["D"] / 2, P["H"], zp) + caja(P["tab_w"], P["L"] - P["D"] / 2, P["H"], 0,
                                                         (P["L"] - P["D"] / 2) / 2, zp)
    c["pantalla_pines"] = caja(P["tab_w"] - 4, 4, 6.0, 0, P["L"] - P["D"] / 2 - 1, zp - 6.0)
    A = MED["anillo"]
    c["anillo"] = tubo(A["De"] / 2, A["Di"] / 2, A["H"], z_tapa + (T_LID - PIEL) - A["H"] - 0.05)
    for ang, nom in zip(ANG_BOTONES, NOMBRE_BOTONES):
        x, y = polar(R_BOTON, ang)
        lado = MED["boton"]["lado"]
        c["boton_" + nom] = caja(lado, lado, MED["boton"]["H"], x, y, z_tapa - 6.5)
    m = MED["mic"]
    zm = T_BASE + 18
    mx, my = polar(47.4, ANG_MIC)
    c["microfono"] = caja(m["L"], m["H"], m["W"], 0, 0, -m["W"] / 2).rotate((0, 0, ANG_MIC - 90)).translate((mx, my, zm))
    a = MED["amp"]
    ax, ay = polar(43.0, ANG_AMP)
    c["amplificador"] = caja(a["W"], a["H"] + a["bornera"], a["L"], 0, 0, 0).rotate(
        (0, 0, ANG_AMP - 90)).translate((ax, ay, T_BASE + 3))
    if variante.startswith("A"):
        z0 = T_BASE + E["pines"] + 0.5
        c["esp32"] = caja(E["L"], E["W"], E["pcb"] + E["arriba"], ESP_X, ESP_Y, z0)
        c["esp32_pines"] = caja(E["L"] - 6, E["W"], E["pines"], ESP_X, ESP_Y, z0 - E["pines"])
        cx, cy = polar(30, 300)
        c["capacitor"] = cil(MED["capacitor"]["D"] / 2, MED["capacitor"]["H"], T_BASE + B["H"] + 1, cx, cy)
    else:
        pb = MED["perfboard"]
        zp = z_placa_B()
        c["placa_perforada"] = caja(pb["L"], pb["W"], pb["H"], 0, 0, zp)
        z_e = zp + pb["H"] + MED["zocalo"]["H"]
        c["zocalos"] = caja(E["L"] - 4, E["W"], MED["zocalo"]["H"], 0, ESP_Y_B, zp + pb["H"])
        c["esp32"] = caja(E["L"], E["W"], E["pcb"] + E["arriba"], 0, ESP_Y_B, z_e)
        c["capacitor"] = cil(MED["capacitor"]["D"] / 2, MED["capacitor"]["H"], zp + pb["H"], -22, -20)
        # en B el amplificador va soldado sobre la placa (bornera hacia afuera)
        c["amplificador"] = caja(a["L"], a["W"], a["H"] + a["bornera"], 14, -20, zp + pb["H"])
    return c


# ----------------------------------------------------------------------- verificación de choques
def volumen(m):
    try:
        return m.volume()
    except AttributeError:
        return m.get_volume()


def verificar(partes, comps):
    choques = []
    nombres_c = list(comps)
    for i, a in enumerate(nombres_c):
        # dentro del radio interior
        mesh = comps[a].to_mesh()
        v = np.asarray(mesh.vert_properties)[:, :3]
        rmax = float(np.max(np.hypot(v[:, 0], v[:, 1])))
        if rmax > RIN + 0.01:
            choques.append(dict(tipo="fuera", a=a, rmax=round(rmax, 2)))
        for b in nombres_c[i + 1:]:
            if {a, b} in ({"esp32", "esp32_pines"}, {"pantalla", "pantalla_pines"}, {"esp32", "zocalos"},
                          {"zocalos", "placa_perforada"}, {"capacitor", "placa_perforada"},
                          {"amplificador", "placa_perforada"}):
                continue
            vol = volumen(comps[a] ^ comps[b])
            if vol > 0.5:
                choques.append(dict(tipo="componentes", a=a, b=b, mm3=round(vol, 1)))
        for pn, pm in partes.items():
            vol = volumen(comps[a] ^ pm)
            if vol > 0.5:
                choques.append(dict(tipo="pieza", a=a, b=pn, mm3=round(vol, 1)))
    return choques


def holguras(comps, z_tapa):
    """Distancias verticales clave."""
    def zr(m):
        v = np.asarray(m.to_mesh().vert_properties)[:, :3]
        return float(v[:, 2].min()), float(v[:, 2].max())
    out = {}
    pant_min = zr(comps["pantalla_pines"])[0]
    esp_max = zr(comps["esp32"])[1]
    boc_max = zr(comps["bocina"])[1]
    out["pines_pantalla_sobre_esp32_mm"] = round(pant_min - esp_max, 1)
    out["bocina_tope_z"] = round(boc_max, 1)
    out["altura_total_con_patas_mm"] = round(z_tapa + T_LID + PATAS, 1)
    return out


# ----------------------------------------------------------------------- render
COLORES = {"bocina": "#333333", "pantalla": "#1f3a93", "pantalla_pines": "#c9a227", "anillo": "#f5f5f5",
           "microfono": "#2e7d32", "amplificador": "#7b1fa2", "esp32": "#0d47a1", "esp32_pines": "#c9a227",
           "capacitor": "#455a64", "placa_perforada": "#a1887f", "zocalos": "#212121"}


def mesh_np(m):
    me = m.to_mesh()
    return np.asarray(me.vert_properties)[:, :3], np.asarray(me.tri_verts)


def dibujar(ax, m, color, alpha=1.0, dz=0.0, lw=0.0):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    v, t = mesh_np(m)
    v = v + np.array([0, 0, dz])
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    luz = np.array([0.4, -0.5, 0.75]); luz /= np.linalg.norm(luz)
    k = 0.45 + 0.55 * np.abs(n @ luz)
    import matplotlib.colors as mc
    rgb = np.array(mc.to_rgb(color))
    caras = np.clip(rgb[None, :] * k[:, None], 0, 1)
    fc = np.c_[caras, np.full(len(caras), alpha)]
    pc = Poly3DCollection(tri, facecolors=fc, edgecolors=fc, linewidths=0.15, antialiased=False)
    ax.add_collection3d(pc)


def render(nombre, partes, comps, z_tapa, ruta, modo):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(9, 9), dpi=130)
    ax = fig.add_subplot(111, projection="3d")
    if modo == "explosion":
        dz = {"base": -18, "cuerpo": 0, "tapa": 34}
        for pn, pm in partes.items():
            if pn in ("embolos", "cuerpo"):   # sin el cilindro, para ver el interior
                continue
            dibujar(ax, pm, "#e8e2d4" if pn != "tapa" else "#fafafa", 0.9, dz.get(pn, 0))
        for cn, cm in comps.items():
            extra = 34 if cn in ("pantalla", "pantalla_pines", "anillo") or cn.startswith("boton") else 0
            dibujar(ax, cm, COLORES.get(cn, "#ef6c00" if cn.startswith("boton") else "#888"), 1.0, extra)
        ax.view_init(elev=24, azim=-60)
        zlim = (-30, z_tapa + 45)
    else:  # corte: medio cuerpo y media tapa
        corte = Manifold.cube((300, 300, 300)).translate((-150, -300, -100))  # quita la mitad frente a la cámara
        for pn, pm in partes.items():
            if pn == "embolos":
                continue
            dibujar(ax, pm - corte, "#e8e2d4" if pn != "tapa" else "#fafafa", 0.95)
        for cn, cm in comps.items():
            dibujar(ax, cm, COLORES.get(cn, "#ef6c00" if cn.startswith("boton") else "#888"), 1.0)
        ax.view_init(elev=22, azim=-90)
        zlim = (-10, z_tapa + 10)
    lim = 60
    ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(*zlim)
    ax.set_box_aspect((2 * lim, 2 * lim, zlim[1] - zlim[0]))
    ax.set_axis_off()
    ax.set_title(nombre, fontsize=13)
    fig.tight_layout()
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def planta(nombre, comps, z_tapa, ruta, variante):
    """Vista superior 2D de la distribución interna (sin tapa)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Polygon
    fig, ax = plt.subplots(figsize=(8, 8), dpi=130)
    ax.add_patch(Circle((0, 0), R, fc="#f3efe6", ec="#555", lw=2))
    ax.add_patch(Circle((0, 0), RIN, fc="white", ec="#999", lw=1, ls="--"))
    orden = ["bocina", "placa_perforada", "esp32_pines", "zocalos", "esp32", "amplificador", "capacitor", "microfono",
             "anillo", "pantalla"] + [k for k in comps if k.startswith("boton")]
    from scipy.spatial import ConvexHull
    for cn in orden:
        if cn not in comps:
            continue
        v, t = mesh_np(comps[cn])
        pts = v[:, :2]
        if cn == "anillo":
            A = MED["anillo"]
            ax.add_patch(Circle((0, 0), A["De"] / 2, fc="none", ec="#e0a800", lw=6, alpha=0.6))
            continue
        h = ConvexHull(pts)
        col = COLORES.get(cn, "#ef6c00" if cn.startswith("boton") else "#888")
        alpha = 0.35 if cn in ("pantalla", "placa_perforada") else 0.85
        ax.add_patch(Polygon(pts[h.vertices], fc=col, ec="black", lw=0.8, alpha=alpha))
        cx, cy = pts[h.vertices].mean(axis=0)
        etiqueta = {"esp32": "ESP32-S3", "bocina": "Bocina 70×31", "amplificador": "MAX98357A",
                    "microfono": "INMP441", "capacitor": "1000 µF", "pantalla": "Pantalla Ø38",
                    "placa_perforada": "", "zocalos": "", "esp32_pines": ""}.get(cn, cn.replace("boton_", ""))
        if etiqueta:
            ax.text(cx, cy, etiqueta, ha="center", va="center", fontsize=8,
                    color="white" if cn in ("esp32", "bocina", "amplificador", "microfono") else "black",
                    weight="bold")
    ux, uy = polar(R + 5, ang_usb(variante))
    ax.annotate("USB-C", (ux, uy), fontsize=8, ha="center")
    mx, my = polar(R + 4, ANG_MIC)
    ax.annotate("orificio mic", (mx, my), fontsize=8, ha="center")
    ax.set_xlim(-62, 62); ax.set_ylim(-62, 62); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(nombre + " · vista superior sin tapa (mm)", fontsize=11)
    fig.tight_layout(); fig.savefig(ruta, facecolor="white"); plt.close(fig)


def seccion_lateral(nombre, partes, comps, z_tapa, ruta):
    """Corte por el plano x = 0 (de frente hacia atrás), en 2D y a escala."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    fig, ax = plt.subplots(figsize=(10, 6), dpi=130)

    def dibuja(m, fc, ec, alpha, etiqueta=None):
        cs = m.rotate((0, 90, 0)).slice(0.0)
        polys = cs.to_polygons()
        pts_all = []
        for poly in polys:
            pp = np.asarray(poly)
            if len(pp) < 3:
                continue
            xy = np.c_[pp[:, 1], pp[:, 0]]       # (y, z)
            ax.add_patch(Polygon(xy, closed=True, fc=fc, ec=ec, lw=0.6, alpha=alpha))
            pts_all.append(xy)
        if etiqueta and pts_all:
            allp = np.vstack(pts_all)
            ax.text(allp[:, 0].mean(), allp[:, 1].mean(), etiqueta, ha="center", va="center", fontsize=7,
                    color="white" if fc in ("#333333", "#0d47a1", "#7b1fa2", "#2e7d32", "#1f3a93") else "black")

    for pn, pm in partes.items():
        dibuja(pm, "#d8d0bf", "#6d6250", 1.0)
    etq = {"bocina": "bocina", "esp32": "ESP32", "pantalla": "pantalla", "anillo": "", "microfono": "mic",
           "placa_perforada": "placa perforada", "zocalos": "zócalos", "capacitor": "", "boton_HABLAR": ""}
    for cn, cm in comps.items():
        try:
            dibuja(cm, COLORES.get(cn, "#ef6c00" if cn.startswith("boton") else "#888"), "black", 0.9, etq.get(cn))
        except Exception:
            pass
    ax.axhline(0, color="#999", lw=0.5)
    ax.set_xlim(-60, 60)
    ax.set_ylim(-8, z_tapa + 8)
    ax.set_aspect("equal")
    ax.set_xlabel("frente (y+) ←→ atrás (y−), mm  ·  corte en x = 0")
    ax.set_ylabel("altura, mm")
    ax.set_xticks(range(-50, 51, 10))
    ax.invert_xaxis()
    ax.grid(alpha=0.25)
    ax.set_title(nombre + f" · corte lateral · altura total {z_tapa + T_LID + PATAS:.0f} mm con patas", fontsize=11)
    fig.tight_layout(); fig.savefig(ruta, facecolor="white"); plt.close(fig)


def exportar_stl(m, ruta):
    import trimesh
    v, t = mesh_np(m)
    trimesh.Trimesh(v, t, process=False).export(ruta)


# ----------------------------------------------------------------------- principal
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    informe = {"medidas": MED, "carcasa": dict(diametro=2 * R, pared=WALL), "variantes": {}}
    for var, cfg in VARIANTES.items():
        zt = cfg["z_tapa"]
        partes = {"base": base(), "cuerpo": cuerpo(zt, var), "tapa": tapa(zt)}
        if var.startswith("A"):
            partes["base"] = partes["base"] + cuna_esp32()
        comps = componentes(var, zt)
        ch = verificar(partes, comps)
        hol = holguras(comps, zt)
        informe["variantes"][var] = dict(choques=ch, holguras=hol, altura_cuerpo=round(zt - T_BASE, 1))
        d = os.path.join(OUT, var)
        os.makedirs(d, exist_ok=True)
        for pn, pm in partes.items():
            exportar_stl(pm, os.path.join(d, f"desofi_{var[0]}_{pn}.stl"))
        exportar_stl(embolo(), os.path.join(d, f"desofi_{var[0]}_embolo_boton_x5.stl"))
        titulo = {"A": "Opción A · cableado directo", "B": "Opción B · placa perforada"}[var[0]]
        render(titulo + " · vista explosionada (sin el cilindro)", partes, comps, zt, os.path.join(OUT, f"{var}_explosion.png"), "explosion")
        seccion_lateral(titulo, partes, comps, zt, os.path.join(OUT, f"{var}_corte.png"))
        planta(titulo, comps, zt, os.path.join(OUT, f"{var}_planta.png"), var)
        print(var, "· choques:", len(ch), "·", hol)
        for c in ch:
            print("   ", c)
    with open(os.path.join(OUT, "informe.json"), "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=1)
