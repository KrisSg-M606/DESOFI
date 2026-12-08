"""DESOFÍ · 68 puntos de la cara: ojos (EAR), boca (MAR), pupilas y giro de cabeza (7 dic 2026).

Por qué: la CNN de boca nunca se entrenó (no hay cnn_bocas en modelos\\) y por eso los bostezos y el habla
casi no se detectaban; además, al girar la cabeza los recortes fijos de ojos caían fuera del ojo y la CNN
creía que estaban cerrados (falsas alarmas). Con los 68 puntos de dlib cada parte se mide en su lugar:

  · EAR  (Eye Aspect Ratio, Soukupová y Čech 2016): alto con el ojo abierto, ≈0 cerrado. Se combina con la CNN.
  · MAR  (Mouth Aspect Ratio, labios internos): ≈0 callado, oscila al hablar, > 0.5 sostenido = bostezo.
  · Pose de la cabeza (solvePnP con 6 puntos): giro (yaw), cabeceo (pitch) e inclinación (roll).
      - giro > 30°: los ojos no se miden (no se cuentan como cerrados) → menos falsas alarmas
      - cabeza que cae con los ojos cerrados y regresa (cabeceo) = signo clásico de sueño
  · Pupilas: el punto más oscuro dentro de cada ojo (para dibujarlas y seguir la mirada).

Modelo: shape_predictor_68_face_landmarks_GTX.dat (dlib-models, Alvarez Casado y Bordallo López 2021:
más rápido y estable que el original; ~1 ms por cara). Entrenado con iBUG 300-W: uso académico, no comercial.
La caja que espera es la del detector HOG de dlib: se corre HOG solo en un recorte pequeño alrededor de la cara
que encontró YuNet (~3 ms); si HOG no la ve (cabeza muy girada), se arma con los ojos de YuNet.
"""
import collections
import math
import os

import cv2
import numpy as np

RUTA_PUNTOS = os.path.join("modelos", "shape_predictor_68_face_landmarks_GTX.dat")
OJO_IZQ, OJO_DER = list(range(36, 42)), list(range(42, 48))
# modelo 3D genérico (mm) para solvePnP: punta de nariz, mentón, comisuras de ojos, comisuras de boca
MODELO_3D = np.array([(0.0, 0.0, 0.0), (0.0, -63.6, -12.5), (-43.3, 32.7, -26.0), (43.3, 32.7, -26.0),
                      (-28.9, -28.9, -24.1), (28.9, -28.9, -24.1)], dtype=np.float64)
IDX_3D = [30, 8, 36, 45, 48, 54]


def ear(p, idx):
    a, b, c, d, e, f = (p[i] for i in idx)
    return (np.linalg.norm(b - f) + np.linalg.norm(c - e)) / (2.0 * np.linalg.norm(a - d) + 1e-6)


def mar(p):
    # labios internos: 60 y 64 comisuras; 61-67, 62-66, 63-65 de arriba a abajo
    v = np.linalg.norm(p[61] - p[67]) + np.linalg.norm(p[62] - p[66]) + np.linalg.norm(p[63] - p[65])
    return v / (2.0 * np.linalg.norm(p[60] - p[64]) + 1e-6)


