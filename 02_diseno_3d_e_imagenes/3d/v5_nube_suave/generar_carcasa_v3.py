"""DESOFÍ · Carcasa v3 «luna» Ø112 con mini protoboard (6 dic 2026)

Decisiones (6 dic):
  · El circuito se queda en la mini protoboard Steren de 400 puntos (≈ 83 × 55 × 8.5 mm), sin soldar
    (solo los botones llevan cable soldado). La ESP32-S3 va montada en la proto.
  · La luna crece de Ø104 a Ø112 y sube: la proto va en una REPISA encima de la bocina CQRobot.
  · Bocina boca abajo sobre la base (rejilla + orificios alrededor: sonido 360°), como en la v2.
  · Tapa con pantalla redonda GC9A01 al centro, halo WS2812B ×16 bajo una piel de 0.8 mm y 5 botones.
  · El USB-C de la ESP32 sale por la pared trasera (y−). La pestaña de la pantalla apunta hacia atrás,
    encima del cuerpo de la ESP32, para que sus jumpers no choquen con los de la proto.

Piezas a imprimir: base, cuerpo, repisa, tapa, 5 émbolos de botón y 4 patas (ninguna necesita soportes).
Unidades: mm. Origen: centro de la base, z hacia arriba, frente = y+.
Requiere: pip install manifold3d trimesh matplotlib numpy scipy
"""
import json
import math
import os
import sys

import numpy as np
from manifold3d import Manifold

SEG = 128
OUT = sys.argv[1] if len(sys.argv) > 1 and __name__ == "__main__" else "salida_v3"

# ----------------------------------------------------------------------- medidas (fichas técnicas, v2 + proto)
MED = {
    "esp32": dict(L=70.0, W=28.0, pcb=1.6, arriba=3.5, header=2.5, fila=25.4),  # clon DevKitC-1 N16R8
    "bocina": dict(L=70.0, W=31.0, H=17.0, tor_x=63.0, tor_y=24.0, d_tor=3.4),   # CQRobot encapsulada
    "pantalla": dict(D=38.0, L=45.5, H=4.5, D_act=32.4, tab_w=20.0),            # GC9A01 redonda, 7 pines
    "anillo": dict(De=68.0, Di=54.0, H=3.3),                                    # WS2812B ×16
    "amp": dict(L=19.4, W=17.8, H=3.0, bornera=8.0),                            # MAX98357A
    "mic": dict(L=14.0, W=14.0, H=3.0),                                         # módulo INMP441
    "boton": dict(lado=6.0, H=5.0),                                             # pulsador 6 × 6
    "capacitor": dict(D=10.0, H=13.0),                                          # 1000 µF 25 V
    "proto": dict(L=83.0, W=55.0, H=8.5, paso=2.54, columnas=30),               # Steren mini 400 puntos
    "jumper": dict(alto=14.0, curva=8.0),                                       # carcasa Dupont + curva del cable
}

# ----------------------------------------------------------------------- carcasa
R = 56.0           # radio exterior (Ø112)
WALL = 2.4
RIN = R - WALL     # 53.6
TOL = 0.3
T_BASE = 3.0
T_LID = 3.0
PIEL = 0.8         # piel de la tapa sobre el anillo (PLA blanco: deja pasar la luz)
HUNDIDO = 1.4      # la cara de la pantalla queda 1.4 mm bajo la tapa
PATAS = 4.0

B, E, P, A, PB = MED["bocina"], MED["esp32"], MED["pantalla"], MED["anillo"], MED["proto"]

# ---- alturas
Z_REP = T_BASE + B["H"] + 1.5           # cara inferior de la repisa (1.5 mm sobre la bocina)
T_REP = 2.0
Z_PB = Z_REP + T_REP                    # cara inferior de la proto
Z_PB_TOP = Z_PB + PB["H"]               # 32.0
Z_ESP = Z_PB_TOP + E["header"]          # cara inferior del PCB de la ESP32
Z_ESP_TOP = Z_ESP + E["pcb"] + E["arriba"]
Z_JUMP_TOP = Z_PB_TOP + MED["jumper"]["alto"] + MED["jumper"]["curva"]   # techo de los jumpers de la proto
R_REP = 50.8                            # radio de la repisa (libra los rieles de la pared)

