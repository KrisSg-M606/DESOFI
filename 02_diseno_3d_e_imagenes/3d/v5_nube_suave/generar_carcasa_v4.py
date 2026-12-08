"""DESOFÍ · Carcasa v4 «nube» (6 dic 2026)

Mismo interior que la v3 (generar_carcasa_v3.py): mini proto en repisa sobre la bocina CQRobot, ESP32 con USB
hacia atrás, pantalla GC9A01 + halo + 5 botones en la tapa. Cambia solo lo de afuera:
  · El cuerpo se cubre con 3 filas de burbujas (36 esferas de Ø28 que sobresalen 4 mm): nube + «circulitos».
  · Corona de nubecitas (pieza aparte) que se pega sobre la orilla de la tapa, alrededor de la cara.
  · El micrófono baja a un valle entre burbujas (z = 33) y el USB tiene un nicho limpio.
  · Diámetro máximo 120 mm: cabe en una cama de filamento de 22 × 22 cm y, justo, en resina tipo Saturn (21.8 × 12.3 cm).
Ninguna pieza necesita soportes en impresión de filamento con la orientación indicada.
"""
import json
import math
import os
import sys

import numpy as np
from manifold3d import Manifold

import generar_carcasa_v3 as v3

OUT = sys.argv[1] if len(sys.argv) > 1 else "salida_v4"

# ---- parámetros de la nube
R_MAX = 60.0                 # radio máximo de burbujas y corona (Ø120)
R_BURBUJA = 12.0             # radio medio de las esferas (varían de 10 a 13.5)
RC_BURBUJA = R_MAX - R_BURBUJA
RADIOS = [12.0, 10.0, 13.5, 11.0, 12.5, 10.5]
FILAS = [(9.0, 0.0), (20.5, 11.25), (32.0, 0.0), (43.5, 11.25), (55.0, 0.0), (65.0, 11.25)]   # (z, desfase): ladrillo de 6 filas
N_FILA = 16
SALIENTE = R_MAX - 56.0      # todas sobresalen hasta Ø120
N_BURBUJAS = 0
v3.Z_MIC = 33.0              # el micrófono va en un valle de la fila de en medio (75° y 105° tienen burbuja)
Z_MIC = v3.Z_MIC
CORONA_IN = 47.5             # libra los émbolos de los botones (R 44 + 2.45 = 46.45)
Z_TOP = v3.Z_TAPA + v3.T_LID # cara de arriba de la tapa
N_CORONA = 14

cil, caja, polar, tubo, unir = v3.cil, v3.caja, v3.polar, v3.tubo, v3.unir
R, RIN, WALL, T_BASE = v3.R, v3.RIN, v3.WALL, v3.T_BASE


def esfera(r, x, y, z, seg=56):
    return Manifold.sphere(r, seg).translate((x, y, z))


def burbujas():
    """96 esferas de tamaños variados, encimadas, que cubren toda la pared: textura de nube.
    Cada una sobresale lo mismo (4 mm) para no pasar de Ø120. Se deja libre la ventanita del micrófono."""
    rnd = np.random.default_rng(6)
    out, n = [], 0
    for fila, (z, desfase) in enumerate(FILAS):
        for k in range(N_FILA):
            r = RADIOS[(k + 2 * fila) % len(RADIOS)]
            a = desfase + k * 360.0 / N_FILA + rnd.uniform(-3.0, 3.0)
            zz = z + rnd.uniform(-1.5, 1.5)
            d_mic = abs((a - v3.ANG_MIC + 180) % 360 - 180)
            if d_mic < 14 and abs(zz - Z_MIC) < 12:
                continue
            x, y = polar(R_MAX - r, a)
            out.append(esfera(r, x, y, zz))
            n += 1
    global N_BURBUJAS
    N_BURBUJAS = n
    return unir(out)


