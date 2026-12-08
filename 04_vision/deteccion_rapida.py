"""DESOFÍ · Cámara en su propio hilo + detector de rostro YuNet (7 dic 2026).

Por qué subían poco los FPS:
  1. cap.read() y el procesamiento iban en el mismo hilo: mientras la CNN y el detector trabajaban, la cámara
     esperaba (y MSMF entrega 30 fps solo si alguien lee continuamente).
  2. El detector HOG de dlib prueba hasta 3 tamaños × 3 ángulos cuando no encuentra la cara: hasta 9 pasadas
     por cuadro (~60–150 ms).

Qué hace este módulo:
  - Camara: lee en un hilo aparte y deja siempre el cuadro MÁS NUEVO (se descartan los viejos, no se acumula
    retraso).
  - DetectorYuNet: la red YuNet de OpenCV (OpenCV Zoo, licencia MIT, 230 KB, incluida en opencv ≥ 4.8 como
    cv2.FaceDetectorYN). Corre en ~3–13 ms, aguanta giros de cabeza, lentes y poca luz mejor que HOG, y además
    da 5 puntos: ojos, nariz y comisuras de la boca. Con los ojos se construye la caja de la cara EXACTAMENTE
    con las proporciones de captura_rostros.PROPORCIONES, así la CNN recibe recortes iguales a los de siempre.

Modelo: modelos/face_detection_yunet_2023mar.onnx
  https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
Prueba:  python deteccion_rapida.py          (cámara 0, muestra FPS y la caja; q para salir)
"""
import math
import os
import threading
import time

import cv2
import numpy as np

RUTA_YUNET = os.path.join("modelos", "face_detection_yunet_2023mar.onnx")
# En PROPORCIONES los ojos quedan en x ≈ 0.31 y 0.69 del ancho de la caja, a y ≈ 0.39 de su alto
OJO_X_IZQ, OJO_X_DER, OJO_Y = 0.31, 0.69, 0.39


class Camara:
    """cv2.VideoCapture en un hilo: leer() devuelve (n, cuadro) con el cuadro más reciente."""

    def __init__(self, indice=0, backend=cv2.CAP_ANY, ancho=640, alto=480, fps=30):
        self.cap = cv2.VideoCapture(indice, backend)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, ancho)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, alto)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        try:  # MJPG suele permitir 30 fps a 640×480 en webcams USB que en YUY2 bajan a 15
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        except Exception:  # noqa: BLE001
            pass
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cuadro, self.n, self.vivo, self.fallas = None, 0, True, 0
        self.fps_camara = 0.0
        self._cond = threading.Condition()
        self.hilo = threading.Thread(target=self._leer, daemon=True)
        if self.cap.isOpened():
            self.hilo.start()

    def isOpened(self):  # noqa: N802 (mismo nombre que VideoCapture)
        return self.cap.isOpened()

    def _leer(self):
        t0, k = time.time(), 0
        while self.vivo:
            ok, img = self.cap.read()
            if not ok:
                self.fallas += 1
                time.sleep(0.05)
                continue
            self.fallas = 0
            with self._cond:
                self.cuadro, self.n = img, self.n + 1
                self._cond.notify_all()
            k += 1
            if time.time() - t0 >= 1.0:
                self.fps_camara, k, t0 = k / (time.time() - t0), 0, time.time()

    def leer(self, ultimo_n=-1, espera=1.0):
        """Espera un cuadro más nuevo que ultimo_n (máx. `espera` s). Devuelve (n, cuadro) o (ultimo_n, None)."""
        with self._cond:
            if self.n == ultimo_n:
                self._cond.wait(espera)
            if self.cuadro is None or self.n == ultimo_n:
                return ultimo_n, None
            return self.n, self.cuadro.copy()

    def release(self):
        self.vivo = False
        if self.hilo.is_alive():
            self.hilo.join(timeout=1.0)
        self.cap.release()


