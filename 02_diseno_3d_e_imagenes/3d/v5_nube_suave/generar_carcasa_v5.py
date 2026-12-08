"""DESOFÍ · Carcasa v5 «nube suave inclinada» (6 dic 2026)

Mismo interior que la v3 (bocina abajo, mini proto en repisa, ESP32 con USB hacia atrás). Cambia todo lo de fuera:
  · Cuerpo liso y redondo (envolvente de dos toros + un disco): sin burbujas, orillas de radio 4 y 12 mm.
  · La cara de la pantalla GC9A01 va al FRENTE, en un plano inclinado ~20° hacia arriba (mira al usuario sentado).
  · El halo WS2812 (Ø60 medido) va ARRIBA, plano, bajo una piel de 0.8 mm de la tapa; los 5 botones en flor dentro del halo.
  · La repisa se apoya en 4 postes de la base: todo se arma desde abajo (base + bocina + repisa + proto suben juntos).
  · Micrófono en el costado derecho; amplificador acostado sobre la repisa.
"""
import json, math, os, sys
import numpy as np
from manifold3d import Manifold, CrossSection
import generar_carcasa_v3 as v3

OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "salida_v5"
cil, caja, polar, tubo, unir = v3.cil, v3.caja, v3.polar, v3.tubo, v3.unir
WALL, T_BASE, TOL, PIEL = v3.WALL, v3.T_BASE, v3.TOL, v3.PIEL
P, MED = v3.P, v3.MED

# ---- forma exterior
R1, r1, Z1 = 56.0, 4.0, T_BASE + 4.0          # toro de abajo: a z = 3 mide Ø112 (empata con la base)
RM2, r2, Z2, SY2 = float(os.environ.get("RM2", 46.0)), float(os.environ.get("R2", 14.0)), float(os.environ.get("Z2", 46.0)), float(os.environ.get("SY2", 0.9))    # toro de en medio: redondea los costados (Ø120) y se achata de frente
Y2 = -60.0 + (RM2 + r2) * SY2                 # su espalda también queda en y = −60
RM3, r3 = 36.0, float(os.environ.get("R3", 16.0))                          # toro de arriba: tapa plana Ø72, orilla redonda r 12
Y3 = -60.0 + RM3 + r3                         # recorrido hacia atrás: la espalda queda en y = −60
Z_TOP = float(os.environ.get("ZTOP", 86.0))
Z3 = Z_TOP - r3
T_LID = 3.0
R_TAPA = RM3                                  # la tapa ocupa todo el plano de arriba
R_HUECO = R_TAPA - 3.0                        # repisa interior de la tapa (3 mm)
# ---- halo (medido: Ø60 exterior; interior supuesto 46, por confirmar)
HALO = dict(De=60.0, Di=46.0, H=3.3, leds=16)
# ---- pantalla
PANT_SUBE = float(os.environ.get("PSUBE", 0.0))   # corrimiento del centro de la cara (mm a lo largo del plano)
# ---- botones en flor dentro del halo
R_FLOR = 12.5
BOTONES = [("HABLAR", 0.0, 0.0), ("VOL+", R_FLOR, 45.0), ("SILENCIAR", R_FLOR, 135.0), ("VOL-", R_FLOR, 225.0), ("TOQUE", R_FLOR, 315.0)]
# ---- micrófono y amplificador
ANG_MIC, Z_MIC = 0.0, 36.0
SEG = 160


def toro(Rm, r, z=0.0, y=0.0, seg=SEG):
    return Manifold.revolve(CrossSection.circle(r, 48).translate((Rm, 0)), seg).translate((0, y, z))


def tangente(c1, ra, c2, rb):
    f = lambda k: (np.array([math.cos(k), math.sin(k)]) @ (c1 - c2)) + ra - rb
    a, b = 0.0, math.pi / 2
    for _ in range(80):
        m = (a + b) / 2
        if f(a) * f(m) <= 0: b = m
        else: a = m
    n = np.array([math.cos(a), math.sin(a)])
    return n, float(n @ c1 + ra)