# ---- proto: eje largo a lo largo de y; extremo trasero lo más cerca posible de la pared
PB_X = 0.0
PB_Y0 = -math.sqrt((RIN - 0.5) ** 2 - (PB["W"] / 2) ** 2)    # borde trasero (≈ −45.4)
PB_Y1 = PB_Y0 + PB["L"]                                      # borde delantero
COL0 = PB_Y0 + (PB["L"] - (PB["columnas"] - 1) * PB["paso"]) / 2   # centro de la columna 1


def col_y(n):
    return COL0 + (n - 1) * PB["paso"]


# ---- ESP32: 22 pines por lado en las columnas 1–22, USB hacia atrás
ESP_PIN0, ESP_PIN1 = col_y(1), col_y(22)
ESP_Y0 = (ESP_PIN0 + ESP_PIN1) / 2 - E["L"] / 2            # extremo del USB
ESP_Y1 = ESP_Y0 + E["L"]
ESP_YC = (ESP_Y0 + ESP_Y1) / 2
USB_SALIENTE = 0.8                                           # el conector sobresale del PCB

# ---- pantalla (zp = cara inferior del módulo)
Z_PANT_MIN = max(Z_ESP_TOP + 2.0 + 6.0 + MED["jumper"]["alto"],   # jumpers de la pantalla sobre la ESP32
                 Z_JUMP_TOP + 2.0)                                # cuerpo de la pantalla sobre los jumpers
ZP = math.ceil(Z_PANT_MIN * 2) / 2
Z_TAPA = ZP + P["H"] + HUNDIDO          # cara inferior de la tapa
ANG_TAB = 270.0                         # la pestaña de pines apunta hacia atrás (y−)

# ---- pared
ANG_BOTONES = [90, 126, 162, 54, 18]
NOMBRE_BOTONES = ["HABLAR", "SILENCIAR", "VOL-", "VOL+", "TOQUE"]
R_BOTON = 44.0
ANG_MIC = 90.0                          # micrófono al frente
Z_MIC = Z_PB_TOP + 20.0
ANG_AMP = 180.0                         # amplificador en la pared x− (a la derecha vista de frente), sobre la repisa
Z_AMP = Z_PB + 2.0
Z_USB = Z_ESP + E["pcb"] + 1.6          # centro del conector USB-C
USB_W, USB_H = 24.0, 8.0                # ranura ancha: sirve para cualquiera de los dos USB de la placa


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


def unir(lista):
    m = None
    for x in lista:
        m = x if m is None else m + x
    return m


# ----------------------------------------------------------------------- piezas
def base():
    p = cil(R, T_BASE)
    p += tubo(RIN - TOL, RIN - TOL - 1.6, 3.0, T_BASE)            # anillo que entra en el cuerpo
    for a in (45, 135, 225, 315):                                  # orificios para las 4 patas (piezas aparte:
        x, y = polar(44, a)                                        # así la base se imprime plana, sin soportes)
        p -= cil(1.75, 2.2, -0.1, x, y, seg=24)
    hoyos = []
    for i in range(-14, 15):                                       # rejilla bajo la bocina (boca abajo)
        for j in range(-5, 6):
            x, y = i * 2.4, j * 2.4 + (1.2 if i % 2 else 0)
            if abs(x) <= 30 and abs(y) <= 11.5:
                hoyos.append(cil(0.9, T_BASE + 0.2, -0.1, x, y, seg=16))
    p -= unir(hoyos)
    for sx in (-1, 1):                                             # pernos en los orificios de la bocina
        for sy in (-1, 1):
            p += cil(1.5, 5.0, T_BASE, sx * B["tor_x"] / 2, sy * B["tor_y"] / 2, seg=24)
    return p