def cuerpo_nube():
    h = v3.Z_TAPA - T_BASE
    p = cil(R, h, T_BASE) + (burbujas() ^ cil(R_MAX + 1, h, T_BASE))     # burbujas recortadas arriba y abajo
    p -= cil(RIN, h + 2, T_BASE - 1)                                       # el hueco interior de la v3, intacto
    # 16 «circulitos» de sonido abajo, entre las burbujas de la fila baja
    hoyos = []
    for k in range(N_FILA):
        ang = 11.25 + k * 22.5
        c = Manifold.cylinder(WALL + 4, 1.6, 1.6, 24).rotate((0, 90, 0)).translate((-(WALL + 4) / 2, 0, 0))
        hoyos.append(c.rotate((0, 0, ang)).translate((*polar(R - WALL / 2, ang), T_BASE + 5.0)))
    p -= unir(hoyos)
    # aro de la repisa con chaflán de 45° (igual que la v3)
    ancho = RIN - (v3.R_REP - 1.8)
    aro = tubo(RIN + 0.01, RIN - ancho, 2.0, v3.Z_REP - 2.0)
    cono = cil(RIN + 0.01, ancho, v3.Z_REP - 2.0 - ancho, r2=RIN + 0.01) - cil(RIN + 0.02, ancho + 0.02, v3.Z_REP - 2.0 - ancho - 0.01, r2=RIN - ancho)
    p += aro + cono
    # USB-C: ranura + nicho limpio (quita las burbujas vecinas y deja la pared a r = 54.8)
    ux, uy = polar(R, 270)
    nicho = caja(v3.USB_W + 8, 30, v3.USB_H + 8, ux, uy, v3.Z_USB - (v3.USB_H + 8) / 2) - cil(R - 1.2, 200, -50)
    p -= nicho
    p -= caja(v3.USB_W, 14, v3.USB_H, ux, uy, v3.Z_USB - v3.USB_H / 2)
    # micrófono: puerto Ø2, rieles y aro de sello
    mx, my = polar(R - WALL / 2, v3.ANG_MIC)
    p -= Manifold.cylinder(WALL + 6, 1.0, 1.0, 16).rotate((90, 0, 0)).translate((mx, my + (WALL + 6) / 2, Z_MIC))
    for s in (-1, 1):
        rx, ry = polar(RIN - 1.2, v3.ANG_MIC + s * 9.6)
        p += caja(2.4, 2.4, 16, rx, ry, Z_MIC - 8)
    sello = Manifold.cylinder(0.8, 3.0, 3.0, 24) - Manifold.cylinder(1.0, 1.0, 1.0, 16).translate((0, 0, -0.1))
    p += sello.rotate((-90, 0, 0)).translate((0, RIN - 0.8, Z_MIC))
    # rieles del amplificador
    for s in (-1, 1):
        rx, ry = polar(RIN - 1.2, v3.ANG_AMP + s * 12.5)
        p += caja(2.4, 2.4, 22, rx, ry, v3.Z_AMP)
    return p


def corona():
    """Anillo de nubecitas que se pega sobre la orilla de la tapa (base plana: se imprime sin soportes)."""
    z0 = Z_TOP
    out = [tubo(R_MAX, CORONA_IN, 2.0, z0)]
    for k in range(N_CORONA):
        a = k * 360.0 / N_CORONA
        x, y = polar(52.0, a)
        out.append(esfera(8.0, x, y, z0 - 1.5, 48))
        x, y = polar(53.0, a + 180.0 / N_CORONA)
        out.append(esfera(6.5, x, y, z0 - 1.5, 48))
    c = unir(out)
    c = c ^ (cil(R_MAX, 30, z0) - cil(CORONA_IN, 32, z0 - 1))
    return c


def gramos(m, pared=1.2, relleno=0.2, densidad=1.24):
    """Estimación de filamento: paredes macizas (≈ área × 1.2 mm) + 20 % del resto."""
    import trimesh
    v, t = v3.mesh_np(m)
    tm = trimesh.Trimesh(v, t, process=False)
    vol = float(tm.volume) / 1000.0
    shell = min(vol, float(tm.area) * pared / 1000.0 / 2)   # la mitad del área: cada pared se cuenta por un solo lado
    return round(densidad * (shell + relleno * max(0.0, vol - shell)), 1), round(vol, 1)


