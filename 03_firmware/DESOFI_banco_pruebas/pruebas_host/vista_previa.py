"""DESOFÍ · Arma la vista previa de la cara y el halo a partir de render_cara.

Uso:  python3 vista_previa.py salida
Genera en la misma carpeta:
  estados_cara.png   todos los estados en una hoja
  simulacion_cara.mp4 (si hay ffmpeg) y simulacion_cara.gif
Requiere Pillow (pip install pillow).
"""
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DIR = sys.argv[1] if len(sys.argv) > 1 else "salida"
LADO = 240
TAM = LADO * LADO * 2 + 16 * 3


def fuente(tam, negrita=False):
    for f in (["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"] if negrita else []) + [
        "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]:
        if os.path.exists(f):
            return ImageFont.truetype(f, tam)
    return ImageFont.load_default()


def leer(nombre):
    datos = open(os.path.join(DIR, nombre + ".bin"), "rb").read()
    filas = [l.rstrip("\n").split("\t") for l in open(os.path.join(DIR, nombre + ".txt"), encoding="utf-8")]
    out = []
    for i, fila in enumerate(filas):
        b = datos[i * TAM:(i + 1) * TAM]
        px = np.frombuffer(b[: LADO * LADO * 2], dtype="<u2").reshape(LADO, LADO)
        r = ((px >> 11) & 0x1F) * 255 // 31
        g = ((px >> 5) & 0x3F) * 255 // 63
        bl = (px & 0x1F) * 255 // 31
        cara = Image.fromarray(np.dstack([r, g, bl]).astype(np.uint8), "RGB")
        # El firmware ya aplica corrección gamma para los LED; en pantalla se deshace
        # para que la vista previa se vea con el brillo que percibe el ojo.
        halo = [tuple(int(255 * (v / 255) ** (1 / 2.2)) for v in b[LADO * LADO * 2 + 3 * k: LADO * LADO * 2 + 3 * k + 3])
                for k in range(16)]
        out.append((cara, halo, fila))
    return out


def dispositivo(cara, halo, ancho=320):
    """Cara dentro de un bisel con el halo como anillo de luz alrededor."""
    W = H = ancho
    c = W // 2
    img = Image.new("RGB", (W, H), (14, 17, 28))
    # brillo del halo (difuso)
    luz = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(luz)
    rr = int(W * 0.44)
    for k, col in enumerate(halo):
        a = 2 * np.pi * k / 16 - np.pi / 2
        x, y = c + rr * np.cos(a), c + rr * np.sin(a)
        d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=col)
    luz = luz.filter(ImageFilter.GaussianBlur(9))
    img = Image.fromarray(np.clip(np.asarray(img, int) + np.asarray(luz, int) * 2, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for k, col in enumerate(halo):  # los LED
        a = 2 * np.pi * k / 16 - np.pi / 2
        x, y = c + rr * np.cos(a), c + rr * np.sin(a)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=tuple(min(255, v + 40) for v in col) if sum(col) else (40, 44, 58))
    # bisel y pantalla redonda
    rb = int(W * 0.39)
    d.ellipse([c - rb, c - rb, c + rb, c + rb], fill=(150, 155, 165))
    esc = int(W * 0.36) * 2
    pant = cara.resize((esc, esc), Image.LANCZOS)
    m = Image.new("L", (esc, esc), 0)
    ImageDraw.Draw(m).ellipse([0, 0, esc - 1, esc - 1], fill=255)
    img.paste(pant, (c - esc // 2, c - esc // 2), m)
    return img


def hoja(fijas):
    cols = 4
    filas = (len(fijas) + cols - 1) // cols
    tw, th = 300, 372
    hoja = Image.new("RGB", (cols * tw + 40, filas * th + 110), (246, 247, 251))
    d = ImageDraw.Draw(hoja)
    d.text((24, 22), "DESOFÍ · estados de la cara y el halo (dibujados con el código del firmware)", font=fuente(26, True), fill=(31, 47, 107))
    d.text((24, 60), "Generado por pruebas_host/render_cara.cpp: misma lógica (app.cpp) y mismo dibujo (cara.cpp + Adafruit GFX)", font=fuente(16), fill=(90, 96, 112))
    for i, (cara, halo, (titulo, expr, inf)) in enumerate(fijas):
        x = 20 + (i % cols) * tw
        y = 100 + (i // cols) * th
        d.rounded_rectangle([x, y, x + tw - 16, y + th - 16], 14, fill=(255, 255, 255), outline=(220, 224, 234))
        hoja.paste(dispositivo(cara, halo, 260), (x + 12, y + 12))
        d.text((x + 16, y + 282), titulo, font=fuente(20, True), fill=(31, 41, 55))
        d.text((x + 16, y + 310), expr, font=fuente(15), fill=(120, 126, 140))
        if inf:
            d.text((x + 16, y + 331), "«" + inf[:34] + "»", font=fuente(15), fill=(90, 96, 112))
    return hoja


def main():
    fijas = leer("fijas")
    hoja(fijas).save(os.path.join(DIR, "estados_cara.png"))
    print("estados_cara.png")
    cuadros = leer("cuadros")
    tmp = os.path.join(DIR, "_cuadros")
    os.makedirs(tmp, exist_ok=True)
    f_rot, f_t = fuente(22, True), fuente(16)
    gif = []
    for i, (cara, halo, (t, expr, rot)) in enumerate(cuadros):
        img = Image.new("RGB", (480, 560), (14, 17, 28))
        img.paste(dispositivo(cara, halo, 480), (0, 0))
        d = ImageDraw.Draw(img)
        d.text((24, 488), rot, font=f_rot, fill=(236, 240, 250))
        d.text((24, 524), f"t = {int(t) / 1000:5.1f} s · {expr}", font=f_t, fill=(140, 148, 170))
        img.save(os.path.join(tmp, f"{i:04d}.png"))
        if i % 2 == 0:
            gif.append(img.resize((300, 350), Image.LANCZOS).convert("P", palette=Image.ADAPTIVE, colors=128))
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "10", "-i", os.path.join(tmp, "%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", os.path.join(DIR, "simulacion_cara.mp4")], check=True)
        print("simulacion_cara.mp4")
    gif[0].save(os.path.join(DIR, "simulacion_cara.gif"), save_all=True, append_images=gif[1:], duration=200, loop=0, optimize=True)
    print("simulacion_cara.gif")
    shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