def cuerpo():
    h = Z_TAPA - T_BASE
    p = tubo(R, RIN, h, T_BASE)
    # 48 orificios alrededor de la parte baja (salida de sonido 360°)
    hoyos = []
    for k in range(48):
        ang = k * 7.5
        c = Manifold.cylinder(WALL + 2, 1.4, 1.4, 16).rotate((0, 90, 0)).translate((-(WALL + 2) / 2, 0, 0))
        hoyos.append(c.rotate((0, 0, ang)).translate((*polar(R - WALL / 2, ang), T_BASE + 7)))
    p -= unir(hoyos)
    # repisa: aro de apoyo con chaflán de 45° debajo (se imprime sin soportes)
    ancho = RIN - (R_REP - 1.8)
    aro = tubo(RIN + 0.01, RIN - ancho, 2.0, Z_REP - 2.0)
    cono = cil(RIN + 0.01, ancho, Z_REP - 2.0 - ancho, r2=RIN + 0.01) - cil(RIN + 0.02, ancho + 0.02, Z_REP - 2.0 - ancho - 0.01, r2=RIN - ancho)
    p += aro + cono
    # ranura del USB-C en la pared trasera
    ux, uy = polar(R, 270)
    p -= caja(USB_W, 12, USB_H, ux, uy, Z_USB - USB_H / 2)
    # rebaje exterior alrededor del USB (la funda del cable entra 1.2 mm)
    p -= caja(USB_W + 6, 2.4, USB_H + 6, ux, uy - 0.0, Z_USB - (USB_H + 6) / 2) - cil(R - 1.2, 200, -50)
    # micrófono: puerto Ø2, dos rieles y aro de sello
    mx, my = polar(R - WALL / 2, ANG_MIC)
    p -= Manifold.cylinder(WALL + 2, 1.0, 1.0, 16).rotate((90, 0, 0)).rotate((0, 0, ANG_MIC - 90)).translate((mx, my + (WALL + 2) / 2, Z_MIC))
    for s in (-1, 1):
        rx, ry = polar(RIN - 1.2, ANG_MIC + s * 9.6)
        p += caja(2.4, 2.4, 16, rx, ry, Z_MIC - 8)
    sello = Manifold.cylinder(0.8, 3.0, 3.0, 24) - Manifold.cylinder(1.0, 1.0, 1.0, 16).translate((0, 0, -0.1))
    p += sello.rotate((-90, 0, 0)).translate((0, RIN - 0.8, Z_MIC))   # aro entre la pared y la cara del mic
    # rieles del amplificador (pared izquierda, sobre la repisa)
    for s in (-1, 1):
        rx, ry = polar(RIN - 1.2, ANG_AMP + s * 12.5)
        p += caja(2.4, 2.4, 22, rx, ry, Z_AMP)
    return p


def repisa():
    p = cil(R_REP, T_REP, Z_REP)
    # guías de la proto (lados y frente); atrás queda abierta para que la proto llegue a la pared
    g = 0.4
    lados = [caja(1.6, PB["L"] + g, 3.0, s * (PB["W"] / 2 + g + 0.8), (PB_Y0 + PB_Y1) / 2 + g / 2, Z_PB) for s in (-1, 1)]
    frente = caja(PB["W"] + 2 * g + 3.2, 1.6, 3.0, 0, PB_Y1 + g + 0.8, Z_PB)
    guias = unir(lados + [frente]) ^ cil(R_REP, 20, Z_PB - 1)
    p += guias
    # muesca para los cables de la bocina, junto al amplificador
    p -= caja(9, 12, T_REP + 2, -R_REP + 3.5, 0, Z_REP - 1)
    # ventanas de aligeramiento bajo la proto (también dejan ver la etiqueta de la bocina)
    for sx in (-1, 1):
        for y in (-20, 6):
            p -= caja(16, 20, T_REP + 2, sx * 12, y, Z_REP - 1)
    # flecha «USB» grabada atrás (indica hacia dónde va la ESP32)
    flecha = caja(2.0, 8, 0.8, 0, -46.5 + 4, Z_REP + T_REP - 0.6)
    punta = Manifold.cylinder(0.8, 3.0, 0.01, 3).rotate((0, 0, -90)).translate((0, -48.0, Z_REP + T_REP - 0.6))
    p -= flecha + punta
    return p