def holguras_v4(partes):
    h = v3.holguras(v3.componentes()[0])
    v, _ = v3.mesh_np(partes["cuerpo"])
    r = np.hypot(v[:, 0], v[:, 1])
    h["diametro_mm"] = round(float(2 * max(r.max(), R_MAX)), 1)
    h["burbuja_sobresale_mm"] = round(float(r.max() - R), 1)
    h["corona_a_embolos_mm"] = round(CORONA_IN - (v3.R_BOTON + 2.45), 2)
    vc, _ = v3.mesh_np(partes["corona"])
    h["altura_total_con_patas_mm"] = round(float(vc[:, 2].max()) + v3.PATAS, 1)
    h["corona_sobre_tapa_mm"] = round(float(vc[:, 2].max()) - Z_TOP, 1)
    # pared en el valle del micrófono (debe quedar en 2.4 para el puerto)
    h["pared_en_microfono_mm"] = WALL
    return h


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    partes = {"base": v3.base(), "cuerpo": cuerpo_nube(), "repisa": v3.repisa(), "tapa": v3.tapa(), "corona": corona()}
    comps, info = v3.componentes()
    choques = v3.verificar(partes, comps)
    hol = holguras_v4(partes)
    chicas = {"embolo": v3.embolo(), "pata": v3.pata()}
    filamento = {}
    for n, m in list(partes.items()) + list(chicas.items()):
        g, vol = gramos(m)
        filamento[n] = dict(gramos=g, cm3=vol)
    informe = dict(medidas=v3.MED,
                   carcasa=dict(diametro=hol["diametro_mm"], r_nucleo=R, pared=WALL, z_tapa=v3.Z_TAPA, z_repisa=v3.Z_REP, zp=v3.ZP,
                                r_repisa=v3.R_REP, z_mic=Z_MIC, z_usb=v3.Z_USB, usb=[v3.USB_W, v3.USB_H], r_boton=v3.R_BOTON,
                                ang_botones=dict(zip(v3.NOMBRE_BOTONES, v3.ANG_BOTONES)), t_base=T_BASE, t_tapa=v3.T_LID,
                                patas=v3.PATAS, piel=v3.PIEL, r_max=R_MAX, corona_in=CORONA_IN, z_top=Z_TOP,
                                burbujas=dict(r=R_BURBUJA, radios=RADIOS, filas=FILAS, n=N_FILA, saliente=SALIENTE, total=N_BURBUJAS)),
                   componentes=info, choques=choques, holguras=hol, filamento=filamento)
    with open(os.path.join(OUT, "informe_v4.json"), "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=1)
    print("holguras:", json.dumps(hol, ensure_ascii=False))
    print("filamento:", json.dumps(filamento, ensure_ascii=False))
    print("choques:", len(choques))
    for c in choques:
        print("  ", c)
    if "--rapido" not in sys.argv:
        d = os.path.join(OUT, "stl")
        os.makedirs(d, exist_ok=True)
        for n, m in partes.items():
            v3.exportar_stl(m, os.path.join(d, f"desofi_v4_{n}.stl"))
        v3.exportar_stl(chicas["embolo"], os.path.join(d, "desofi_v4_embolo_boton_x5.stl"))
        v3.exportar_stl(chicas["pata"], os.path.join(d, "desofi_v4_pata_x4.stl"))
        v3.exportar_glb(dict(partes, **chicas), os.path.join(OUT, "desofi_v4_piezas.glb"))
        v3.corte_png(partes, comps, os.path.join(OUT, "desofi_v4_cortes.png"),
                     f"DESOFÍ v4 nube · Ø{hol['diametro_mm']:.0f} × {hol['altura_total_con_patas_mm']:.0f} mm (naranja = espacio para jumpers)")
        print("listo:", OUT)