C1, C3 = np.array([R1, Z1]), np.array([Y3 + RM3, Z3])
N2, D_CARA = tangente(C1, r1, C3, r3)
TILT = os.environ.get("TILT", "20")
ZC = float(os.environ.get("ZC", 48.0))        # altura del centro de la pantalla (solo con TILT)
if TILT:
    TH = math.radians(float(TILT))
else:
    TH = math.atan2(N2[1], N2[0])              # inclinación de la cara (desde la vertical)
NV = np.array([0.0, math.cos(TH), math.sin(TH)])    # normal de la cara (hacia fuera)
UV = np.array([0.0, -math.sin(TH), math.cos(TH)])   # «arriba» sobre la cara
TAB = P["L"] - P["D"] / 2
if TILT:
    def _y_sup(z):
        hull = Manifold.batch_hull([Manifold.revolve(CrossSection.circle(r1, 48).translate((R1, 0)), 160).translate((0, 0, Z1)),
                                    Manifold.revolve(CrossSection.circle(r2, 48).translate((RM2, 0)), 160).scale((1.0, SY2, 1.0)).translate((0, Y2, Z2)),
                                    Manifold.revolve(CrossSection.circle(r3, 48).translate((RM3, 0)), 160).translate((0, Y3, Z3))])
        pts = np.vstack([np.asarray(pl) for pl in hull.slice(z).to_polygons()])
        return float(pts[np.abs(pts[:, 0]) < 3, 1].max())
    C_CARA = np.array([0.0, _y_sup(ZC), ZC])
    # la cara plana debe quedar por fuera de toda la superficie que cubre (si no, la ventana queda tapada arriba)
    _h = Manifold.batch_hull([Manifold.revolve(CrossSection.circle(r1, 48).translate((R1, 0)), 160).translate((0, 0, Z1)),
                              Manifold.revolve(CrossSection.circle(r2, 48).translate((RM2, 0)), 160).scale((1.0, SY2, 1.0)).translate((0, Y2, Z2)),
                              Manifold.revolve(CrossSection.circle(r3, 48).translate((RM3, 0)), 160).translate((0, Y3, Z3))])
    _v = np.asarray(_h.to_mesh().vert_properties)[:, :3]
    _rel = _v - C_CARA
    _proy = _rel - np.outer(_rel @ NV, NV)
    _dentro = np.ones(len(_rel), bool)              # soporte global: la cara es la parte más salida hacia NV
    _sale = float(np.max(_rel[_dentro] @ NV)) if np.any(_dentro) else 0.0
    C_CARA = C_CARA + NV * max(0.0, _sale)
    LARGO_CARA = 0.0
else:
    T_ABAJO = np.array([0.0, *(C1 + r1 * N2)])     # punto de tangencia con el toro de abajo
    T_ARRIBA = np.array([0.0, *(C3 + r3 * N2)])
    LARGO_CARA = float((T_ARRIBA - T_ABAJO) @ UV)
    # centro de la pantalla: la pestaña (hacia arriba) termina 3 mm antes del toro de arriba
    S_CENTRO = LARGO_CARA - TAB - 3.0 + PANT_SUBE
    C_CARA = T_ABAJO + UV * S_CENTRO               # centro de la pantalla sobre la cara exterior
R_PAD, r_pad, SALE = 23.0, 3.0, 0.6            # disco que aplana la cara alrededor de la pantalla


def pad(rp):
    """Disco redondeado en el plano de la cara (centro C_CARA, sobresale SALE)."""
    t = Manifold.revolve(CrossSection.circle(rp, 32).translate((R_PAD, 0)), 96)
    t = t.rotate((-(90 - math.degrees(TH)), 0, 0))
    c = C_CARA + NV * (SALE - r_pad)
    return t.translate(tuple(c))


def a_cara(m, s=0.0, profundo=0.0):
    """Lleva una pieza modelada «acostada» (cara hacia +z, arriba = −y) al plano de la cara."""
    m = m.rotate((-(90 - math.degrees(TH)), 0, 0))
    c = C_CARA + UV * s - NV * profundo
    return m.translate(tuple(c))


def toro2(r):
    return toro(RM2, r, 0).scale((1.0, SY2, 1.0)).translate((0, Y2, Z2))