def tapa():
    zt = Z_TAPA
    p = cil(R, T_LID, zt)
    p += tubo(RIN - TOL, RIN - TOL - 1.6, 3.0, zt - 3.0)                 # anillo que entra en el cuerpo
    p -= cil(P["D_act"] / 2 + 0.3, T_LID + 1, zt - 0.5, r2=P["D_act"] / 2 + 2.0)   # ventana con bisel
    for ang in (30, 150, 90):                                            # 3 postes; la pestaña va a 270°
        x, y = polar(P["D"] / 2 + 1.6, ang)
        p += cil(1.6, zt - ZP, ZP, x, y, seg=24) - cil(P["D"] / 2 + 0.3, P["H"] + 0.01, ZP - 0.005)
    p -= tubo(A["De"] / 2 + 0.3, A["Di"] / 2 - 0.3, T_LID - PIEL, zt - 0.01)   # canal del anillo
    for ang in ANG_BOTONES:                                              # botones con émbolo impreso
        x, y = polar(R_BOTON, ang)
        p -= cil(2.7, T_LID + 1, zt - 0.5, x, y, seg=32)
        lado = MED["boton"]["lado"]
        marco = caja(lado + 4, lado + 4, 6.5, x, y, zt - 6.5) - caja(lado + 0.4, lado + 0.4, 6.7, x, y, zt - 6.6)
        # ventana lateral para sacar los cables soldados del botón
        marco -= caja(lado + 6, 3.0, 4.0, x, y, zt - 6.6).rotate((0, 0, 0))
        p += marco
    return p


def pata():
    """Pata Ø10 × 4 mm con perno Ø3.2 × 2 que entra en la base (el sonido sale por debajo)."""
    return cil(5.0, PATAS, 0, seg=48) + cil(1.6, 2.0, PATAS, seg=24)


def embolo():
    return cil(2.45, T_LID + 1.5, 0, seg=32) + cil(3.6, 1.0, 0, seg=32)


