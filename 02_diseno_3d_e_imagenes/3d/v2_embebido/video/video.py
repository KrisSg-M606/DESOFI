"""DESOFÍ · Video: cómo embeber el circuito (soldadura, opción A, opción B y montaje en la carcasa).

Dibuja cada cuadro con Pillow (a 2x y reducido, para bordes suaves) usando la geometría real del
modelo 3D (geo.pkl), y codifica una escena por archivo con ffmpeg. Uso:
  python video.py frames            → guarda cuadros clave en cuadros/ para revisarlos
  python video.py render [escena…]  → escenas/*.mp4 y DESOFI_embeber.mp4
"""
import math
import os
import pickle
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SS = 1280, 720, 30, 2
GEO = pickle.load(open(os.path.join(os.path.dirname(__file__), "geo.pkl"), "rb"))
K = GEO["const"]

BG = (244, 241, 234)
INK = (29, 36, 51)
SUAVE = (110, 116, 128)
BEIGE = (216, 208, 191)
BEIGE_OSC = (120, 108, 88)
AZUL = (31, 58, 147)
AMBAR = (224, 168, 0)
NARANJA = (239, 108, 0)
VERDE = (46, 125, 50)
ROJO = (198, 40, 40)
COBRE = (196, 120, 60)
ESTANO = (190, 196, 204)

F = "/usr/share/fonts/opentype/inter/"
_fuentes = {}


def fuente(tam, peso="Regular"):
    k = (tam, peso)
    if k not in _fuentes:
        _fuentes[k] = ImageFont.truetype(F + f"Inter-{peso}.otf", int(tam * SS))
    return _fuentes[k]


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


COL = {k: hexrgb(v) for k, v in K["COLORES"].items()}
COL.update({"boton": NARANJA})


# ----------------------------------------------------------------------- utilidades
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def suave(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def tramo(t, t0, t1):
    return suave((t - t0) / (t1 - t0)) if t1 > t0 else float(t >= t0)


def mezcla(c1, c2, a):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * a)) for i in range(3))


class Lienzo:
    def __init__(self):
        self.im = Image.new("RGB", (W * SS, H * SS), BG)
        self.d = ImageDraw.Draw(self.im)

    # coordenadas en px de salida (1280x720)
    def poly(self, pts, fill=None, outline=None, width=1.0):
        p = [(x * SS, y * SS) for x, y in pts]
        if len(p) >= 3:
            self.d.polygon(p, fill=fill, outline=outline, width=max(1, int(width * SS)) if outline else 0)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1.0, r=0):
        b = [x0 * SS, y0 * SS, x1 * SS, y1 * SS]
        if r:
            self.d.rounded_rectangle(b, radius=r * SS, fill=fill, outline=outline, width=int(width * SS) if outline else 0)
        else:
            self.d.rectangle(b, fill=fill, outline=outline, width=int(width * SS) if outline else 0)

    def circ(self, x, y, r, fill=None, outline=None, width=1.0):
        self.d.ellipse([(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS], fill=fill, outline=outline,
                       width=int(width * SS) if outline else 0)

    def linea(self, pts, fill=INK, width=1.0):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=max(1, int(width * SS)), joint="curve")

    def texto(self, x, y, s, tam=18, color=INK, peso="Regular", anchor="la"):
        self.d.text((x * SS, y * SS), s, font=fuente(tam, peso), fill=color, anchor=anchor)

    def ancho(self, s, tam, peso="Regular"):
        return self.d.textlength(s, font=fuente(tam, peso)) / SS

    def final(self, fundido=0.0):
        im = self.im.resize((W, H), Image.LANCZOS)
        if fundido > 0:
            im = Image.blend(im, Image.new("RGB", (W, H), BG), fundido)
        return im


def bezier(p0, p1, p2, p3, n=24):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3 * np.array(p0) + 3 * (1 - t) ** 2 * t * np.array(p1) + 3 * (1 - t) * t ** 2 * np.array(p2)
            + t ** 3 * np.array(p3)).tolist()


def encabezado(c, titulo, etiqueta=None, color=AZUL):
    c.texto(48, 34, titulo, 30, INK, "SemiBold")
    if etiqueta:
        w = c.ancho(etiqueta, 14, "SemiBold") + 20
        c.rect(48, 78, 48 + w, 102, fill=color, r=12)
        c.texto(58, 83, etiqueta, 14, (255, 255, 255), "SemiBold")


def subtitulo(c, texto, paso=None, a=1.0):
    if a <= 0:
        return
    c.rect(0, H - 74, W, H, fill=mezcla(BG, INK, a))
    x = 48
    if paso:
        c.texto(x, H - 50, paso, 17, mezcla(INK, AMBAR, a), "Bold")
        x += c.ancho(paso, 17, "Bold") + 16
    c.texto(x, H - 50, texto, 19, mezcla(INK, (255, 255, 255), a), "Medium")


def subtitulos(c, t, lista):
    """lista de (t0, t1, paso, texto): muestra el que corresponde, con fundido corto."""
    for t0, t1, paso, txt in lista:
        if t0 <= t < t1:
            a = min(1.0, (t - t0) / 0.25, (t1 - t) / 0.25)
            subtitulo(c, txt, paso, clamp(a))
            return


# ----------------------------------------------------------------------- vistas del modelo
class Vista:
    """Corte lateral: x de pantalla = −y (frente a la izquierda), y de pantalla = −z."""

    def __init__(self, cx, base_y, s):
        self.cx, self.by, self.s = cx, base_y, s

    def p(self, y, z):
        return self.cx - y * self.s, self.by - z * self.s

    def polys(self, c, polys, fill, outline=None, dz=0.0, a=1.0):
        if a <= 0:
            return
        f = mezcla(BG, fill, a)
        o = mezcla(BG, outline, a) if outline else None
        for pp in polys:
            c.poly([self.p(y, z + dz) for y, z in pp], fill=f, outline=o, width=1)