def exterior():
    return Manifold.batch_hull([toro(R1, r1, Z1), toro2(r2), toro(RM3, r3, Z3, Y3), pad(r_pad)]) ^ caja(300, 300, Z_TOP - T_BASE, 0, 0, T_BASE)


def interior():
    i = Manifold.batch_hull([toro(R1, r1 - WALL, Z1), toro2(r2 - WALL), toro(RM3, r3 - WALL, Z3, Y3), pad(r_pad - WALL)])
    return i + cil(v3.RIN, Z1 - T_BASE + 1, T_BASE - 1)        # boca de abajo: entra la base (r 53.6)


def r_interior(ang, z):
    """Radio de la pared interior en un ángulo y altura (corte horizontal + rayo desde el eje)."""
    global _INT
    if "_INT" not in globals():
        _INT = interior()
    polys = _INT.slice(z).to_polygons()
    a = math.radians(ang); dx, dy = math.cos(a), math.sin(a)
    best = 0.0
    for pl in polys:
        pl = np.asarray(pl); q = np.roll(pl, -1, axis=0)
        for (x1, y1), (x2, y2) in zip(pl, q):
            ex, ey = x2 - x1, y2 - y1
            den = dx * ey - dy * ex
            if abs(den) < 1e-12: continue
            tt = (x1 * ey - y1 * ex) / den
            u = (x1 * dy - y1 * dx) / den
            if tt > 0 and 0 <= u <= 1: best = max(best, tt)
    return best


MIC = dict(D=15.0, pcb=1.6, header=2.5, sello=0.8)   # INMP441 redondo (UNIT: Ø15), orificio de sonido al centro, del lado de las letras


def R_MIC():
    """Plano donde se apoya la cara del mic (lado de las letras, con el orificio): la pared del costado se inclina,
    así que se toma donde queda más adentro sobre el alto del disco, menos el empaque de 0.8 mm."""
    global _RMIC
    if "_RMIC" not in globals():
        xs = []
        for dz in (-7.5, -5.3, 0, 5.3, 7.5):
            for dy in (-7.6, -5.4, 0, 5.4, 7.6):
                da = math.degrees(math.atan2(dy, 50.0))
                xs.append(r_interior(ANG_MIC + da, Z_MIC + dz) * math.cos(math.radians(da)))
        _RMIC = min(xs) - MIC["sello"]
    return _RMIC


def a_mic(m):
    """Pieza modelada sobre el eje +x (x = 0 en la cara del mic) llevada a la pared del costado."""
    return m.translate((R_MIC(), 0, Z_MIC)).rotate((0, 0, ANG_MIC))


def cil_x(r, x0, x1, seg=48):
    return Manifold.cylinder(x1 - x0, r, r, seg).rotate((0, 90, 0)).translate((x0, 0, 0))


# ----------------------------------------------------------------------- componentes
def pantalla_local():
    """GC9A01 acostada: vidrio en z = 0 mirando a +z, módulo hacia −z, pestaña hacia −y (= arriba en la cara)."""
    pant = cil(P["D"] / 2, P["H"], -P["H"]) + caja(P["tab_w"], TAB, P["H"], 0, -TAB / 2, -P["H"])
    y_pin = -TAB + 2.0
    pines = caja(P["tab_w"] - 2, 3.0, 6.0, 0, y_pin, -P["H"] - 6.0)
    zona = caja(P["tab_w"] - 2, 6.0, MED["jumper"]["alto"], 0, y_pin, -P["H"] - 6.0 - MED["jumper"]["alto"])
    return pant, pines, zona, y_pin