# ----------------------------------------------------------------------- componentes (volúmenes y posiciones)
def componentes():
    c, info = {}, {}
    boc = caja(B["L"], B["W"], B["H"], 0, 0, T_BASE)
    for sx in (-1, 1):
        for sy in (-1, 1):
            boc -= cil(B["d_tor"] / 2, B["H"] + 1, T_BASE - 0.5, sx * B["tor_x"] / 2, sy * B["tor_y"] / 2, seg=24)
    c["bocina"] = boc
    info["bocina"] = dict(centro=[0, 0, T_BASE + B["H"] / 2], tam=[B["L"], B["W"], B["H"]])

    c["proto"] = caja(PB["W"], PB["L"], PB["H"], PB_X, (PB_Y0 + PB_Y1) / 2, Z_PB)
    info["proto"] = dict(centro=[PB_X, (PB_Y0 + PB_Y1) / 2, Z_PB + PB["H"] / 2], tam=[PB["W"], PB["L"], PB["H"]],
                         col1_y=COL0, paso=PB["paso"])

    c["esp32"] = caja(E["W"], E["L"], E["pcb"] + E["arriba"], 0, ESP_YC, Z_ESP)
    c["esp32_usb"] = caja(20, 7.5 + USB_SALIENTE, 3.2, 0, ESP_Y0 + (7.5 - USB_SALIENTE) / 2 - 0.0, Z_ESP + E["pcb"])
    c["esp32_pines"] = caja(E["fila"] + 2.54, ESP_PIN1 - ESP_PIN0 + 2.54, E["header"], 0, (ESP_PIN0 + ESP_PIN1) / 2, Z_PB_TOP)
    info["esp32"] = dict(centro=[0, ESP_YC, Z_ESP + (E["pcb"] + E["arriba"]) / 2], tam=[E["W"], E["L"], E["pcb"] + E["arriba"]],
                         z_pcb=Z_ESP, y_usb=ESP_Y0 - USB_SALIENTE, columnas="1–22")

    cap_x, cap_y = PB["W"] / 2 - 3.5, PB_Y1 - 6.0
    c["capacitor"] = cil(MED["capacitor"]["D"] / 2, MED["capacitor"]["H"], Z_PB_TOP, cap_x, cap_y)
    info["capacitor"] = dict(centro=[cap_x, cap_y, Z_PB_TOP + MED["capacitor"]["H"] / 2], d=MED["capacitor"]["D"], h=MED["capacitor"]["H"])

    zp = ZP
    pant = cil(P["D"] / 2, P["H"], zp) + caja(P["tab_w"], P["L"] - P["D"] / 2, P["H"], 0, -(P["L"] - P["D"] / 2) / 2, zp)
    c["pantalla"] = pant
    y_pin = -(P["L"] - P["D"] / 2) + 2.0
    c["pantalla_pines"] = caja(P["tab_w"] - 2, 3.0, 6.0, 0, y_pin, zp - 6.0)
    info["pantalla"] = dict(centro=[0, 0, zp + P["H"] / 2], d=P["D"], h=P["H"], d_act=P["D_act"], tab=[P["tab_w"], P["L"] - P["D"] / 2],
                            ang_tab=ANG_TAB, y_pines=y_pin)

    z_an = Z_TAPA + (T_LID - PIEL) - A["H"] - 0.05
    c["anillo"] = tubo(A["De"] / 2, A["Di"] / 2, A["H"], z_an)
    info["anillo"] = dict(centro=[0, 0, z_an + A["H"] / 2], de=A["De"], di=A["Di"], h=A["H"], leds=16)

    for ang, nom in zip(ANG_BOTONES, NOMBRE_BOTONES):
        x, y = polar(R_BOTON, ang)
        lado = MED["boton"]["lado"]
        c["boton_" + nom] = caja(lado, lado, MED["boton"]["H"], x, y, Z_TAPA - 6.5)
        info["boton_" + nom] = dict(centro=[x, y, Z_TAPA - 6.5 + MED["boton"]["H"] / 2], lado=lado, h=MED["boton"]["H"], ang=ang)

    m = MED["mic"]
    rm = RIN - 0.8 - m["H"] / 2
    mx, my = polar(rm, ANG_MIC)
    c["microfono"] = caja(m["L"], m["H"], m["W"], mx, my, Z_MIC - m["W"] / 2)
    info["microfono"] = dict(centro=[mx, my, Z_MIC], tam=[m["L"], m["H"], m["W"]], ang=ANG_MIC)

    a = MED["amp"]
    prof = a["H"] + a["bornera"]
    ra = RIN - 1.0 - prof / 2
    ax_, ay_ = polar(ra, ANG_AMP)
    c["amplificador"] = caja(prof, a["W"], a["L"], ax_, ay_, Z_AMP)
    info["amplificador"] = dict(centro=[ax_, ay_, Z_AMP + a["L"] / 2], tam=[prof, a["W"], a["L"]], ang=ANG_AMP)

    # zonas donde se paran las carcasas Dupont (no son piezas: sirven para revisar espacio)
    zj = Z_JUMP_TOP - Z_PB_TOP
    lado_x0 = E["W"] / 2             # los jumpers solo caben fuera del PCB de la ESP32
    zona = caja(PB["W"] / 2 - lado_x0, PB["L"], zj, (lado_x0 + PB["W"] / 2) / 2, (PB_Y0 + PB_Y1) / 2, Z_PB_TOP)
    zona += caja(PB["W"] / 2 - lado_x0, PB["L"], zj, -(lado_x0 + PB["W"] / 2) / 2, (PB_Y0 + PB_Y1) / 2, Z_PB_TOP)
    zona += caja(2 * lado_x0, PB_Y1 - ESP_Y1, zj, 0, (ESP_Y1 + PB_Y1) / 2, Z_PB_TOP)
    c["zona_jumpers_proto"] = zona
    c["zona_jumpers_pantalla"] = caja(P["tab_w"] - 2, 6.0, MED["jumper"]["alto"], 0, y_pin, zp - 6.0 - MED["jumper"]["alto"])
    info["zonas"] = dict(jumpers_proto_techo=Z_JUMP_TOP, jumpers_pantalla_piso=zp - 6.0 - MED["jumper"]["alto"])
    return c, info


# ----------------------------------------------------------------------- verificación
def volumen(m):
    try:
        return m.volume()
    except AttributeError:
        return m.get_volume()