class DetectorYuNet:
    def __init__(self, ruta=RUTA_YUNET, umbral=0.6, escala=0.5):
        if not hasattr(cv2, "FaceDetectorYN"):
            raise RuntimeError("tu OpenCV no trae FaceDetectorYN (necesitas opencv ≥ 4.8)")
        if not os.path.exists(ruta):
            raise FileNotFoundError(f"no encuentro {ruta}")
        self.escala = float(escala)
        self.det = cv2.FaceDetectorYN.create(ruta, "", (320, 240), float(umbral), 0.3, 50)
        self.tam = None
        self.ultimo = None  # (x, y, w, h, puntaje, puntos)

    def detectar(self, img):
        """Devuelve la caja (x, y, w, h) estilo captura_rostros para la cara más grande, o None.
        En self.ultimo quedan el puntaje, los 5 puntos y el ángulo de los ojos."""
        H, W = img.shape[:2]
        peq = cv2.resize(img, None, fx=self.escala, fy=self.escala, interpolation=cv2.INTER_AREA) if self.escala != 1 else img
        if peq.ndim == 2:
            peq = cv2.cvtColor(peq, cv2.COLOR_GRAY2BGR)
        h, w = peq.shape[:2]
        if self.tam != (w, h):
            self.det.setInputSize((w, h))
            self.tam = (w, h)
        _, caras = self.det.detect(peq)
        if caras is None or not len(caras):
            self.ultimo = None
            return None
        c = max(caras, key=lambda f: f[2] * f[3]) / self.escala
        c[14] *= self.escala  # el puntaje no se escala
        return self.caja_desde_puntos(c, W, H)

    def caja_desde_puntos(self, c, W, H):
        (ax, ay), (bx, by) = (c[4], c[5]), (c[6], c[7])
        if ax > bx:
            (ax, ay), (bx, by) = (bx, by), (ax, ay)
        d = math.hypot(bx - ax, by - ay)
        if d < 8:  # ojos no fiables: se usa la caja de YuNet tal cual
            x, y, w, h = [int(v) for v in c[:4]]
        else:
            lado = d / (OJO_X_DER - OJO_X_IZQ)
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            x = int(round(cx - lado / 2))
            y = int(round(cy - OJO_Y * lado))
            w = h = int(round(lado))
        x, y = max(0, x), max(0, y)
        w, h = min(w, W - x), min(h, H - y)
        if w < 20 or h < 20:
            self.ultimo = None
            return None
        angulo = math.degrees(math.atan2(by - ay, bx - ax))
        self.ultimo = {"puntaje": float(c[14]), "puntos": c[4:14].reshape(5, 2).astype(int).tolist(), "angulo": angulo}
        return (x, y, w, h)


if __name__ == "__main__":
    cam = Camara(0, cv2.CAP_MSMF if os.name == "nt" else cv2.CAP_ANY)
    if not cam.isOpened():
        raise SystemExit("No se pudo abrir la cámara 0")
    det = DetectorYuNet()
    n, t0, k, fps = -1, time.time(), 0, 0.0
    while True:
        n, img = cam.leer(n)
        if img is None:
            continue
        t = time.perf_counter()
        caja = det.detectar(img)
        ms = (time.perf_counter() - t) * 1000
        if caja:
            x, y, w, h = caja
            cv2.rectangle(img, (x, y), (x + w, y + h), (111, 214, 196), 2)
            for px, py in det.ultimo["puntos"]:
                cv2.circle(img, (px, py), 3, (93, 201, 244), -1)
        k += 1
        if time.time() - t0 >= 1:
            fps, k, t0 = k / (time.time() - t0), 0, time.time()
        cv2.putText(img, f"{fps:.1f} fps (camara {cam.fps_camara:.0f}) · YuNet {ms:.1f} ms", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (111, 214, 196), 2)
        cv2.imshow("DESOFI · deteccion rapida", img)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cam.release()
    cv2.destroyAllWindows()