def componentes():
    c, info = v3.componentes()
    for k in [k for k in c if k.startswith("boton_")] + ["pantalla", "pantalla_pines", "zona_jumpers_pantalla", "anillo", "microfono", "amplificador"]:
        c.pop(k, None); info.pop(k, None)
    # zona de jumpers de la proto: termina en la última columna de hoyos (+1.5), no en la orilla del plástico
    PB, E = MED["proto"], MED["esp32"]
    zj = v3.Z_JUMP_TOP - v3.Z_PB_TOP
    y0, y1 = v3.PB_Y0, v3.col_y(PB["columnas"]) + 1.5
    lx = E["W"] / 2
    zona_p = unir([caja(PB["W"] / 2 - lx, y1 - y0, zj, s * (lx + PB["W"] / 2) / 2, (y0 + y1) / 2, v3.Z_PB_TOP) for s in (-1, 1)])
    zona_p += caja(2 * lx, y1 - v3.ESP_Y1, zj, 0, (v3.ESP_Y1 + y1) / 2, v3.Z_PB_TOP)
    c["zona_jumpers_proto"] = zona_p
    # pantalla al frente
    pant, pines, zona, y_pin = pantalla_local()
    d = WALL + 0.2
    c["pantalla"] = a_cara(pant, profundo=d)
    c["pantalla_pines"] = a_cara(pines, profundo=d)
    c["zona_jumpers_pantalla"] = a_cara(zona, profundo=d)
    cen = C_CARA - NV * (d + P["H"] / 2)
    info["pantalla"] = dict(centro=cen.tolist(), d=P["D"], h=P["H"], d_act=P["D_act"], tab=[P["tab_w"], TAB],
                            normal=NV.tolist(), arriba=UV.tolist(), inclinacion=round(math.degrees(TH), 1),
                            cara=(C_CARA - NV * d).tolist(), y_pines=y_pin)
    # halo plano arriba, bajo la piel de la tapa
    z_an = Z_TOP - PIEL - HALO["H"] - 0.05
    c["anillo"] = tubo(HALO["De"] / 2, HALO["Di"] / 2, HALO["H"], z_an).translate((0, Y3, 0))
    info["anillo"] = dict(centro=[0, Y3, z_an + HALO["H"] / 2], de=HALO["De"], di=HALO["Di"], h=HALO["H"], leds=HALO["leds"])
    # botones en flor
    lado = MED["boton"]["lado"]
    for nom, r, ang in BOTONES:
        x, y = polar(r, ang)
        y += Y3
        c["boton_" + nom] = caja(lado, lado, MED["boton"]["H"], x, y, Z_TOP - T_LID - 6.5)
        info["boton_" + nom] = dict(centro=[x, y, Z_TOP - T_LID - 6.5 + MED["boton"]["H"] / 2], lado=lado, h=MED["boton"]["H"], ang=ang, r=r)
    # micrófono en el costado derecho (x+)
    xp = R_MIC()
    c["microfono"] = a_mic(cil_x(MIC["D"] / 2, -MIC["pcb"], 0) + caja(MIC["header"], 8.0, 12.5, -MIC["pcb"] - MIC["header"] / 2, 0, -6.25))
    c["zona_jumpers_mic"] = a_mic(caja(8.0, 8.0, 12.5, -MIC["pcb"] - MIC["header"] - 4.0, 0, -6.25))
    mx, my = polar(xp - MIC["pcb"] / 2, ANG_MIC)
    info["microfono"] = dict(centro=[mx, my, Z_MIC], d=MIC["D"], pcb=MIC["pcb"], header=MIC["header"], tam=[MIC["pcb"], MIC["D"], MIC["D"]],
                             ang=ANG_MIC, r_cara=xp, r_pared=r_interior(ANG_MIC, Z_MIC))
    # amplificador acostado sobre la repisa, a la izquierda (x−)
    a = MED["amp"]
    ax_, ay_ = -(MED["proto"]["W"] / 2 + 3.2 + a["W"] / 2), 4.0
    c["amplificador"] = caja(a["W"], a["L"], a["H"] + a["bornera"], ax_, ay_, v3.Z_PB)
    info["amplificador"] = dict(centro=[ax_, ay_, v3.Z_PB + (a["H"] + a["bornera"]) / 2], tam=[a["W"], a["L"], a["H"] + a["bornera"]])
    return c, info