PADRES = [{"esp32", "esp32_pines"}, {"esp32_pines", "zona_jumpers_proto"}, {"esp32", "esp32_usb"}, {"pantalla", "pantalla_pines"}, {"esp32_pines", "proto"},
          {"pantalla_pines", "zona_jumpers_pantalla"}, {"capacitor", "zona_jumpers_proto"}, {"esp32_usb", "esp32_pines"}]


def verificar(partes, comps):
    choques = []
    nombres = list(comps)
    for i, a in enumerate(nombres):
        v = np.asarray(comps[a].to_mesh().vert_properties)[:, :3]
        rmax = float(np.max(np.hypot(v[:, 0], v[:, 1])))
        if rmax > RIN + 0.01 and a not in ("esp32_usb",):
            choques.append(dict(tipo="fuera", a=a, rmax=round(rmax, 2)))
        for b in nombres[i + 1:]:
            if {a, b} in PADRES:
                continue
            vol = volumen(comps[a] ^ comps[b])
            if vol > 0.5:
                choques.append(dict(tipo="componentes", a=a, b=b, mm3=round(vol, 1)))
        for pn, pm in partes.items():
            if a.startswith("zona") and pn == "cuerpo":
                pass
            vol = volumen(comps[a] ^ pm)
            if vol > 0.5:
                choques.append(dict(tipo="pieza", a=a, b=pn, mm3=round(vol, 1)))
    return choques


def zr(m):
    v = np.asarray(m.to_mesh().vert_properties)[:, :3]
    return float(v[:, 2].min()), float(v[:, 2].max())


def holguras(comps):
    out = {}
    out["repisa_sobre_bocina_mm"] = round(Z_REP - zr(comps["bocina"])[1], 1)
    out["jumpers_pantalla_sobre_esp32_mm"] = round(zr(comps["zona_jumpers_pantalla"])[0] - zr(comps["esp32"])[1], 1)
    out["pantalla_sobre_jumpers_proto_mm"] = round(ZP - Z_JUMP_TOP, 1)
    # USB: cuánto debe entrar el conector desde la cara exterior de la pared
    x_usb = 6.0
    y_pared_ext = -math.sqrt(R ** 2 - x_usb ** 2)
    y_conector = ESP_Y0 - USB_SALIENTE
    out["usb_profundidad_desde_fuera_mm"] = round(y_conector - y_pared_ext - 1.2, 1)   # 1.2 = rebaje exterior
    out["usb_hueco_conector_pared_mm"] = round(y_conector - (-math.sqrt(RIN ** 2 - x_usb ** 2)), 1)
    out["esquina_proto_a_pared_mm"] = round(RIN - math.hypot(PB["W"] / 2, PB_Y0), 2)
    out["esquina_esp32_a_pared_mm"] = round(RIN - math.hypot(E["W"] / 2, ESP_Y0), 2)
    out["columnas_libres_frente_esp32"] = int(sum(1 for n in range(1, 31) if col_y(n) > ESP_Y1 + 1.0))
    out["altura_total_con_patas_mm"] = round(Z_TAPA + T_LID + PATAS, 1)
    out["diametro_mm"] = 2 * R
    return out


# ----------------------------------------------------------------------- exportación
def mesh_np(m):
    me = m.to_mesh()
    return np.asarray(me.vert_properties)[:, :3], np.asarray(me.tri_verts)


def exportar_stl(m, ruta):
    import trimesh
    v, t = mesh_np(m)
    trimesh.Trimesh(v, t, process=False).export(ruta)


def exportar_glb(piezas, ruta):
    """Piezas impresas con nombre (z arriba, mm). El visor pone colores y materiales."""
    import trimesh
    esc = trimesh.Scene()
    for nombre, m in piezas.items():
        v, t = mesh_np(m)
        tm = trimesh.Trimesh(v, t, process=True)
        tm.merge_vertices()
        esc.add_geometry(tm, node_name=nombre, geom_name=nombre)
    esc.export(ruta)