class PuntosRostro:
    def __init__(self, ruta=RUTA_PUNTOS):
        import dlib
        if not os.path.exists(ruta):
            raise FileNotFoundError(f"no encuentro {ruta}")
        self.dlib = dlib
        self.sp = dlib.shape_predictor(os.path.normpath(ruta))
        self.hog = dlib.get_frontal_face_detector()
        self.rel = None  # caja HOG relativa a los ojos de YuNet (se aprende sola cuando HOG sí ve la cara)

    def _caja_hog(self, gris, caja):
        x, y, w, h = caja
        x0, y0 = max(0, x - w // 2), max(0, y - h // 2)
        roi = gris[y0:y + h + h // 2, x0:x + w + w // 2]
        if roi.size == 0:
            return None
        f = 200.0 / roi.shape[1]
        peq = cv2.resize(roi, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        r = self.hog(peq, 0)
        if not len(r):
            return None
        r = max(r, key=lambda q: q.area())
        return (x0 + r.left() / f, y0 + r.top() / f, x0 + r.right() / f, y0 + r.bottom() / f)

    def analizar(self, gris, caja, ojos_yunet=None):
        """gris: imagen en grises · caja: (x, y, w, h) · ojos_yunet: ((ax, ay), (bx, by)) si hay YuNet."""
        H, W = gris.shape[:2]
        self.k = getattr(self, "k", 0) + 1
        # HOG en el recorte cada 4 cuadros (o siempre mientras no se conozca la relación con los ojos de YuNet)
        hog = self._caja_hog(gris, caja) if (self.rel is None or ojos_yunet is None or self.k % 4 == 0) else None
        if ojos_yunet is not None:
            (ax, ay), (bx, by) = ojos_yunet
            d = max(8.0, math.hypot(bx - ax, by - ay))
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            if hog is not None:  # se aprende cómo queda la caja de HOG respecto a los ojos
                rel = np.array([(hog[0] - cx) / d, (hog[1] - cy) / d, (hog[2] - cx) / d, (hog[3] - cy) / d])
                self.rel = rel if self.rel is None else 0.9 * self.rel + 0.1 * rel
            elif self.rel is not None:
                r = self.rel
                hog = (cx + r[0] * d, cy + r[1] * d, cx + r[2] * d, cy + r[3] * d)
        if hog is None:
            x, y, w, h = caja
            hog = (x + 0.08 * w, y + 0.18 * h, x + 0.92 * w, y + 0.98 * h)
        rect = self.dlib.rectangle(int(hog[0]), int(hog[1]), int(hog[2]), int(hog[3]))
        s = self.sp(gris, rect)
        p = np.array([(q.x, q.y) for q in s.parts()], dtype=np.float64)
        e_i, e_d = ear(p, OJO_IZQ), ear(p, OJO_DER)
        pitch, yaw, roll = self.pose(p, W, H)
        try:
            pup = self.pupilas(gris, p)
        except cv2.error:
            pup = [None, None]
        return {"puntos": p, "ear_izq": e_i, "ear_der": e_d, "ear": (e_i + e_d) / 2, "mar": mar(p),
                "pitch": pitch, "yaw": yaw, "roll": roll, "pupilas": pup,
                "caja_dlib": (int(hog[0]), int(hog[1]), int(hog[2] - hog[0]), int(hog[3] - hog[1]))}

    @staticmethod
    def pose(p, W, H):
        cam = np.array([[W, 0, W / 2], [0, W, H / 2], [0, 0, 1]], dtype=np.float64)
        ok, rvec, _ = cv2.solvePnP(MODELO_3D, p[IDX_3D], cam, np.zeros(4), flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            return 0.0, 0.0, 0.0
        R, _ = cv2.Rodrigues(rvec)
        sy = math.hypot(R[0, 0], R[1, 0])
        pitch = math.degrees(math.atan2(R[2, 1], R[2, 2]))
        yaw = math.degrees(math.atan2(-R[2, 0], sy))
        roll = math.degrees(math.atan2(R[1, 0], R[0, 0]))
        pitch = (pitch + 180) % 360 - 180
        if pitch > 90:
            pitch -= 180
        elif pitch < -90:
            pitch += 180
        return -pitch, yaw, roll  # pitch negativo = cabeza hacia abajo

    @staticmethod
    def pupilas(gris, p):
        res = []
        for idx in (OJO_IZQ, OJO_DER):
            poli = p[idx].astype(np.int32)
            x, y, w, h = cv2.boundingRect(poli)
            if w < 6 or h < 3:
                res.append(None)
                continue
            roi = gris[y:y + h, x:x + w]
            m = np.zeros((roi.shape[0], roi.shape[1]), dtype=np.uint8)  # contigua (OpenCV 5 rechaza vistas)
            cv2.fillPoly(m, [np.ascontiguousarray((poli - (x, y)).astype(np.int32).reshape(-1, 1, 2))], 255)
            vals = roi[m > 0]
            if vals.size < 8:
                res.append(None)
                continue
            umbral = np.percentile(vals, 18)
            ys, xs = np.where((roi <= umbral) & (m > 0))
            res.append((int(x + xs.mean()), int(y + ys.mean())) if len(xs) else None)
        return res


class Calibracion:
    """Umbrales personales. Se llenan solos durante «Conóceme · Mi cara» (ojos abiertos/cerrados, bostezo,
    hablar) y mientras usas la app (líneas base que se adaptan despacio)."""

    def __init__(self, guardada=None):
        g = guardada or {}
        self.ear_abierto = g.get("ear_abierto")
        self.ear_cerrado = g.get("ear_cerrado")
        self.mar_cerrada = g.get("mar_cerrada")
        self.mar_bostezo = g.get("mar_bostezo")
        self.pitch_base = g.get("pitch_base")
        self.ear_hist = collections.deque(maxlen=900)
        self.mar_hist = collections.deque(maxlen=900)
        self.pitch_hist = collections.deque(maxlen=900)

    def a_dict(self):
        return {k: (round(float(v), 4) if v is not None else None) for k, v in
                (("ear_abierto", self.ear_abierto), ("ear_cerrado", self.ear_cerrado), ("mar_cerrada", self.mar_cerrada),
                 ("mar_bostezo", self.mar_bostezo), ("pitch_base", self.pitch_base))}

    def observar(self, r):
        if abs(r["yaw"]) < 20:
            self.ear_hist.append(r["ear"])
            self.mar_hist.append(r["mar"])
            self.pitch_hist.append(r["pitch"])
        if len(self.ear_hist) >= 150 and len(self.ear_hist) % 30 == 0:
            ab = float(np.percentile(self.ear_hist, 75))
            self.ear_abierto = ab if self.ear_abierto is None else 0.97 * self.ear_abierto + 0.03 * ab
            mc = float(np.percentile(self.mar_hist, 25))
            self.mar_cerrada = mc if self.mar_cerrada is None else 0.97 * self.mar_cerrada + 0.03 * mc
            pb = float(np.median(self.pitch_hist))
            self.pitch_base = pb if self.pitch_base is None else 0.97 * self.pitch_base + 0.03 * pb

    # umbrales
    def umbral_ear(self):
        ab = self.ear_abierto or 0.28
        ce = self.ear_cerrado if self.ear_cerrado is not None else min(0.12, ab * 0.45)
        return ce + 0.45 * (ab - ce)

    def p_ear(self, e):
        ab = self.ear_abierto or 0.28
        ce = self.ear_cerrado if self.ear_cerrado is not None else min(0.12, ab * 0.45)
        return float(np.clip((e - ce) / max(1e-3, ab - ce), 0, 1))

    def umbral_bostezo(self):
        mc = self.mar_cerrada if self.mar_cerrada is not None else 0.05
        if self.mar_bostezo:
            return mc + 0.55 * (self.mar_bostezo - mc)
        return max(0.45, mc + 0.40)


class BocaTemporal:
    """Clasifica la boca con la serie de MAR del último segundo y medio:
    bostezo = muy abierta y sostenida (≥ 0.8 s) · hablando = abre y cierra seguido · callada = quieta y cerrada."""

    CLASES = ["cerrada", "bostezo", "hablando"]

    def __init__(self):
        self.serie = collections.deque()  # (t, mar)
        self.t_abierta = None

    def paso(self, t, m, calib):
        self.serie.append((t, m))
        while self.serie and t - self.serie[0][0] > 1.5:
            self.serie.popleft()
        ub = calib.umbral_bostezo()
        mc = calib.mar_cerrada if calib.mar_cerrada is not None else 0.05
        if m >= ub:
            self.t_abierta = self.t_abierta or t
        else:
            self.t_abierta = None
        abierta_s = t - self.t_abierta if self.t_abierta else 0.0
        vals = np.array([v for _, v in self.serie])
        p_bost = float(np.clip((m - mc) / max(1e-3, ub - mc), 0, 1.3) / 1.3) * float(np.clip(abierta_s / 0.8, 0, 1))
        cruces, umbral_h = 0, mc + 0.30 * (ub - mc)
        if len(vals) > 4:
            arriba = vals > umbral_h
            cruces = int(np.sum(arriba[1:] != arriba[:-1]))
        osc = float(vals.std()) if len(vals) > 4 else 0.0
        p_habla = float(np.clip(cruces / 4.0, 0, 1)) * float(np.clip(osc / 0.06, 0, 1)) * (1 - p_bost)
        p_cerr = max(0.0, 1 - p_bost - p_habla)
        probs = np.array([p_cerr, p_bost, p_habla], dtype=np.float32)
        probs /= probs.sum() + 1e-6
        return self.CLASES[int(probs.argmax())], probs, abierta_s


class Cabeceo:
    """Cabeza que cae ≥ 18° bajo tu postura normal por 0.5–4 s CON LOS OJOS CERRADOS y regresa = un cabeceo.
    Exigir los ojos cerrados evita contar como sueño cuando solo miras el teclado o el celular."""

    def __init__(self):
        self.t_baja = None
        self.n_baja = self.n_cerr = 0
        self.eventos = collections.deque()

    def paso(self, t, pitch, base, ojos_cerrados):
        base = base if base is not None else 0.0
        baja = pitch - base < -18
        if baja:
            if self.t_baja is None:
                self.t_baja, self.n_baja, self.n_cerr = t, 0, 0
            self.n_baja += 1
            self.n_cerr += bool(ojos_cerrados)
        elif self.t_baja is not None:
            dur = t - self.t_baja
            if 0.5 <= dur <= 4.0 and self.n_cerr >= 0.5 * self.n_baja:
                self.eventos.append(t)
            self.t_baja = None
        while self.eventos and t - self.eventos[0] > 300:
            self.eventos.popleft()
        # tiempo con la cabeza abajo Y los ojos cerrados (para «se quedó dormido con la cabeza caída»)
        baja_cerr = (t - self.t_baja) if (self.t_baja and self.n_cerr >= 0.6 * self.n_baja) else 0.0
        return len(self.eventos), baja_cerr


def dibujar(vista, r, color_ok=(196, 214, 111), color_mal=(122, 122, 255), luna=(93, 201, 244)):
    """Malla ligera de la cara + pupilas + eje de la cabeza (colores de la app, en BGR)."""
    p = [(int(a), int(b)) for a, b in r["puntos"]]  # enteros de Python: OpenCV 5.1 es estricto con los tipos
    tramos = [range(0, 17), range(17, 22), range(22, 27), range(27, 31), range(31, 36), list(range(36, 42)) + [36],
              list(range(42, 48)) + [42], list(range(48, 60)) + [48], list(range(60, 68)) + [60]]
    for tr in tramos:
        tr = list(tr)
        for a, b in zip(tr[:-1], tr[1:]):
            cv2.line(vista, p[a], p[b], color_ok, 1, cv2.LINE_AA)
    for q in r.get("pupilas") or []:
        if q:
            cv2.circle(vista, q, 3, luna, -1, cv2.LINE_AA)
    # eje de la nariz según la pose
    nariz = p[30]
    largo = 60
    dx = -math.sin(math.radians(r["yaw"])) * largo
    dy = math.sin(math.radians(r["pitch"])) * largo
    cv2.arrowedLine(vista, nariz, (int(nariz[0] - dx), int(nariz[1] - dy)), luna, 2, cv2.LINE_AA, tipLength=0.25)
