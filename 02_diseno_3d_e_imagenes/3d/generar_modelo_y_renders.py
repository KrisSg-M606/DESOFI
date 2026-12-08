"""Modelo 3D conceptual de la carcasa DESOFI (tipo 'puck' como Echo Dot).
Genera STL por pieza y renders PNG (ensamblado, explotado) + frames para video."""
import numpy as np, trimesh, os, sys
from trimesh.creation import cylinder, annulus, box
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

OUT = "/home/claude/desofi"
SEC = 48

# ---------------- parámetros (mm) ----------------
R_OUT, WALL, H_SHELL, T_LID, T_BASE = 50.0, 2.4, 43.0, 3.0, 3.0
R_IN = R_OUT - WALL
R_WIN = 17.0            # ventana pantalla redonda GC9A01 (área activa ~32.4 mm)
R_RING_IN, R_RING_OUT = 28.0, 32.0   # ranura difusor sobre anillo WS2812 de 24 LED
R_BTN, D_BTN = 41.0, 7.0
D_MIC = 2.0

def cyl(r, h, z0=0, x=0, y=0, sec=SEC):
    m = cylinder(radius=r, height=h, sections=sec)
    m.apply_translation([x, y, z0 + h / 2]); return m

def ring(ri, ro, h, z0=0, sec=SEC):
    m = annulus(r_min=ri, r_max=ro, height=h, sections=sec)
    m.apply_translation([0, 0, z0 + h / 2]); return m

def bx(sx, sy, sz, cx, cy, z0):
    m = box(extents=[sx, sy, sz]); m.apply_translation([cx, cy, z0 + sz / 2]); return m

def diff(a, cutters):
    return a.difference(trimesh.boolean.union(cutters, engine="manifold") if len(cutters) > 1 else cutters[0], engine="manifold")

# ---------------- carcasa (cilindro) ----------------
shell = ring(R_IN, R_OUT, H_SHELL, 0, sec=96)
holes = []
for row, z in enumerate([8.0, 12.5, 17.0]):
    n = 64
    for k in range(n):
        a = 2 * np.pi * (k + 0.5 * (row % 2)) / n
        # evitar zona del USB-C (parte trasera, ángulo 270°)
        if abs(((np.degrees(a) - 270 + 180) % 360) - 180) < 12: continue
        h = cylinder(radius=1.25, height=8, sections=12)
        h.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
        h.apply_transform(trimesh.transformations.rotation_matrix(a, [0, 0, 1]))
        h.apply_translation([R_OUT * np.cos(a), R_OUT * np.sin(a), z])
        holes.append(h)
usb = bx(8, 13, 7, 0, -R_OUT, 6.5)   # recorte USB-C atrás
shell = diff(shell, holes + [usb])

# ---------------- tapa superior ----------------
lid = cyl(R_OUT, T_LID, H_SHELL, sec=96)
cuts = [cyl(R_WIN, T_LID + 2, H_SHELL - 1), ring(R_RING_IN, R_RING_OUT, T_LID + 2, H_SHELL - 1, sec=96)]
for ang in (215, 325):
    a = np.radians(ang); cuts.append(cyl(D_BTN / 2, T_LID + 2, H_SHELL - 1, R_BTN * np.cos(a), R_BTN * np.sin(a), sec=24))
cuts.append(cyl(D_MIC / 2, T_LID + 2, H_SHELL - 1, 0, R_BTN, sec=12))
lid = diff(lid, cuts)
# pestaña interior para encajar en la carcasa
lip = ring(R_IN - 2.0, R_IN - 0.25, 4, H_SHELL - 4, sec=96)
lid = trimesh.boolean.union([lid, lip], engine="manifold")

# ---------------- difusor de luz (pieza traslúcida) ----------------
diffuser = ring(R_RING_IN + 0.15, R_RING_OUT - 0.15, T_LID, H_SHELL, sec=96)

# ---------------- base ----------------
base = cyl(R_IN - 0.3, T_BASE, 0, sec=96)
grill = []
for x in np.arange(-15, 16, 5.0):
    for y in np.arange(-15, 16, 5.0):
        if x * x + y * y <= 16 ** 2: grill.append(cyl(1.4, T_BASE + 2, -1, x, y - 18, sec=10))
base = diff(base, grill)
feet = [cyl(5, 3, -3, 34 * np.cos(np.radians(a)), 34 * np.sin(np.radians(a)), sec=24) for a in (45, 135, 225, 315)]
bosses = [ring(1.4, 3.2, 18, T_BASE, sec=20) for _ in range(4)]
for b, (x, y) in zip(bosses, [(-32.5, -22.5), (32.5, -22.5), (-32.5, 22.5), (32.5, 22.5)]):
    b.apply_translation([x, y, 0])