def corte_png(partes, comps, ruta, titulo=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    fig, axs = plt.subplots(1, 2, figsize=(16, 6.5), dpi=120)
    colores = {"bocina": "#333333", "proto": "#f2efe6", "esp32": "#0d47a1", "esp32_usb": "#9e9e9e", "esp32_pines": "#212121",
               "capacitor": "#455a64", "pantalla": "#1f3a93", "pantalla_pines": "#c9a227", "anillo": "#ffd54f",
               "microfono": "#2e7d32", "amplificador": "#7b1fa2", "zona_jumpers_proto": "#ff8a65", "zona_jumpers_pantalla": "#ff8a65"}
    for ax, plano, eje, titulo in ((axs[0], "x", 1, "Corte x = 0 (frente y+ a la izquierda)"), (axs[1], "y", 0, "Corte y = −20 (sobre la ESP32)")):
        def dib(m, fc, ec, alpha):
            if plano == "x":
                cs = m.rotate((0, 90, 0)).slice(0.0)
                conv = lambda pp: np.c_[pp[:, 1], pp[:, 0]]
            else:
                cs = m.translate((0, 20, 0)).rotate((90, 0, 0)).slice(0.0)
                conv = lambda pp: np.c_[pp[:, 0], -pp[:, 1]]
            for poly in cs.to_polygons():
                pp = np.asarray(poly)
                if len(pp) >= 3:
                    ax.add_patch(Polygon(conv(pp), closed=True, fc=fc, ec=ec, lw=0.6, alpha=alpha))
        for pn, pm in partes.items():
            dib(pm, "#d8d0bf", "#6d6250", 1.0)
        for cn, cm in comps.items():
            try:
                dib(cm, colores.get(cn, "#ef6c00"), "black", 0.35 if cn.startswith("zona") else 0.9)
            except Exception:
                pass
        ax.set_xlim(-60, 60); ax.set_ylim(-6, Z_TAPA + 8); ax.set_aspect("equal"); ax.grid(alpha=0.25)
        if plano == "x":
            ax.invert_xaxis()
        ax.set_title(titulo)
    fig.suptitle(titulo or f"DESOFÍ v3 · Ø{2 * R:.0f} × {Z_TAPA + T_LID + PATAS:.0f} mm (naranja = espacio para jumpers)")
    fig.tight_layout(); fig.savefig(ruta, facecolor="white"); plt.close(fig)


# ----------------------------------------------------------------------- principal
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    partes = {"base": base(), "cuerpo": cuerpo(), "repisa": repisa(), "tapa": tapa()}
    comps, info = componentes()
    ch = verificar(partes, comps)
    hol = holguras(comps)
    informe = dict(medidas=MED, carcasa=dict(diametro=2 * R, pared=WALL, z_tapa=Z_TAPA, z_repisa=Z_REP, zp=ZP,
                                             r_repisa=R_REP, z_mic=Z_MIC, z_usb=Z_USB, usb=[USB_W, USB_H],
                                             r_boton=R_BOTON, ang_botones=dict(zip(NOMBRE_BOTONES, ANG_BOTONES)),
                                             t_base=T_BASE, t_tapa=T_LID, patas=PATAS, piel=PIEL),
                   componentes=info, choques=ch, holguras=hol)
    with open(os.path.join(OUT, "informe_v3.json"), "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=1)
    print("holguras:", json.dumps(hol, ensure_ascii=False, indent=1))
    print("choques:", len(ch))
    for c in ch:
        print("  ", c)
    if "--rapido" not in sys.argv:
        d = os.path.join(OUT, "stl")
        os.makedirs(d, exist_ok=True)
        for pn, pm in partes.items():
            exportar_stl(pm, os.path.join(d, f"desofi_v3_{pn}.stl"))
        exportar_stl(embolo(), os.path.join(d, "desofi_v3_embolo_boton_x5.stl"))
        exportar_stl(pata(), os.path.join(d, "desofi_v3_pata_x4.stl"))
        exportar_glb(dict(partes, embolo=embolo(), pata=pata()), os.path.join(OUT, "desofi_v3_piezas.glb"))
        corte_png(partes, comps, os.path.join(OUT, "desofi_v3_cortes.png"))
        print("listo:", OUT)