class Planta:
    """Vista superior: frente (y+) arriba."""

    def __init__(self, cx, cy, s):
        self.cx, self.cy, self.s = cx, cy, s

    def p(self, x, y):
        return self.cx + x * self.s, self.cy - y * self.s

    def poly(self, c, pts, fill, outline=None, a=1.0, esc=1.0, dy=0.0):
        if a <= 0:
            return
        pts = np.asarray(pts)
        cen = pts.mean(axis=0)
        pts = cen + (pts - cen) * esc
        c.poly([self.p(x, y + dy) for x, y in pts], fill=mezcla(BG, fill, a),
               outline=mezcla(BG, outline, a) if outline else None, width=1)


# ----------------------------------------------------------------------- escenas
def esc_titulo(c, t, dur):
    a = tramo(t, 0.2, 1.2)
    c.texto(W / 2, 250, "DESOFÍ", 64, mezcla(BG, AZUL, a), "Bold", "mm")
    c.texto(W / 2, 330, "Cómo embeber el circuito en la carcasa", 34, mezcla(BG, INK, a), "SemiBold", "mm")
    b = tramo(t, 1.0, 2.0)
    c.texto(W / 2, 395, "Soldadura · Opción A: cableado directo · Opción B: placa perforada · Montaje", 20,
            mezcla(BG, SUAVE, b), "Regular", "mm")
    # anillo y pantalla decorativos
    r = 46
    for k in range(16):
        ang = 2 * math.pi * k / 16 + t * 0.6
        x, y = W / 2 + 120 * math.cos(ang) * 0 + (r + 4) * math.cos(ang), 520 + (r + 4) * math.sin(ang)
        c.circ(x, y, 4, fill=mezcla(BG, AMBAR, b * (0.5 + 0.5 * math.sin(ang * 2 + t * 3))))
    c.circ(W / 2, 520, r - 6, fill=mezcla(BG, AZUL, b))
    for sx in (-1, 1):
        c.rect(W / 2 + sx * 14 - 6, 506, W / 2 + sx * 14 + 6, 534, fill=mezcla(BG, (180, 205, 255), b), r=6)


def icono_herr(c, k, x, y, a):
    g = lambda col: mezcla(BG, col, a)
    if k == 0:   # cautín
        c.rect(x - 70, y - 8, x + 10, y + 8, fill=g((60, 60, 60)), r=8)
        c.rect(x + 10, y - 5, x + 50, y + 5, fill=g((150, 150, 150)))
        c.poly([(x + 50, y - 5), (x + 72, y), (x + 50, y + 5)], fill=g((120, 120, 120)))
        c.linea([(x - 70, y), (x - 100, y + 20)], fill=g((30, 30, 30)), width=3)
    elif k == 1:  # estaño
        c.circ(x, y, 30, fill=g(ESTANO), outline=g((140, 146, 156)), width=2)
        c.circ(x, y, 10, fill=g(BG))
        c.linea(bezier((x + 28, y + 8), (x + 50, y + 20), (x + 60, y - 10), (x + 80, y - 20)), fill=g(ESTANO), width=3)
    elif k == 2:  # cable silicón 26 AWG
        for i, col in enumerate([ROJO, (30, 30, 30), AMBAR, VERDE, AZUL, (255, 255, 255)]):
            c.linea(bezier((x - 70, y - 20 + i * 8), (x - 20, y - 40 + i * 8), (x + 20, y + i * 8), (x + 70, y - 20 + i * 8)),
                    fill=g(col), width=3)
    elif k == 3:  # dúplex 22 AWG
        c.linea(bezier((x - 70, y - 4), (x - 20, y - 30), (x + 20, y + 20), (x + 70, y - 4)), fill=g(ROJO), width=6)
        c.linea(bezier((x - 70, y + 6), (x - 20, y - 20), (x + 20, y + 30), (x + 70, y + 6)), fill=g((30, 30, 30)), width=6)
    elif k == 4:  # termorretráctil
        for i, col in enumerate([(30, 30, 30), ROJO, AZUL]):
            c.rect(x - 60 + i * 42, y - 9, x - 26 + i * 42, y + 9, fill=g(col), r=5)
    elif k == 5:  # carcasas Dupont
        for i in range(4):
            c.rect(x - 52 + i * 26, y - 16, x - 30 + i * 26, y + 16, fill=g((30, 30, 30)), r=2)
            c.rect(x - 45 + i * 26, y - 6, x - 37 + i * 26, y + 6, fill=g((90, 90, 90)))
    elif k == 6:  # silicón caliente
        c.rect(x - 60, y - 10, x + 30, y + 10, fill=g((235, 235, 225)), outline=g((180, 180, 170)), width=2, r=6)
        c.poly([(x + 30, y - 6), (x + 60, y), (x + 30, y + 6)], fill=g((235, 235, 225)))
    elif k == 7:  # multímetro
        c.rect(x - 32, y - 40, x + 32, y + 40, fill=g((250, 200, 40)), r=8)
        c.rect(x - 22, y - 30, x + 22, y - 8, fill=g((210, 230, 200)))
        c.texto(x, y - 19, "5.02", 13, g(INK), "SemiBold", "mm")
        c.circ(x, y + 18, 13, fill=g((60, 60, 60)))


def esc_herramientas(c, t, dur):
    encabezado(c, "Material y herramientas", "Antes de empezar")
    items = ["Cautín 30–60 W, punta fina", "Estaño 0.8 mm con flux", "Cable de silicón 26 AWG (señales)",
             "Dúplex 22 AWG rojo/negro (5 V y GND)", "Termorretráctil", "Carcasas Dupont hembra",
             "Silicón caliente", "Multímetro"]
    for k, txt in enumerate(items):
        a = tramo(t, 0.3 + k * 0.45, 0.8 + k * 0.45)
        col, fila = k % 4, k // 4
        x, y = 190 + col * 300, 230 + fila * 230
        c.rect(x - 130, y - 85, x + 130, y + 95, fill=mezcla(BG, (255, 255, 255), a), outline=mezcla(BG, (225, 220, 210), a), r=14)
        icono_herr(c, k, x, y - 15, a)
        c.texto(x, y + 62, txt, 15, mezcla(BG, INK, a), "Medium", "mm")
    subtitulos(c, t, [(0.3, dur, None, "Todo lo que hace falta para las dos opciones.")])