# ----------------------------------------------------------------------- piezas
def cuerpo():
    ext = exterior()
    p = ext - interior()
    feats = []
    # ventana de la pantalla con bisel hacia fuera + postes que abrazan el módulo (pestaña arriba, 270° local)
    ventana = cil(P["D_act"] / 2 + 0.3, WALL + 2, -WALL - 1, r2=P["D_act"] / 2 + 0.3).translate((0, 0, 0))
    bisel = cil(P["D_act"] / 2 + 0.3, 1.6, -1.2, r2=P["D_act"] / 2 + 2.2)
    huecos = [a_cara(ventana), a_cara(bisel.translate((0, 0, SALE)))]
    d = WALL + 0.2
    for ang in (90, 210, 330):
        x, y = polar(P["D"] / 2 + 1.6, ang)
        poste = cil(1.6, P["H"] + 1.0 + d, -(P["H"] + d + 1.0), x, y, seg=24) - cil(P["D"] / 2 + 0.3, P["H"] + 0.02, -P["H"] - 0.01)
        feats.append(a_cara(poste, profundo=d))
    # repisa interior de la tapa (chaflán de 45° debajo)
    zr = Z_TOP - T_LID
    aro = (cil(70, 2.0, zr - 2.0) - cil(R_HUECO, 2.2, zr - 2.1)).translate((0, Y3, 0))
    cono = (cil(70, 6.0, zr - 8.0) - cil(R_HUECO + 6.0, 6.02, zr - 8.01, r2=R_HUECO)).translate((0, Y3, 0))
    feats += [aro, cono]
    # USB: la pared se mete hasta r = 53.6 (como la v3) en un parche, con nicho exterior a r = 56 + ranura
    ux, uy = 0.0, -60.0
    parche = caja(v3.USB_W + 14, 8.0, v3.USB_H + 14, 0, (-53.6 - 61.6) / 2, v3.Z_USB - (v3.USB_H + 14) / 2) - cil(v3.RIN, 200, -50)
    feats.append(parche)
    nicho = caja(v3.USB_W + 8, 12, v3.USB_H + 8, ux, uy, v3.Z_USB - (v3.USB_H + 8) / 2) - cil(v3.R, 200, -50)
    huecos += [nicho, caja(v3.USB_W, 16, v3.USB_H, ux, uy, v3.Z_USB - v3.USB_H / 2)]
    # micrófono INMP441 redondo: copa Ø15.6 que lo abraza, empaque con el puerto Ø2 al centro y 2 uñas de retención
    rc = r_interior(ANG_MIC, Z_MIC)
    xp = R_MIC()
    lejos = rc + WALL + 1.0 - xp                        # hasta dentro de la pared (luego se recorta con el exterior)
    copa = cil_x(MIC["D"] / 2 + 2.0, -MIC["pcb"] - 0.8, lejos) - cil_x(MIC["D"] / 2 + 0.3, -MIC["pcb"] - 1.0, 0.0)
    empaque = cil_x(3.5, 0.0, lejos) - cil_x(1.0, -0.5, lejos + 0.5, 24)
    unas = unir([caja(0.9, 4.0, 0.7, -MIC["pcb"] - 0.45, 0, s * (MIC["D"] / 2 + 0.3) - (0.7 if s > 0 else 0)) for s in (-1, 1)])
    feats.append(a_mic(copa + empaque + unas))
    huecos.append(a_mic(cil_x(1.0, -0.5, lejos + 6, 24)))           # puerto de sonido Ø2
    # 20 «circulitos» de sonido en la orilla de abajo (la bocina suena hacia la base)
    for k in range(20):
        ang = 9.0 + k * 18.0
        h = Manifold.cylinder(14, 1.7, 1.7, 24).rotate((0, 90, 0)).translate((50, 0, T_BASE + 4.5))
        huecos.append(h.rotate((0, 0, ang)))
    # hueco de la tapa
    huecos.append(cil(R_TAPA + 0.2, T_LID + 0.01, Z_TOP - T_LID, 0, Y3))
    huecos.append(cil(R_HUECO, 20, Z_TOP - T_LID - 12, 0, Y3))
    p = (p + (unir(feats) ^ ext)) - unir(huecos)
    return p


def base():
    p = v3.base()
    # 4 postes que sostienen la repisa (libran la bocina 70 × 31)
    for x, y in POSTES:
        p += cil(3.0, v3.Z_REP - T_BASE, T_BASE, x, y, seg=32) + cil(1.4, 2.5, v3.Z_REP, x, y, seg=24)
    return p