base = trimesh.boolean.union([base] + feet + bosses, engine="manifold")

# ---------------- electrónica (volúmenes de referencia) ----------------
display = cyl(19.5, 4.0, H_SHELL - 5.5)                       # módulo GC9A01
screen = cyl(16.2, 0.4, H_SHELL - 1.5)                        # cristal
ledring = ring(26.15, 33.0, 1.6, H_SHELL - 2.0, sec=96)        # WS2812 x24
perf = bx(70, 50, 1.6, 0, 0, T_BASE + 18)                      # placa perforada 5x7 cm
esp = bx(69, 26, 12, 0, 8, T_BASE + 19.6)                      # DevKitC-1 en zócalos
amp = bx(18, 18, 4, -20, -14, T_BASE + 19.6)                  # MAX98357A
mic = bx(14, 14, 3, 0, R_BTN - 4, H_SHELL - 7)                 # INMP441
speaker = cyl(20, 15, T_BASE)                                  # bocina 40 mm
speaker.apply_translation([0, -18, 0])
# (la bocina va bajo la placa; en el modelo se desplaza para no chocar)

for name, m in [("carcasa", shell), ("tapa", lid), ("difusor", diffuser), ("base", base)]:
    m.export(f"{OUT}/3d/desofi_{name}.stl")
print("faces", len(shell.faces), len(lid.faces), len(base.faces))

# ---------------- render ----------------
LIGHT = np.array([0.4, -0.6, 0.9]); LIGHT /= np.linalg.norm(LIGHT)
def shade(mesh, color, alpha=1.0, emissive=0.0):
    c = np.array(matplotlib.colors.to_rgb(color))
    n = mesh.face_normals
    lam = np.clip(n @ LIGHT, 0, 1)
    k = 0.35 + 0.65 * lam
    col = np.clip(c[None, :] * (k[:, None] * (1 - emissive) + emissive), 0, 1)
    return np.hstack([col, np.full((len(col), 1), alpha)])

def draw(ax, parts, elev, azim, lim=60, zlim=(-10, 80), cull=True, ordered=False):
    if ordered: ax.computed_zorder = False
    e, a = np.radians(elev), np.radians(azim)
    V = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    for m, color, alpha, em in parts:
        keep = (m.face_normals @ V > -0.02) if (cull and alpha >= 1) else np.ones(len(m.faces), bool)
        sub = m.submesh([np.where(keep)[0]], append=True) if not keep.all() else m
        fc = shade(sub, color, alpha, em)
        pc = Poly3DCollection(sub.triangles, facecolors=fc, edgecolors=fc if alpha >= 1 else "none", linewidths=0.35 if alpha >= 1 else 0)
        ax.add_collection3d(pc)
    ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(*zlim)
    ax.set_box_aspect((2 * lim, 2 * lim, zlim[1] - zlim[0]))
    ax.view_init(elev=elev, azim=azim); ax.set_axis_off()

SHELL_C, LID_C, BASE_C = "#c3c7cf", "#e4e6eb", "#8d939e"
# sólido exterior solo para render: perforaciones como hendiduras y tapa con huecos poco profundos
body = cyl(R_OUT, H_SHELL, 0, sec=96)
dimples = []
for hmesh in holes:
    d = hmesh.copy(); c = d.centroid; d.apply_translation(-c); d.apply_scale([1, 1, 1]); d.apply_translation(c); dimples.append(d)
body = diff(body, dimples + [usb])
top = cyl(R_OUT, T_LID, H_SHELL, sec=96)
recess = [cyl(R_WIN, 1.2, H_SHELL + T_LID - 1.2), ring(R_RING_IN, R_RING_OUT, 0.6, H_SHELL + T_LID - 0.6, sec=96)]
for ang in (215, 325):
    a_ = np.radians(ang); recess.append(cyl(D_BTN / 2, 0.8, H_SHELL + T_LID - 0.8, R_BTN * np.cos(a_), R_BTN * np.sin(a_), sec=24))
recess.append(cyl(D_MIC / 2, 0.8, H_SHELL + T_LID - 0.8, 0, R_BTN, sec=12))
top = diff(top, recess)
btns = [cyl(D_BTN / 2 - 0.4, 0.3, H_SHELL + T_LID + 0.05, R_BTN * np.cos(np.radians(g)), R_BTN * np.sin(np.radians(g)), sec=24) for g in (215, 325)]
glass = cyl(R_WIN - 0.1, 0.2, H_SHELL + T_LID + 0.05)
glow = ring(R_RING_IN + 0.1, R_RING_OUT - 0.1, 0.2, H_SHELL + T_LID + 0.05, sec=96)
micdot = cyl(D_MIC / 2, 0.2, H_SHELL + T_LID + 0.05, 0, R_BTN, sec=12)
feet_r = trimesh.boolean.union(feet, engine="manifold")
assembled = [(feet_r, "#555b66", 1, 0), (body, SHELL_C, 1, 0), (top, LID_C, 1, 0), (glow, "#8b6bff", 1, 0.6),
             (glass, "#0f3f4a", 1, 0.25), (micdot, "#333842", 1, 0)] + [(b_, "#b9bdc6", 1, 0) for b_ in btns]

