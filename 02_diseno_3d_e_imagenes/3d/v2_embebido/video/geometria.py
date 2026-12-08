"""Extrae del modelo 3D los cortes laterales (plano x = 0) y las vistas superiores de cada pieza y componente."""
import pickle, sys
import numpy as np
sys.path.insert(0, "/home/claude/carcasa")
import generar_carcasas as G
from scipy.spatial import ConvexHull

def corte(m):
    try:
        cs = m.rotate((0, 90, 0)).slice(0.0)
        return [np.c_[np.asarray(p)[:, 1], np.asarray(p)[:, 0]] for p in cs.to_polygons() if len(p) >= 3]
    except Exception:
        return []

def planta(m):
    v = np.asarray(m.to_mesh().vert_properties)[:, :3]
    h = ConvexHull(v[:, :2])
    return v[h.vertices, :2], float(v[:, 2].min()), float(v[:, 2].max())

out = {}
for var, cfg in G.VARIANTES.items():
    zt = cfg["z_tapa"]
    partes = {"base": G.base(), "cuerpo": G.cuerpo(zt, var), "tapa": G.tapa(zt)}
    if var.startswith("A"):
        partes["base"] = partes["base"] + G.cuna_esp32()
    comps = G.componentes(var, zt)
    d = {"z_tapa": zt, "partes": {}, "comps": {}}
    for k, m in partes.items():
        d["partes"][k] = {"corte": corte(m)}
    for k, m in comps.items():
        pl, z0, z1 = planta(m)
        d["comps"][k] = {"corte": corte(m), "planta": pl, "z": (z0, z1)}
    out[var] = d
    print(var, {k: len(v["corte"]) for k, v in d["comps"].items()})
out["const"] = dict(R=G.R, RIN=G.RIN, WALL=G.WALL, T_BASE=G.T_BASE, T_LID=G.T_LID, PATAS=G.PATAS,
                    ANG_BOTONES=G.ANG_BOTONES, NOMBRES=G.NOMBRE_BOTONES, R_BOTON=G.R_BOTON,
                    ANG_MIC=G.ANG_MIC, ANG_AMP=G.ANG_AMP, ANG_USB_A=G.ang_usb("A"), ANG_USB_B=G.ang_usb("B"),
                    COLORES=G.COLORES, MED=G.MED)
pickle.dump(out, open("/home/claude/video/geo.pkl", "wb"))