POSTES = [(-42.0, -22.0), (42.0, -22.0), (-42.0, 22.0), (42.0, 22.0)]


def repisa():
    p = v3.repisa()
    for x, y in POSTES:
        p -= cil(1.6, v3.T_REP + 1, v3.Z_REP - 0.5, x, y, seg=24)
    return p


def tapa():
    zt = Z_TOP - T_LID
    p = cil(R_TAPA - TOL, T_LID, zt, 0, Y3)
    p += tubo(R_HUECO - TOL, R_HUECO - TOL - 1.6, 3.0, zt - 3.0).translate((0, Y3, 0))
    p -= tubo(HALO["De"] / 2 + 0.4, HALO["Di"] / 2 - 0.4, T_LID - PIEL, zt - 0.01).translate((0, Y3, 0))
    lado = MED["boton"]["lado"]
    for nom, r, ang in BOTONES:
        x, y = polar(r, ang)
        y += Y3
        p -= cil(2.7, T_LID + 1, zt - 0.5, x, y, seg=32)
        marco = caja(lado + 3.2, lado + 3.2, 6.5, x, y, zt - 6.5) - caja(lado + 0.4, lado + 0.4, 6.7, x, y, zt - 6.6)
        marco -= caja(lado + 6, 3.0, 4.0, x, y, zt - 6.6)                 # ventana para los cables soldados
        p += marco
    # marquita al frente para orientar la tapa
    p -= caja(1.2, 4, 0.6, 0, Y3 + R_TAPA - 4, Z_TOP - 0.5)
    return p


def embolo():
    return cil(2.45, T_LID + 1.5, 0, seg=32) + cil(3.6, 1.0, 0, seg=32)


def mallas_json(piezas, ruta):
    import base64, trimesh
    out = {}
    for n, m in piezas.items():
        v, f = v3.mesh_np(m)
        tm = trimesh.Trimesh(v, f, process=True); tm.merge_vertices()
        vv = np.round(np.asarray(tm.vertices), 3).astype("<f4"); ff = np.asarray(tm.faces)
        b = 16 if len(vv) < 65536 else 32
        out[n] = {"v": base64.b64encode(vv.tobytes()).decode(), "i": base64.b64encode(ff.astype("<u2" if b == 16 else "<u4").tobytes()).decode(), "b": b}
    json.dump({"formato": "desofi-mallas-1", "unidades": "mm, z arriba", "piezas": out}, open(ruta, "w"), separators=(",", ":"))