fig = plt.figure(figsize=(12, 5.2), dpi=170)
for i, (el, az, t) in enumerate([(28, 60, "Vista frontal 3/4"), (80, 90, "Vista superior"), (12, -90, "Vista trasera (USB-C)")]):
    ax = fig.add_subplot(1, 3, i + 1, projection="3d")
    draw(ax, assembled, el, az, zlim=(-15, 75), ordered=True)
    ax.set_title(t, fontsize=11, color="#333", pad=-8)
fig.suptitle("DESOFÍ — Concepto de carcasa (Ø100 × 49 mm)", fontsize=14, color="#6C3FC5", fontweight="bold")
plt.tight_layout(); fig.savefig(f"{OUT}/img/render_carcasa.png", facecolor="white", bbox_inches="tight"); plt.close(fig)

# vista explotada
def moved(m, dz):
    c = m.copy(); c.apply_translation([0, 0, dz]); return c
spk = speaker.copy()
exploded = [
    (moved(base, -40), BASE_C, 1, 0, "Base con rejilla y patas"),
    (moved(spk, -30), "#555b66", 1, 0, "Bocina 40 mm 3 W"),
    (moved(perf, -14), "#c8a46b", 1, 0, "Placa perforada 5×7 cm"),
    (moved(esp, -14), "#1f7a4d", 1, 0, "ESP32-S3 DevKitC-1"),
    (moved(amp, -14), "#1565c0", 1, 0, "MAX98357A"),
    (moved(shell, 0), SHELL_C, 0.35, 0, "Carcasa con perforación lateral"),
    (moved(mic, 26), "#7b1fa2", 1, 0, "Micrófono INMP441"),
    (moved(display, 30), "#111111", 1, 0, "Pantalla GC9A01 1.28\""),
    (moved(ledring, 40), "#e0e0e0", 1, 0.2, "Anillo WS2812 ×24"),
    (moved(lid, 55), LID_C, 1, 0, "Tapa superior"),
    (moved(diffuser, 66), "#9b7bff", 1, 0.55, "Difusor traslúcido"),
]
fig = plt.figure(figsize=(9, 10), dpi=160)
ax = fig.add_subplot(111, projection="3d")
draw(ax, [(m, c, a, e) for m, c, a, e, _ in exploded], 18, -55, lim=62, zlim=(-50, 120))
from mpl_toolkits.mplot3d import proj3d
fig.canvas.draw()
pts = []
for m, c, a, e, label in exploded:
    zc = (m.bounds[0][2] + m.bounds[1][2]) / 2
    xm = m.bounds[1][0] * 0.95
    x2, y2, _ = proj3d.proj_transform(xm * np.cos(np.radians(-35)), xm * np.sin(np.radians(-35)), zc, ax.get_proj())
    pts.append((y2, x2, label))
pts.sort()
ys = np.linspace(min(p[0] for p in pts), max(p[0] for p in pts), len(pts))
for (y2, x2, label), yl in zip(pts, ys):
    ax.annotate(label, xy=(x2, y2), xytext=(0.075, yl), textcoords="data", fontsize=10.5, color="#222",
                arrowprops=dict(arrowstyle="-", color="#6C3FC5", lw=0.9), va="center",
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#6C3FC5", lw=0.6))
ax.set_title("Vista explotada de ensamble", fontsize=14, color="#6C3FC5", fontweight="bold")
fig.savefig(f"{OUT}/img/explotada_carcasa.png", facecolor="white", bbox_inches="tight"); plt.close(fig)

# frames para video giratorio
if "--video" in sys.argv:
    fd = "/tmp/claude-0/-home-claude/a0fe6325-428b-50a3-b2bf-c36f4d15acaf/scratchpad/frames"; os.makedirs(fd, exist_ok=True)
    for i, az in enumerate(range(0, 360, 4)):
        fig = plt.figure(figsize=(6.4, 4.8), dpi=100)
        ax = fig.add_subplot(111, projection="3d")
        draw(ax, assembled, 25, az - 90, lim=42, zlim=(-5, 55), ordered=True)
        fig.text(0.5, 0.06, "DESOFÍ · concepto de carcasa", ha="center", color="#6C3FC5", fontsize=12, fontweight="bold")
        fig.savefig(f"{fd}/f{i:03d}.png", facecolor="white"); plt.close(fig)
print("done")