def esc_soldadura(c, t, dur):
    pasos = [(0, 3.2, "1 ·", "Pela 3 mm del cable y estaña la punta."),
             (3.2, 6.4, "2 ·", "Apoya el cautín en el pad y en el cable a la vez, 2–3 segundos."),
             (6.4, 9.6, "3 ·", "Acerca el estaño a la unión, no a la punta del cautín."),
             (9.6, 12.0, "4 ·", "Retira primero el estaño y después el cautín. No muevas el cable 3 s."),
             (12.0, dur, "5 ·", "Revisa: bien = volcán brillante · falso = bola opaca que no moja el pad.")]
    if t < 12.0:
        cx, cy = 560, 360
        # placa y pad
        c.rect(cx - 260, cy + 20, cx + 260, cy + 120, fill=(38, 110, 70), r=6)
        c.circ(cx, cy + 20, 34, fill=(214, 170, 60))
        c.circ(cx, cy + 20, 12, fill=(28, 70, 46))
        # cable
        estan = tramo(t, 0.8, 2.6)
        c.rect(cx + 40, cy - 14, cx + 330, cy + 6, fill=AMBAR, r=8)
        c.rect(cx - 4, cy - 8, cx + 44, cy + 1, fill=mezcla(COBRE, ESTANO, estan), r=4)
        # gota de estaño
        g = tramo(t, 7.2, 9.4)
        if g > 0:
            brillo = tramo(t, 9.8, 11.0)
            ancho, alto = 38 * g + 8, 26 * g
            c.poly([(cx - ancho, cy + 20), (cx - 10, cy + 20 - alto), (cx + 10, cy + 20 - alto), (cx + ancho, cy + 20)],
                   fill=mezcla((170, 175, 182), (215, 220, 228), brillo))
            if brillo > 0:
                c.linea([(cx - 18, cy + 12), (cx - 6, cy + 20 - alto + 4)], fill=mezcla((215, 220, 228), (255, 255, 255), brillo), width=3)
        # cautín: punta en (ox, oy), cuerpo hacia arriba a la izquierda
        entra = tramo(t, 3.4, 4.6) * (1 - tramo(t, 10.6, 11.6))
        ox, oy = cx - 6 - 700 * (1 - entra), cy + 8 - 430 * (1 - entra)
        d = np.array([-0.86, -0.51]); nrm = np.array([0.51, -0.86])
        tip = np.array([ox, oy])
        def seg(l0, l1, w0, w1, col):
            a0, a1 = tip + d * l0, tip + d * l1
            c.poly([tuple(a0 + nrm * w0), tuple(a1 + nrm * w1), tuple(a1 - nrm * w1), tuple(a0 - nrm * w0)], fill=col)
        if entra > 0.01:
            seg(0, 30, 1.5, 6, (110, 110, 110))
            seg(30, 170, 6, 7, (150, 150, 150))
            seg(170, 320, 13, 13, (60, 60, 60))
        if 4.6 < t < 10.6:
            pul = 0.5 + 0.5 * math.sin(t * 6)
            c.circ(cx + 6, cy + 10, 52 + 6 * pul, outline=mezcla(BG, (255, 140, 40), 0.5 + 0.3 * pul), width=3)
            c.texto(cx + 60, cy - 70, "calienta 2–3 s", 18, (200, 90, 20), "SemiBold")
        # hilo de estaño
        e = tramo(t, 6.6, 7.6) * (1 - tramo(t, 9.6, 10.4))
        if e > 0.01:
            sx, sy = cx + 20 + 300 * (1 - e), cy - 10 - 200 * (1 - e)
            c.linea(bezier((sx + 260, sy - 150), (sx + 160, sy - 40), (sx + 80, sy - 20), (sx, sy)), fill=(160, 166, 176), width=6)
    else:
        u = tramo(t, 12.0, 12.8)
        for i, (cx, ok) in enumerate([(380, True), (900, False)]):
            cy = 380
            c.rect(cx - 200, cy + 20, cx + 200, cy + 110, fill=mezcla(BG, (38, 110, 70), u), r=6)
            c.circ(cx, cy + 20, 34, fill=mezcla(BG, (214, 170, 60), u))
            c.rect(cx - 4, cy - 60, cx + 4, cy + 22, fill=mezcla(BG, COBRE, u))
            if ok:
                c.poly([(cx - 40, cy + 20), (cx - 8, cy - 26), (cx + 8, cy - 26), (cx + 40, cy + 20)], fill=mezcla(BG, (210, 216, 224), u))
                c.linea([(cx - 22, cy + 12), (cx - 8, cy - 18)], fill=mezcla(BG, (255, 255, 255), u), width=3)
                c.texto(cx, cy - 120, "BIEN", 26, mezcla(BG, VERDE, u), "Bold", "mm")
                c.texto(cx, cy + 150, "moja el pad y el pin · cónico y brillante", 17, mezcla(BG, INK, u), "Medium", "mm")
            else:
                c.circ(cx, cy - 22, 30, fill=mezcla(BG, (150, 150, 150), u))
                c.rect(cx - 36, cy + 8, cx + 36, cy + 20, fill=mezcla(BG, (214, 170, 60), u))
                c.texto(cx, cy - 120, "FALSO (soldadura fría)", 26, mezcla(BG, ROJO, u), "Bold", "mm")
                c.texto(cx, cy + 150, "bola opaca sobre el pad · así estaba el pin SD del amplificador", 17,
                        mezcla(BG, INK, u), "Medium", "mm")
    encabezado(c, "Cómo hacer una buena soldadura", "Técnica")
    subtitulos(c, t, pasos)


def tarjeta_mazo(c, x, y, nombre, cols, etiquetas, nota, a, prog, extra=None):
    if a <= 0:
        return
    c.rect(x, y, x + 560, y + 152, fill=mezcla(BG, (255, 255, 255), a), outline=mezcla(BG, (225, 220, 210), a), r=12)
    c.texto(x + 16, y + 12, nombre, 17, mezcla(BG, INK, a), "SemiBold")
    c.texto(x + 16, y + 128, nota, 13, mezcla(BG, SUAVE, a), "Regular")
    mx, my = x + 20, y + 42
    HM = 80
    c.rect(mx, my, mx + 70, my + HM, fill=mezcla(BG, (40, 90, 160), a), r=4)
    n = len(cols)
    paso = HM / max(n, 1)
    xc = x + 420
    for i, col in enumerate(cols):
        yy = my + paso * (i + 0.5)
        x1 = mx + 70 + (xc - mx - 70) * prog
        c.linea([(mx + 70, yy), (x1, yy)], fill=mezcla(BG, col, a), width=3)
        if prog > 0.98:
            c.texto(xc + 40, yy, etiquetas[i], 11, mezcla(BG, INK, a), "Medium", "lm")
    if prog > 0.98:
        c.rect(xc, my - 4, xc + 30, my + HM + 4, fill=mezcla(BG, (30, 30, 30), a), r=3)
    if extra:
        extra(c, x, y, a, prog)