def holguras(partes, comps, info):
    h = v3.holguras(comps)
    for k in ("jumpers_pantalla_sobre_esp32_mm", "pantalla_sobre_jumpers_proto_mm", "altura_total_con_patas_mm", "diametro_mm"):
        h.pop(k, None)
    v, _ = v3.mesh_np(partes["cuerpo"])
    h["ancho_mm"] = round(float(v[:, 0].max() - v[:, 0].min()), 1)
    h["fondo_mm"] = round(float(v[:, 1].max() - v[:, 1].min()), 1)
    h["altura_total_con_patas_mm"] = round(Z_TOP + v3.PATAS, 1)
    h["inclinacion_cara_grados"] = round(math.degrees(TH), 1)
    zj = v3.mesh_np(comps["zona_jumpers_pantalla"])[0]
    h["jumpers_pantalla_sobre_jumpers_proto_mm"] = round(float(zj[:, 2].min()) - v3.Z_JUMP_TOP, 1)
    vp = v3.mesh_np(comps["pantalla"])[0]
    h["pantalla_a_zona_jumpers_proto_mm"] = round(float(np.min(vp[vp[:, 2] < v3.Z_JUMP_TOP, 1])) - (v3.col_y(MED["proto"]["columnas"]) + 1.5), 1) if np.any(vp[:, 2] < v3.Z_JUMP_TOP) else None
    lado = MED["boton"]["lado"]
    h["halo_a_marcos_botones_mm"] = round(HALO["Di"] / 2 - 0.4 - (R_FLOR + (lado + 3.2) / 2 * math.sqrt(2)), 1)
    h["pared_en_microfono_mm"] = round(info["microfono"]["r_pared"] - info["microfono"]["r_cara"] + WALL, 1)
    h["pared_mm"] = WALL
    PB = MED["proto"]
    esq = [(s * PB["W"] / 2, y) for s in (-1, 1) for y in (v3.PB_Y0, v3.PB_Y1)]
    h["esquina_proto_a_pared_mm"] = round(min(r_interior(math.degrees(math.atan2(y, x)), z) - math.hypot(x, y)
                                              for x, y in esq for z in (v3.Z_PB, v3.Z_PB_TOP)), 1)
    return h


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import generar_carcasa_v4 as v4
    print("inclinación cara:", round(math.degrees(TH), 1), "largo cara:", round(LARGO_CARA, 1), "centro:", C_CARA.round(1))
    os.makedirs(OUT, exist_ok=True)
    partes = {"base": base(), "cuerpo": cuerpo(), "repisa": repisa(), "tapa": tapa()}
    chicas = {"embolo": embolo(), "pata": v3.pata()}
    comps, info = componentes()
    choques = []
    nombres = list(comps)
    for i, a in enumerate(nombres):
        for b in nombres[i + 1:]:
            if {a, b} in v3.PADRES: continue
            vol = v3.volumen(comps[a] ^ comps[b])
            if vol > 0.5: choques.append(dict(tipo="componentes", a=a, b=b, mm3=round(vol, 1)))
        for pn, pm in partes.items():
            vol = v3.volumen(comps[a] ^ pm)
            if vol > 0.5: choques.append(dict(tipo="pieza", a=a, b=pn, mm3=round(vol, 1)))
    hol = holguras(partes, comps, info)
    info["zonas"]["proto_y1"] = v3.col_y(MED["proto"]["columnas"]) + 1.5
    filamento = {}
    for n, m in list(partes.items()) + list(chicas.items()):
        g, vol = v4.gramos(m)
        filamento[n] = dict(gramos=g, cm3=vol)
    med = dict(v3.MED); med["anillo"] = HALO
    informe = dict(medidas=med,
                   carcasa=dict(pared=WALL, z_top=Z_TOP, t_tapa=T_LID, y_tapa=Y3, r_tapa=R_TAPA, z_repisa=v3.Z_REP, r_repisa=v3.R_REP,
                                z_mic=Z_MIC, ang_mic=ANG_MIC, z_usb=v3.Z_USB, usb=[v3.USB_W, v3.USB_H], t_base=T_BASE, patas=v3.PATAS, piel=PIEL,
                                botones=[dict(nombre=n, r=r, ang=a) for n, r, a in BOTONES], postes=POSTES,
                                inclinacion=round(math.degrees(TH), 1), forma=dict(R1=R1, r1=r1, RM3=RM3, r3=r3, Y3=Y3)),
                   componentes=info, choques=choques, holguras=hol, filamento=filamento)
    with open(os.path.join(OUT, "informe_v5.json"), "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=1, default=float)
    print("holguras:", json.dumps(hol, ensure_ascii=False, default=float))
    print("filamento:", json.dumps(filamento, ensure_ascii=False))
    print("choques:", len(choques))
    for c in choques: print("  ", c)
    if "--rapido" not in sys.argv:
        d = os.path.join(OUT, "stl"); os.makedirs(d, exist_ok=True)
        for n, m in partes.items():
            v3.exportar_stl(m, os.path.join(d, f"desofi_v5_{n}.stl"))
        v3.exportar_stl(chicas["embolo"], os.path.join(d, "desofi_v5_embolo_boton_x5.stl"))
        v3.exportar_stl(chicas["pata"], os.path.join(d, "desofi_v5_pata_x4.stl"))
        mallas_json(dict(partes, **chicas), os.path.join(OUT, "desofi_v5_piezas.json"))
        try:
            v3.corte_png(partes, comps, os.path.join(OUT, "desofi_v5_cortes.png"),
                         f"DESOFÍ v5 · {hol['ancho_mm']:.0f} × {hol['fondo_mm']:.0f} × {hol['altura_total_con_patas_mm']:.0f} mm · cara a {hol['inclinacion_cara_grados']:.0f}°")
        except Exception as e:
            print("corte_png:", e)
        print("listo:", OUT)