def esc_mazos(c, t, dur):
    encabezado(c, "Opción A · preparar los mazos de cables", "Opción A", AZUL)
    Rj, Ng, Am, Ve, Az, Bl, Mo = ROJO, (30, 30, 30), AMBAR, VERDE, AZUL, (230, 230, 230), (123, 31, 162)

    def anillo_extra(c, x, y, a, prog):
        if prog > 0.6:
            # 3 hilos: 5V en y+55, GND en y+82, DI en y+108 (HM = 80, paso 26.7)
            c.rect(x + 210, y + 49, x + 240, y + 61, fill=mezcla(BG, (40, 40, 40), a))
            c.rect(x + 233, y + 49, x + 237, y + 61, fill=mezcla(BG, (200, 200, 200), a))
            c.texto(x + 225, y + 38, "diodo 1N4007", 11, mezcla(BG, INK, a), "Medium", "mm")
            c.rect(x + 300, y + 103, x + 334, y + 113, fill=mezcla(BG, (220, 190, 140), a), r=4)
            c.texto(x + 317, y + 124, "330 Ω", 11, mezcla(BG, INK, a), "Medium", "mm")
            c.rect(x + 104, y + 40, x + 124, y + 70, fill=mezcla(BG, (69, 90, 100), a), r=6)
            c.texto(x + 114, y + 32, "1000 µF", 11, mezcla(BG, INK, a), "Medium", "mm")

    tarjetas = [
        ("Pantalla · 7 hilos · 15 cm", [Rj, Ng, Am, Ve, Az, Bl, Mo], ["3V3", "GND", "SDA·11", "SCL·12", "CS·10", "DC·9", "RST·14"],
         "26 AWG · largo para poder abrir la tapa", None),
        ("Micrófono · 6 hilos · 12 cm", [Rj, Ng, Ng, Am, Ve, Az], ["3V3", "GND", "L/R→GND", "SCK·4", "WS·5", "SD·6"],
         "26 AWG · lejos de los cables de la bocina", None),
        ("Amplificador · 6 hilos · 12 cm", [Rj, Ng, Am, Ve, Az, Bl], ["VIN·5V", "GND", "DIN·7", "BCLK·15", "LRC·16", "SD·8"],
         "22 AWG en VIN/GND · revisar bien la soldadura de SD", None),
        ("Anillo · 3 hilos · 15 cm", [Rj, Ng, Ve], ["5V", "GND", "DI·18"],
         "diodo en 5V · 330 Ω en DI · capacitor en los pads", anillo_extra),
        ("Botones · 5 señales + GND en cadena", [Am, Ve, Az, Bl, Mo, Ng], ["HABLAR·1", "SILENC.·2", "VOL−·40", "VOL+·39", "TOQUE·13", "GND"],
         "pata diagonal de cada botón al GND común", None),
    ]
    for k, (nom, cols, et, nota, extra) in enumerate(tarjetas):
        t0 = 0.4 + k * 2.2
        a = tramo(t, t0, t0 + 0.5)
        prog = tramo(t, t0 + 0.3, t0 + 1.6)
        x = 48 + (k % 2) * 600
        y = 118 + (k // 2) * 170
        tarjeta_mazo(c, x, y, nom, cols, et, nota, a, prog, extra)
    subtitulos(c, t, [(0.4, 11.2, None, "Suelda los cables a cada módulo y agrúpalos en su conector."),
                      (11.2, dur, None, "Termorretráctil en cada unión y una etiqueta en cada conector.")])


def esc_esp32(c, t, dur):
    encabezado(c, "Opción A · conectar a la ESP32", "Opción A", AZUL)
    x0, y0, w, h = 190, 250, 900, 260
    c.rect(x0, y0, x0 + w, y0 + h, fill=(20, 60, 150), r=10)
    c.rect(x0 + 10, y0 + 60, x0 + 200, y0 + 200, fill=(170, 175, 185), r=4)  # módulo
    c.texto(x0 + 105, y0 + 130, "antena", 13, (60, 60, 60), "Medium", "mm")
    c.rect(x0 + w - 40, y0 + 80, x0 + w + 6, y0 + 120, fill=(190, 190, 190), r=4)
    c.rect(x0 + w - 40, y0 + 150, x0 + w + 6, y0 + 190, fill=(190, 190, 190), r=4)
    c.texto(x0 + w + 16, y0 + 100, "USB nativo", 12, SUAVE, "Medium", "lm")
    paso = (w - 60) / 21
    px = lambda n: x0 + 30 + (n - 1) * paso
    for n in range(1, 23):
        for yy in (y0 + 18, y0 + h - 18):
            c.circ(px(n), yy, 6, fill=(214, 170, 60))
    c.texto(x0 - 12, y0 + 18, "J1", 14, INK, "SemiBold", "rm")
    c.texto(x0 - 12, y0 + h - 18, "J3", 14, INK, "SemiBold", "rm")
    grupos = [  # (fila, pin inicial, n, color, etiqueta)
        ("J1", 15, 4, AZUL, "pantalla 9·10·11·12"), ("J1", 20, 1, AZUL, "RST"), ("J1", 2, 1, AZUL, "3V3"),
        ("J1", 4, 3, VERDE, "mic 4·5·6"), ("J1", 1, 1, VERDE, "3V3"), ("J3", 21, 2, VERDE, "GND mic"),
        ("J1", 7, 3, (123, 31, 162), "amp 7·15·16"), ("J1", 12, 1, (123, 31, 162), "SD 8"),
        ("J1", 11, 1, AMBAR, "halo 18"), ("J1", 19, 1, NARANJA, "TOQUE 13"),
        ("J3", 4, 2, NARANJA, "HABLAR · SILENC."), ("J3", 8, 2, NARANJA, "VOL− · VOL+"),
        ("J1", 21, 2, ROJO, "bus 5V / GND"),
    ]
    for k, (fila, n0, n, col, et) in enumerate(grupos):
        t0 = 0.4 + k * 0.42
        a = tramo(t, t0, t0 + 0.35)
        if a <= 0:
            continue
        yy = y0 + 18 if fila == "J1" else y0 + h - 18
        off = (1 - a) * (-60 if fila == "J1" else 60)
        xa, xb = px(n0) - 11, px(n0 + n - 1) + 11
        c.rect(xa, yy - 14 + off, xb, yy + 14 + off, fill=mezcla(BG, (25, 25, 25), a), outline=mezcla(BG, col, a), width=3, r=3)
        ty = yy - 34 + off if fila == "J1" else yy + 34 + off
        c.texto((xa + xb) / 2, ty, et, 11, mezcla(BG, col, a), "SemiBold", "mm")
    g = tramo(t, 6.3, 7.0)
    if g > 0:
        for fila, n0, n, col, et in grupos:
            yy = y0 + 18 if fila == "J1" else y0 + h - 18
            c.circ((px(n0) + px(n0 + n - 1)) / 2, yy + (16 if fila == "J1" else -16), 7 * g, fill=(250, 250, 240))
    subtitulos(c, t, [(0.3, 6.2, None, "Conectores agrupados donde los pines son seguidos; sueltos donde no."),
                      (6.2, dur, None, "Una gota de silicón en cada conector para que no se suelten con la vibración.")])


# ---------------------------------------------------------------- montaje en la carcasa (A y B)
def dibujar_carcasa(c, t, var, pasos, dims_txt):
    g = GEO[var]
    zt = g["z_tapa"]
    vista = Vista(cx=330, base_y=500 if var.startswith("A") else 545, s=5.2 if var.startswith("A") else 5.0)
    planta = Planta(cx=930, cy=380, s=3.3)
    c.texto(330, 122, "corte lateral", 14, SUAVE, "Medium", "mm")
    c.texto(930, 122, "vista superior", 14, SUAVE, "Medium", "mm")
    c.texto(vista.p(52, 0)[0] - 4, vista.p(0, -8)[1] + 14, "frente", 12, SUAVE, "Medium", "mm")

    def aparece(nombre):
        for t0, t1, items, _ in pasos:
            if nombre in items:
                return tramo(t, t0, t1)
        return 1.0

    caida = lambda a: (1 - a) * 28
    R, RIN = K["R"], K["RIN"]
    # --- base
    a = aparece("base")
    vista.polys(c, g["partes"]["base"]["corte"], BEIGE, BEIGE_OSC, caida(a), a)
    if a > 0:
        cx, cy = planta.p(0, 0)
        c.circ(cx, cy, R * planta.s, fill=mezcla(BG, (232, 226, 212), a), outline=mezcla(BG, BEIGE_OSC, a), width=1.5)
    orden = ["bocina", "esp32_pines", "placa_perforada", "zocalos", "esp32", "capacitor", "amplificador", "microfono"]
    # --- componentes interiores (antes del cuerpo en planta para que queden dentro)
    for nombre in orden:
        if nombre not in g["comps"]:
            continue
        cm = g["comps"][nombre]
        a = aparece(nombre)
        col = COL.get(nombre, (136, 136, 136))
        vista.polys(c, cm["corte"], col, (20, 20, 20), caida(a), a)
        planta.poly(c, cm["planta"], col, (20, 20, 20), a * (0.55 if nombre == "placa_perforada" else 1.0), 1.0 + 0.2 * (1 - a))
    # --- cuerpo
    a = aparece("cuerpo")
    vista.polys(c, g["partes"]["cuerpo"]["corte"], BEIGE, BEIGE_OSC, caida(a) * 1.4, a)
    if a > 0:
        cx, cy = planta.p(0, 0)
        c.circ(cx, cy, R * planta.s, outline=mezcla(BG, BEIGE_OSC, a), width=1.5)
        c.circ(cx, cy, (R + RIN) / 2 * planta.s, outline=mezcla(BG, BEIGE, a), width=(R - RIN) * planta.s * 0.9)
    # --- cables
    a = aparece("cables")
    if a > 0:
        dst = np.array(planta.p(4 if var.startswith("A") else 0, 15.5 if var.startswith("A") else 18))
        for nombre, col in (("microfono", VERDE), ("amplificador", (123, 31, 162)), ("capacitor", AMBAR)):
            if nombre in g["comps"]:
                src = np.array(planta.p(*g["comps"][nombre]["planta"].mean(axis=0)))
                n = max(2, int(24 * a))
                pts = bezier(src, src + (dst - src) * 0.3 + [0, -30], dst - (dst - src) * 0.3 + [0, 20], dst, 24)[:n]
                c.linea(pts, fill=col, width=2.5)
        # en el corte: haz de cables hacia la tapa
        y0, z0 = (-5, 18) if var.startswith("A") else (5, 40)
        p0 = vista.p(y0, z0)
        p1 = vista.p(10, zt - 8)
        n = max(2, int(24 * a))
        for i, col in enumerate((AZUL, VERDE, NARANJA, AMBAR)):
            c.linea(bezier((p0[0] + i * 4, p0[1]), (p0[0] + 30, p0[1] - 60), (p1[0] - 30, p1[1] + 40), (p1[0] + i * 4, p1[1]))[:n],
                    fill=col, width=2)
    # --- tapa con pantalla, anillo y botones
    a = aparece("tapa")
    dz = caida(a) * 1.6
    vista.polys(c, g["partes"]["tapa"]["corte"], (250, 250, 248), BEIGE_OSC, dz, a)
    for nombre in ("pantalla", "pantalla_pines", "anillo", "boton_HABLAR"):
        cm = g["comps"][nombre]
        col = {"pantalla": COL["pantalla"], "pantalla_pines": COL["pantalla_pines"], "anillo": AMBAR, "boton_HABLAR": NARANJA}[nombre]
        vista.polys(c, cm["corte"], col, (20, 20, 20), dz, a)
    if a > 0:
        cx, cy = planta.p(0, 0)
        ov = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        r = R * planta.s * SS
        od.ellipse([cx * SS - r, cy * SS - r, cx * SS + r, cy * SS + r], fill=(250, 249, 245, int(235 * a)),
                   outline=(*BEIGE_OSC, int(255 * a)), width=3)
        c.im.paste(Image.alpha_composite(c.im.convert("RGBA"), ov).convert("RGB"))
        c.d = ImageDraw.Draw(c.im)
        glow = 0.5 + 0.5 * math.sin(t * 2.5)
        c.circ(cx, cy, 30.5 * planta.s, outline=mezcla(BG, mezcla(AMBAR, (255, 230, 150), glow), a), width=7 * planta.s / 2.85 * 1.6)
        c.circ(cx, cy, 17.6 * planta.s, fill=mezcla(BG, AZUL, a))
        for sx in (-1, 1):
            ex, ey = cx + sx * 5.5 * planta.s, cy
            c.rect(ex - 2.2 * planta.s, ey - 5 * planta.s, ex + 2.2 * planta.s, ey + 5 * planta.s,
                   fill=mezcla(BG, (180, 205, 255), a), r=2.2 * planta.s)
        for k, nom in enumerate(K["NOMBRES"]):
            ang = math.radians(K["ANG_BOTONES"][k])
            bx, by = planta.p(K["R_BOTON"] * math.cos(ang), K["R_BOTON"] * math.sin(ang))
            c.circ(bx, by, 2.6 * planta.s, fill=mezcla(BG, NARANJA, a))
            c.texto(bx, by - 13 if K["ANG_BOTONES"][k] > 30 else by + 13, nom, 10, mezcla(BG, INK, a), "SemiBold", "mm")
    # --- medidas finales
    a = aparece("medidas")
    if a > 0:
        yb = vista.p(0, -K["PATAS"])[1] + 22
        xa, xb = vista.p(K["R"], 0)[0], vista.p(-K["R"], 0)[0]
        c.linea([(xa, yb), (xb, yb)], fill=mezcla(BG, INK, a), width=1.5)
        c.texto((xa + xb) / 2, yb + 14, dims_txt[0], 15, mezcla(BG, INK, a), "SemiBold", "mm")
        xr = xb + 18
        ya, yt = vista.p(0, 0)[1], vista.p(0, zt + K["T_LID"])[1]
        c.linea([(xr, ya), (xr, yt)], fill=mezcla(BG, INK, a), width=1.5)
        c.texto(xr + 8, (ya + yt) / 2, dims_txt[1], 15, mezcla(BG, INK, a), "SemiBold", "lm")
    subtitulos(c, t, [(t0, (pasos[i + 1][0] if i + 1 < len(pasos) else 99), f"{i + 1}/{len(pasos)}", txt)
                      for i, (t0, t1, items, txt) in enumerate(pasos)])


def esc_montaje_A(c, t, dur):
    pasos = [(0.3, 1.2, ["base"], "Base: rejilla para el sonido, 4 pernos y la cuna de la ESP32."),
             (2.2, 3.4, ["bocina"], "La bocina va boca abajo sobre la rejilla, en sus 4 pernos."),
             (4.4, 5.6, ["esp32", "esp32_pines"], "La ESP32 descansa en la cuna; los pines cuelgan libres."),
             (6.6, 7.8, ["cuerpo"], "Encaja el cuerpo sobre la base."),
             (8.8, 10.0, ["microfono", "amplificador", "capacitor"], "Micrófono al frente, con su orificio en el puerto; amplificador en la pared."),
             (11.0, 12.6, ["cables"], "Conecta los mazos; deja holgura para poder abrir la tapa."),
             (13.6, 15.0, ["tapa"], "La tapa ya lleva la pantalla, el anillo y los botones."),
             (16.0, 16.8, ["medidas"], "Cierra a presión. Prueba todo antes de cerrar por completo.")]
    dibujar_carcasa(c, t, "A_cableado_directo", pasos, ("Ø104 mm", "45 mm"))
    c.rect(0, 0, W, 112, fill=BG)
    encabezado(c, "Opción A · guardar todo en la carcasa", "Opción A · Ø104 × 45 mm", AZUL)


def esc_placa(c, t, dur):
    encabezado(c, "Opción B · armar la placa perforada", "Opción B", (123, 31, 162))
    paso = 13.0          # px por agujero (2.54 mm)
    ncol, nfil = 27, 35  # placa de 7 x 9 cm
    x0, y0 = 470, 118
    corte = tramo(t, 1.2, 2.4)
    nfil_v = int(round(nfil - (nfil - 27) * corte))
    if corte >= 1:
        y0 = 118 + 4 * paso * tramo(t, 2.4, 2.8)  # se centra después del corte
    vuelta = tramo(t, 9.0, 9.8)
    abajo = vuelta > 0.5
    ancho = ncol * paso
    esc = abs(1 - 2 * vuelta) if vuelta > 0 else 1.0
    cx = x0 + ancho / 2
    xa = lambda x: cx + (x - cx) * esc * (1 if not abajo else -1)
    hx = lambda col: xa(x0 + paso * (col + 0.5))   # centro del agujero en la columna col
    hy = lambda fil: y0 + paso * (fil + 0.5)
    col_placa = (176, 140, 92) if not abajo else (160, 120, 75)
    c.poly([(xa(x0 - 8), y0 - 8), (xa(x0 + ancho + 8), y0 - 8), (xa(x0 + ancho + 8), y0 + nfil_v * paso + 8),
            (xa(x0 - 8), y0 + nfil_v * paso + 8)], fill=col_placa)
    if corte < 1 and t > 1.0:
        yc = y0 + 27 * paso + 4
        c.linea([(x0 - 30, yc), (x0 + ancho + 30, yc)], fill=ROJO, width=2)
        c.texto(x0 + ancho + 40, yc, "cortar a 70 mm", 15, ROJO, "SemiBold", "lm")
    for i in range(ncol):
        for j in range(nfil_v):
            c.circ(xa(x0 + paso * (i + 0.5)), y0 + paso * (j + 0.5), 2.2 * esc + 0.4,
                   fill=(120, 90, 55) if not abajo else (205, 150, 80))
    # ESP32 arriba, horizontal: tiras hembra en las filas 3 y 13, columnas 2 a 23 (22 pines, 10 x 2.54 = 25.4 mm)
    filas_tira = (3, 13)
    pins = [(cc, f) for f in filas_tira for cc in range(2, 24)]
    tiras = tramo(t, 2.8, 3.6)
    sold = tramo(t, 3.8, 6.0)
    conectores = [("pantalla", 2, 7), ("micrófono", 10, 6), ("anillo", 17, 3), ("botones", 21, 6)]
    if not abajo:
        if tiras > 0:
            for f in filas_tira:
                c.rect(min(hx(1.5), hx(23.5)), hy(f) - paso * 0.5, max(hx(1.5), hx(23.5)), hy(f) + paso * 0.5,
                       fill=mezcla(col_placa, (25, 25, 25), tiras))
            c.texto((hx(2) + hx(23)) / 2, hy(8), "ESP32 (va en los zócalos)", 15, mezcla(col_placa, (255, 255, 255), tiras),
                    "SemiBold", "mm")
        am = tramo(t, 6.2, 6.8)
        if am > 0:
            dy = -160 * (1 - am)
            c.rect(min(hx(14.5), hx(22.5)), hy(16) + dy, max(hx(14.5), hx(22.5)), hy(23) + dy,
                   fill=mezcla(col_placa, (123, 31, 162), am), r=4)
            c.texto((hx(14.5) + hx(22.5)) / 2, hy(19.5) + dy, "amplificador", 13, mezcla(col_placa, (255, 255, 255), am), "SemiBold", "mm")
            c.circ(hx(6), hy(19.5) + dy, paso * 2.0, fill=mezcla(col_placa, (69, 90, 100), am))
            c.texto(hx(6), hy(19.5) + dy, "1000 µF", 11, mezcla(col_placa, (255, 255, 255), am), "SemiBold", "mm")
        cn = tramo(t, 7.2, 8.0)
        if cn > 0:
            for nom, f0, n in conectores:
                c.rect(min(hx(25.6), hx(26.4)), hy(f0) - paso * 0.5, max(hx(25.6), hx(26.4)), hy(f0 + n - 1) + paso * 0.5,
                       fill=mezcla(col_placa, (30, 30, 30), cn))
                c.texto(x0 + ancho + 18, (hy(f0) + hy(f0 + n - 1)) / 2, nom, 14, mezcla(BG, INK, cn), "Medium", "lm")
        if sold > 0:
            for k, (cc, f) in enumerate(pins):
                if k / len(pins) < sold:
                    c.circ(hx(cc), hy(f), 3.6, fill=(222, 227, 234))
    else:
        for cc, f in pins:
            c.circ(hx(cc), hy(f), 3.6, fill=(205, 210, 218))
        for nom, f0, n in conectores:
            for k in range(n):
                c.circ(hx(26), hy(f0 + k), 3.6, fill=(205, 210, 218))
        pu = tramo(t, 10.0, 12.5)
        if pu > 0:
            rutas = [((22, 3), (26, 2), (31, 58, 147)), ((21, 3), (26, 3), (31, 58, 147)), ((20, 3), (26, 4), (31, 58, 147)),
                     ((19, 3), (26, 5), (31, 58, 147)), ((5, 3), (26, 10), VERDE), ((6, 3), (26, 11), VERDE),
                     ((7, 3), (26, 12), VERDE), ((12, 3), (26, 17), AMBAR), ((5, 13), (26, 21), NARANJA),
                     ((6, 13), (26, 22), NARANJA), ((18, 3), (26, 23), NARANJA)]
            n = int(pu * (len(rutas) + 2))
            if n >= 1:   # bus de 5 V (rojo) y GND (negro) por el borde izquierdo
                c.linea([(hx(23), hy(4)), (hx(23), hy(25)), (hx(1), hy(25))], fill=ROJO, width=3)
            if n >= 2:
                c.linea([(hx(22), hy(14)), (hx(22), hy(26)), (hx(0), hy(26))], fill=(30, 30, 30), width=3)
            for (c0, f0), (c1, f1), col in rutas[:max(0, n - 2)]:
                ym = hy(f0) + (paso * 0.5 if f0 == 3 else -paso * 0.5)
                c.linea([(hx(c0), hy(f0)), (hx(c0), ym), (hx(24.5), ym), (hx(24.5), hy(f1)), (hx(c1), hy(f1))], fill=col, width=2)
    notas = [(0.3, "1", "Placa de 7 × 9 cm"), (1.2, "2", "Recortar a 7 × 7 cm"), (2.8, "3", "2 tiras hembra de 22 pines"),
             (3.8, "4", "Soldar los 44 pines"), (6.2, "5", "Amplificador y capacitor"), (7.2, "6", "Conectores en el borde"),
             (9.0, "7", "Por abajo: puentes de alambre")]
    for k, (t0, n, txt) in enumerate(notas):
        a = tramo(t, t0, t0 + 0.4)
        c.circ(70, 160 + k * 56, 15, fill=mezcla(BG, (123, 31, 162), a))
        c.texto(70, 160 + k * 56, n, 14, mezcla(BG, (255, 255, 255), a), "Bold", "mm")
        c.texto(96, 160 + k * 56, txt, 17, mezcla(BG, INK, a), "Medium", "lm")
    if abajo:
        c.texto(cx, y0 - 22, "vista de abajo (cobre)", 14, SUAVE, "Medium", "mm")
    subtitulos(c, t, [(0.3, 3.8, None, "La placa se recorta a 7 × 7 cm: sus esquinas apoyan en 4 repisas de la pared."),
                      (3.8, 9.0, None, "La ESP32 va en zócalos: se saca sin desoldar. Cada módulo llega a un conector."),
                      (9.0, dur, None, "Por abajo, puentes de alambre: rojo 5 V, negro GND y uno por señal.")])


def esc_montaje_B(c, t, dur):
    pasos = [(0.3, 1.2, ["base"], "Base con rejilla y los pernos de la bocina."),
             (2.2, 3.4, ["bocina"], "La bocina va boca abajo sobre la rejilla."),
             (4.4, 5.6, ["cuerpo"], "Encaja el cuerpo: trae 4 repisas para la placa."),
             (6.6, 7.8, ["placa_perforada", "amplificador", "capacitor"], "La placa apoya en las repisas, 3 mm sobre la bocina."),
             (8.8, 10.0, ["zocalos", "esp32"], "La ESP32 se enchufa en sus zócalos."),
             (11.0, 12.2, ["microfono"], "Micrófono al frente, con su orificio en el puerto de Ø2."),
             (13.2, 14.6, ["cables"], "Conecta pantalla, anillo, botones y micrófono a la placa."),
             (15.6, 16.8, ["tapa"], "Baja la tapa con la pantalla, el anillo y los botones."),
             (17.6, 18.2, ["medidas"], "Cierra a presión.")]
    dibujar_carcasa(c, t, "B_placa_perforada", pasos, ("Ø104 mm", "61 mm"))
    c.rect(0, 0, W, 112, fill=BG)
    encabezado(c, "Opción B · guardar todo en la carcasa", "Opción B · Ø104 × 61 mm", (123, 31, 162))


def esc_pruebas(c, t, dur):
    encabezado(c, "Antes de cerrar: probar con la carcasa abierta", "Pruebas", VERDE)
    items = [("01_pantalla", "colores, círculo y ojos"), ("02_halo", "16 LED y colores"), ("03_botones_toque", "5 botones sin rebotes"),
             ("04d_microfono_analisis", "silencio ≤ −60 dBFS con filtro"), ("05c_volumen_440", "tono limpio al subir el volumen")]
    for k, (n, d) in enumerate(items):
        a = tramo(t, 0.3 + k * 0.7, 0.7 + k * 0.7)
        ok = tramo(t, 0.8 + k * 0.7, 1.1 + k * 0.7)
        y = 175 + k * 82
        c.rect(260, y, 1020, y + 64, fill=mezcla(BG, (255, 255, 255), a), outline=mezcla(BG, (225, 220, 210), a), r=12)
        c.rect(282, y + 14, 318, y + 50, outline=mezcla(BG, VERDE, a), width=3, r=6)
        if ok > 0:
            c.linea([(290, y + 32), (298, y + 42), (312, y + 22)], fill=mezcla(BG, VERDE, ok), width=4)
        c.texto(340, y + 20, n, 19, mezcla(BG, INK, a), "SemiBold")
        c.texto(1000, y + 32, d, 16, mezcla(BG, SUAVE, a), "Medium", "rm")
    subtitulos(c, t, [(0.3, dur, None, "Si todo pasa, se cierra la tapa. Si algo falla, se revisa su conector.")])


def esc_cierre(c, t, dur):
    a = tramo(t, 0.2, 1.0)
    c.texto(W / 2, 280, "Siguiente paso", 22, mezcla(BG, SUAVE, a), "Medium", "mm")
    c.texto(W / 2, 330, "Medir con vernier: pantalla, botones y ESP32", 32, mezcla(BG, INK, a), "SemiBold", "mm")
    c.texto(W / 2, 380, "Con esas medidas se ajusta el modelo y se manda a imprimir.", 20, mezcla(BG, SUAVE, a), "Regular", "mm")
    c.texto(W / 2, 470, "DESOFÍ", 40, mezcla(BG, AZUL, a), "Bold", "mm")


ESCENAS = [
    ("01_titulo", esc_titulo, 4.5),
    ("02_herramientas", esc_herramientas, 6.5),
    ("03_soldadura", esc_soldadura, 17.0),
    ("04_mazos_A", esc_mazos, 14.0),
    ("05_esp32_A", esc_esp32, 9.0),
    ("06_montaje_A", esc_montaje_A, 19.5),
    ("07_placa_B", esc_placa, 14.5),
    ("08_montaje_B", esc_montaje_B, 20.5),
    ("09_pruebas", esc_pruebas, 6.5),
    ("10_cierre", esc_cierre, 5.0),
]


def cuadro(fn, t, dur):
    c = Lienzo()
    fn(c, t, dur)
    fundido = max(0.0, 1 - t / 0.35, 1 - (dur - t) / 0.35)
    return c.final(clamp(fundido))


def render_escena(nombre, fn, dur, carpeta="escenas"):
    os.makedirs(carpeta, exist_ok=True)
    tmp = os.path.join(carpeta, f"{nombre}.tmp.mp4")
    final = os.path.join(carpeta, f"{nombre}.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", "-r", str(FPS), tmp], stdin=subprocess.PIPE)
    n = int(round(dur * FPS))
    for i in range(n):
        p.stdin.write(cuadro(fn, i / FPS, dur).tobytes())
    p.stdin.close()
    if p.wait() == 0:
        os.replace(tmp, final)
    return final


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "frames"
    if modo == "frames":
        os.makedirs("cuadros", exist_ok=True)
        tiempos = {"01_titulo": [3.0], "02_herramientas": [5.5], "03_soldadura": [5.0, 8.6, 15.0], "04_mazos_A": [12.5],
                   "05_esp32_A": [8.0], "06_montaje_A": [12.8, 18.5], "07_placa_B": [8.5, 13.0],
                   "08_montaje_B": [10.5, 19.5], "09_pruebas": [5.5], "10_cierre": [3.0]}
        for nombre, fn, dur in ESCENAS:
            for tt in tiempos.get(nombre, []):
                cuadro(fn, tt, dur).save(f"cuadros/{nombre}_{tt:04.1f}.png")
        print("cuadros listos")
    else:
        pedidas = sys.argv[2:]
        archivos = []
        for nombre, fn, dur in ESCENAS:
            if not pedidas or nombre in pedidas:
                print("render", nombre, flush=True)
                render_escena(nombre, fn, dur)
            archivos.append(os.path.join("escenas", f"{nombre}.mp4"))
        with open("lista.txt", "w") as f:
            for a in archivos:
                f.write(f"file '{a}'\n")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-c", "copy",
                        "-movflags", "+faststart", "DESOFI_embeber.tmp.mp4"], check=True)
        os.replace("DESOFI_embeber.tmp.mp4", "DESOFI_embeber.mp4")
        print("video listo")
