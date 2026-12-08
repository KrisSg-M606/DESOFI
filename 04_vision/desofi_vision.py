"""DESOFÍ · App de visión completa: cámara → rostro → CNN de ojos y boca → indicadores → motor difuso → ESP32.

Cada cuadro:
  1. Detecta el rostro con el detector HOG + SVM propio (o usa la guía fija con --sin-detector).
  2. Recorta ojos y boca con las MISMAS proporciones de captura_rostros.py.
  3. CNN de ojos (32 x 32) → abierto / cerrado.  CNN de bocas (48 x 48) → cerrada / bostezo / hablando.
  4. Indicadores: PERCLOS (60 s), parpadeos por minuto, bostezos en 5 min y cierre más largo en 30 s.
  5. Motor difuso R1–R9 → fatiga 0–100 (y el árbol de decisión en paralelo, para comparar).
  6. Envía la fatiga a la ESP32 por USB (--serial COM5) con el protocolo JSON de desofi_enlace.py y guarda un CSV.
  7. (4 dic) Reconoce la voz: al soltar HABLAR la ESP32 manda el audio y aquí se reconoce con Google + Vosk
     (reconocedor_voz.py). Se apaga con --voz-pc off; sin internet queda solo Vosk; sin PC, la ESP32 usa su modelo.

Uso:
  python desofi_vision.py --detector detector_rostro_v1.svm --cnn-ojos modelos/cnn_ojos_v1.keras
  python desofi_vision.py ... --cnn-bocas modelos/cnn_bocas_v1.keras --serial COM5
  python desofi_vision.py --sin-detector --cnn-ojos ...          (sin detector: centra la cara en la guía)
  python desofi_vision.py ... --video D:/DESOFI_datos/dataset_vision/cristian/videos/xxx.mp4 --registro prueba.csv

Teclas: q salir · p pausa el envío a la ESP32 · s captura de pantalla
Requiere desofi_enlace.py en la misma carpeta (copia de 03_firmware/DESOFI_banco_pruebas/pc) solo si usas --serial.
"""
import argparse
import collections
import csv
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import cv2
import numpy as np

from captura_rostros import PROPORCIONES, caja_rostro, sub_caja
from motor_difuso import arbol_decision, estado_de, evaluar

ESCALA = 0.5          # igual que entrenar_detector.py
UMBRAL_CERRADO = 0.35  # p(abierto) por debajo de esto = se cierran (3 dic: antes 0.5)
UMBRAL_ABIERTO = 0.5   # y por arriba de esto = se vuelven a abrir (histéresis)
# 3 dic: con lentes, la CNN de ojos da muchos valores entre 0.4 y 0.6 con los ojos ABIERTOS. Con un solo
# umbral de 0.5 eso se contaba como parpadeos (hasta 80/min) y la fatiga subía a «alerta» sin motivo.
# Con la histéresis los cierres de verdad (p < 0.3) siguen contando igual.
UMBRAL_BOSTEZO = 0.6  # p(bostezo) por encima de esto = boca de bostezo
BOSTEZO_MIN_S = 1.0   # un bostezo cuenta si la boca se mantiene así al menos 1 s
PARPADEO_MAX_S = 0.5  # un cierre más corto que esto es un parpadeo; más largo es un cierre
CLASES_BOCA = ["cerrada", "bostezo", "hablando"]
CALENTAMIENTO_S = 5.0  # segundos de datos antes de empezar a evaluar (evita PERCLOS 100 % con un solo cuadro)


# 3 dic: detector más tolerante. Con la cabeza ladeada 15° el detector HOG solo encontraba la cara 0 % de las
# veces (medido con las fotos de cristian_habitacion); probando también la imagen girada ±15° y a dos tamaños
# la encuentra 100 % a ±15–20°, con 0 falsos en las fotos sin cara (_negativos). Además se conserva la última
# caja un momento (--mantener) para que un cuadro fallido no apague todo.
def _girar(img, ang):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), ang, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE), M


def detectar_rostro(det, gris, umbral=-0.2, anchos=(320, 400, 480), angulos=(0, 15, -15)):
    """Prueba la imagen derecha y girada ±15° a 320 px de ancho (como se entrenó) y, si no encuentra la cara,
    a 400 y 480 px (cara más lejos o distinta a las del entrenamiento: con lentes, otra persona).
    Devuelve (x, y, w, h) en la imagen original, o None."""
    H, W = gris.shape[:2]
    for ancho in anchos:
        f = ancho / float(W)
        peq = cv2.resize(gris, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        for ang in angulos:
            img, M = _girar(peq, ang) if ang else (peq, None)
            if hasattr(det, "run"):
                rects, puntajes, _ = det.run(img, 0, umbral)
            else:  # simple_object_detector (sin umbral ajustable)
                rects, puntajes = det(img, 0), []
            if len(rects):
                k = int(np.argmax(puntajes)) if len(puntajes) else max(range(len(rects)), key=lambda i: rects[i].area())
                r = rects[k]
                cx, cy = (r.left() + r.right()) / 2.0, (r.top() + r.bottom()) / 2.0
                if M is not None:  # el centro regresa a la imagen sin girar
                    Mi = cv2.invertAffineTransform(M)
                    cx, cy = Mi[0, 0] * cx + Mi[0, 1] * cy + Mi[0, 2], Mi[1, 0] * cx + Mi[1, 1] * cy + Mi[1, 2]
                w, h = r.width(), r.height()
                return (int(round((cx - w / 2.0) / f)), int(round((cy - h / 2.0) / f)), int(round(w / f)), int(round(h / f)))
    return None


def preparar(recorte, tam):
    """Igual que preparar_ojos.py / preparar_bocas.py: grises, tam x tam, histograma ecualizado."""
    if recorte is None or recorte.size == 0:
        return None
    gris = cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY) if recorte.ndim == 3 else recorte
    return cv2.equalizeHist(cv2.resize(gris, (tam, tam), interpolation=cv2.INTER_AREA))


class Indicadores:
    """Lleva las ventanas de tiempo y calcula las cuatro entradas del motor difuso."""

    def __init__(self):
        self.ojos = collections.deque()      # (t, cerrado)
        self.cierres = collections.deque()   # (t_fin, duración) de cada cierre terminado
        self.bostezos = collections.deque()  # t de cada bostezo
        self.inicio_cierre = None
        self.inicio_bostezo = None
        self.bostezo_contado = False
        self.t0 = None

    def actualizar(self, t, cerrado, bostezo):
        if self.t0 is None:
            self.t0 = t
        if cerrado is None:
            # Sin rostro (o bostezando): no se sabe cómo están los ojos. Se descarta el cierre en curso
            # para que no crezca sin fin (antes daba «cierres» de 40 s al salir de cuadro).
            self.inicio_cierre = None
        else:
            self.ojos.append((t, cerrado))
            if cerrado and self.inicio_cierre is None:
                self.inicio_cierre = t
            elif not cerrado and self.inicio_cierre is not None:
                self.cierres.append((t, t - self.inicio_cierre))
                self.inicio_cierre = None
        if bostezo:
            if self.inicio_bostezo is None:
                self.inicio_bostezo, self.bostezo_contado = t, False
            elif not self.bostezo_contado and t - self.inicio_bostezo >= BOSTEZO_MIN_S:
                self.bostezos.append(t)
                self.bostezo_contado = True
        else:
            self.inicio_bostezo = None
        while self.ojos and t - self.ojos[0][0] > 60:
            self.ojos.popleft()
        while self.cierres and t - self.cierres[0][0] > 60:
            self.cierres.popleft()
        while self.bostezos and t - self.bostezos[0] > 300:
            self.bostezos.popleft()

    def valores(self, t):
        perclos = 100.0 * sum(c for _, c in self.ojos) / len(self.ojos) if self.ojos else 0.0
        ventana = min(60.0, max(10.0, t - (self.t0 or t)))  # al inicio, extrapola con al menos 10 s
        parpadeos = sum(1 for _, d in self.cierres if 0.05 <= d < PARPADEO_MAX_S) * 60.0 / ventana
        recientes = [d for tf, d in self.cierres if t - tf <= 30]
        if self.inicio_cierre is not None:
            recientes.append(t - self.inicio_cierre)
        return {"perclos": round(perclos, 1), "parpadeos": round(parpadeos, 1),
                "bostezos": len(self.bostezos), "cierre_max": round(max(recientes, default=0.0), 2)}


class Enlace:
    """Usa el enlace oficial del banco de pruebas (desofi_enlace.py): JSON por línea + latido cada 2 s.
    Envía {"t":"estado","nivel":..,"perclos":..,"bostezos":..,"sesion":..} y {"t":"rostro","presente":..}."""

    def __init__(self, puerto, baudios, reconocedor=None):
        from desofi_enlace import EnlaceDESOFI
        # 3 dic: antes era una lista que leer() reemplazaba por otra nueva, pero el hilo del enlace seguía
        # agregando a la VIEJA: solo se veían las primeras 2 líneas de la ESP32 y nunca las de «# voz: …».
        # La cola (deque) es la misma siempre y append/popleft son seguros entre hilos.
        self.recibidos = collections.deque()
        self.voz = collections.deque()  # 4 dic: resultados del reconocedor de voz de la PC
        self.reconocedor = reconocedor
        # la ESP32 manda el audio solo mientras ve {"voz_pc":1} en el latido
        extra = {"voz_pc": 1} if reconocedor is not None and reconocedor.disponible else None
        self.e = EnlaceDESOFI(puerto, baudios, al_recibir=self._al_recibir, al_texto=self.recibidos.append, extra_latido=extra)
        self.ultimo_n, self.ultimo_rostro, self.t_envio, self.t_inicio = None, None, 0.0, None

    def _al_recibir(self, msg):
        # El audio (≈ 100 KB de base64) no se imprime: se reconoce en otro hilo y se responde a la ESP32
        if isinstance(msg, dict) and msg.get("t") == "audio":
            if self.reconocedor is not None and self.reconocedor.disponible:
                self.reconocedor.atender_audio(msg, self.e.enviar, log=self.voz.append)
            else:
                self.voz.append("VOZ PC: llegó audio, pero no hay motor de voz (05_voz\\9_instalar_voz_pc.bat)")
            return
        self.recibidos.append(msg)

    def enviar(self, t, fatiga, rostro, perclos=0.0, bostezos=0):
        if self.t_inicio is None:
            self.t_inicio = t
        if rostro != self.ultimo_rostro:
            self.e.rostro(rostro)
            self.ultimo_rostro = rostro
        n = int(round(fatiga))
        if rostro and (self.ultimo_n is None or abs(n - self.ultimo_n) >= 2 or t - self.t_envio >= 2.0):
            self.e.estado(nivel=n, perclos=perclos / 100.0, bostezos=bostezos, sesion=t - self.t_inicio)
            self.ultimo_n, self.t_envio = n, t

    def leer(self):
        nuevos = []
        while self.recibidos:
            nuevos.append(self.recibidos.popleft())
        return nuevos

    def leer_voz(self):
        nuevos = []
        while self.voz:
            nuevos.append(self.voz.popleft())
        return nuevos

    def cerrar(self):
        self.e.cerrar()


class VozPC:
    """3 dic: mientras llega el amplificador nuevo, las frases de DESOFÍ suenan por las bocinas de la laptop.
    La ESP32 avisa cada frase con «# voz: «texto»»; aquí se busca su WAV en voz_pc/ y se reproduce sin bloquear."""

    def __init__(self, carpeta):
        import json
        self.carpeta, self.ws, self.mapa = carpeta, None, {}
        try:
            with open(os.path.join(carpeta, "frases.json"), encoding="utf-8") as f:
                self.mapa = json.load(f)
            import winsound  # viene con Python en Windows
            self.ws = winsound
        except (OSError, ValueError, ImportError):
            pass

    def escuchar(self, linea):
        if not self.ws or not isinstance(linea, str) or not linea.startswith("# voz: «"):
            return
        archivo = self.mapa.get(linea[len("# voz: «"):].strip().rstrip("»").strip())
        if archivo:
            self.ws.PlaySound(os.path.join(self.carpeta, archivo), self.ws.SND_FILENAME | self.ws.SND_ASYNC)


def dibujar(vista, caja, ojos_cajas, boca_caja, estado_ojos, clase_boca, ind, fatiga, f_arbol, pausa, fps):
    h, w = vista.shape[:2]
    if caja is not None:
        x, y, cw, ch = caja
        cv2.rectangle(vista, (x, y), (x + cw, y + ch), (0, 200, 255), 2)
        color_ojo = (0, 0, 255) if estado_ojos == "cerrados" else (0, 220, 0)
        for (x0, y0, x1, y1) in ojos_cajas:
            cv2.rectangle(vista, (x0, y0), (x1, y1), color_ojo, 1)
        if boca_caja:
            x0, y0, x1, y1 = boca_caja
            cv2.rectangle(vista, (x0, y0), (x1, y1), (0, 0, 255) if clase_boca == "bostezo" else (255, 160, 0), 1)
    else:
        cv2.putText(vista, "SIN ROSTRO", (w // 2 - 80, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
    cv2.rectangle(vista, (0, 0), (w, 92), (0, 0, 0), -1)
    lineas = [
        f"ojos: {estado_ojos or '-':8s} boca: {clase_boca or '-':8s} {fps:4.1f} fps {'| ENVIO EN PAUSA' if pausa else ''}",
        f"PERCLOS {ind['perclos']:5.1f}%  parpadeos {ind['parpadeos']:4.1f}/min  bostezos {ind['bostezos']}/5min  cierre max {ind['cierre_max']:.1f}s",
        f"FATIGA difuso {fatiga:5.1f} ({estado_de(fatiga)})   arbol {f_arbol:4.0f} ({estado_de(f_arbol)})",
    ]
    for i, texto in enumerate(lineas):
        cv2.putText(vista, texto, (8, 22 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)
    color = (0, 200, 0) if fatiga < 35 else (0, 220, 255) if fatiga < 60 else (0, 140, 255) if fatiga < 80 else (0, 0, 255)
    cv2.rectangle(vista, (8, h - 22), (8 + int((w - 16) * fatiga / 100), h - 8), color, -1)
    cv2.rectangle(vista, (8, h - 22), (w - 8, h - 8), (255, 255, 255), 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--detector", default="detector_rostro_v1.svm")
    ap.add_argument("--sin-detector", action="store_true", help="usa la guía fija de captura_rostros.py en vez del detector")
    ap.add_argument("--cnn-ojos", default="modelos/cnn_ojos_v1.keras")
    ap.add_argument("--cnn-bocas", help="modelos/cnn_bocas_v1.keras (opcional)")
    ap.add_argument("--camara", type=int, default=0)
    ap.add_argument("--video", help="usar un video en lugar de la cámara (el tiempo sale de los cuadros del video)")
    ap.add_argument("--serial", help="puerto de la ESP32, p. ej. COM5")
    ap.add_argument("--baudios", type=int, default=115200)
    ap.add_argument("--registro", help="CSV con los indicadores y la fatiga cada 0.5 s")
    ap.add_argument("--sin-ventana", action="store_true")
    ap.add_argument("--cuadros", type=int, default=0, help="pruebas: termina después de N cuadros")
    # 3 dic: con el detector reentrenado (fotos de hoy con lentes) el umbral 0 encuentra todo y da 0 falsos en 44 fotos sin cara
    ap.add_argument("--umbral", type=float, default=0.0, help="detector: más negativo = encuentra más caras (y más falsos)")
    ap.add_argument("--mantener", type=float, default=1.0, help="segundos que se conserva la última cara si un cuadro falla")
    ap.add_argument("--sin-voz-pc", action="store_true", help="no reproducir las frases en la laptop (cuando la bocina de DESOFÍ ya sirva)")
    ap.add_argument("--voz-pc", choices=["auto", "google", "vosk", "off"], default="auto",
                    help="reconocer la voz en la laptop: auto = Google + Vosk (lo que esté instalado) · off = solo la ESP32")
    ap.add_argument("--modelo-vosk", help="carpeta del modelo de Vosk (por omisión C:\\DESOFI\\modelos\\vosk-model-small-es-0.42)")
    a = ap.parse_args()

    import tensorflow as tf
    det = None
    if not a.sin_detector:
        import dlib
        if not os.path.exists(a.detector):
            raise SystemExit(f"No existe {a.detector}. Entrena el detector o usa --sin-detector.")
        try:
            det = dlib.fhog_object_detector(a.detector)  # permite ajustar el umbral con run()
        except Exception:  # noqa: BLE001
            det = dlib.simple_object_detector(a.detector)
    if not os.path.exists(a.cnn_ojos):
        raise SystemExit(f"No existe {a.cnn_ojos}. Entrena la CNN de ojos primero.")
    cnn_ojos = tf.keras.models.load_model(a.cnn_ojos)
    cnn_bocas = tf.keras.models.load_model(a.cnn_bocas) if a.cnn_bocas else None
    reco = None
    if a.serial and a.voz_pc != "off":
        try:
            from reconocedor_voz import Reconocedor
            reco = Reconocedor(a.voz_pc, a.modelo_vosk)
            for aviso in reco.avisos:
                print("Voz PC: " + aviso)
            print("Voz PC: " + (f"reconozco los comandos con {reco.describir()}" if reco.disponible else
                                "sin motores; la ESP32 usa su propio modelo (corre 05_voz\\9_instalar_voz_pc.bat)"))
        except Exception as e:  # noqa: BLE001  — la voz nunca debe impedir que abra la visión
            print(f"Voz PC: no se pudo iniciar ({e}); la ESP32 usa su propio modelo")
            reco = None
    enlace = Enlace(a.serial, a.baudios, reco) if a.serial else None
    voz_pc = None if a.sin_voz_pc else VozPC(os.path.join(os.path.dirname(os.path.abspath(__file__)), "voz_pc"))
    if voz_pc and voz_pc.ws and enlace:
        print("Las frases de DESOFÍ también suenan por la laptop (--sin-voz-pc para apagarlo)")

    cap = cv2.VideoCapture(a.video if a.video else a.camara)
    if not a.video:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not cap.isOpened():
        raise SystemExit("No se pudo abrir la cámara o el video.")
    fps_video = cap.get(cv2.CAP_PROP_FPS) or 30

    ind = Indicadores()
    historial = collections.deque(maxlen=3)
    registro = None
    if a.registro:
        registro = open(a.registro, "w", newline="", encoding="utf-8")
        reg = csv.writer(registro)
        reg.writerow(["t", "rostro", "p_abierto", "boca", "perclos", "parpadeos", "bostezos", "cierre_max",
                      "fatiga_difuso", "estado_difuso", "fatiga_arbol", "estado_arbol"])
    n, pausa, t_eval, t_fps, fps, n_fps, shot = 0, False, -1.0, time.time(), 0.0, 0, 0
    fatiga, f_arbol, valores = 0.0, 0.0, ind.valores(0)
    ultima_caja, t_ultima, ojos_cerrados = None, -1e9, False
    print("q = salir · p = pausar envío · s = captura")
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                break
            n += 1
            t = n / fps_video if a.video else time.time()
            gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            caja = None
            if det is not None:
                caja = detectar_rostro(det, gris, a.umbral)
                if caja is not None:
                    ultima_caja, t_ultima = caja, t
                elif ultima_caja is not None and t - t_ultima <= a.mantener:
                    caja = ultima_caja  # un cuadro fallido no apaga todo
            else:
                caja = caja_rostro(img.shape[1], img.shape[0])

            ojos_cajas, boca_caja, estado_ojos, clase_boca, p_abierto, cerrado, bostezo = [], None, None, None, None, None, False
            if caja is None:
                historial.clear()
            else:
                ojos_cajas = [sub_caja(caja, PROPORCIONES[k]) for k in ("ojo_izq", "ojo_der")]
                lote = [preparar(img[max(0, y0):y1, max(0, x0):x1], 32) for x0, y0, x1, y1 in ojos_cajas]
                lote = [o for o in lote if o is not None]
                if lote:
                    p_crudo = float(cnn_ojos(np.stack(lote)[..., None].astype("float32"), training=False).numpy().mean())
                    historial.append(p_crudo)
                    p_abierto = float(np.median(historial))  # mediana de 3 cuadros: quita parpadeos falsos de 1 cuadro
                    cerrado = p_abierto < (UMBRAL_ABIERTO if ojos_cerrados else UMBRAL_CERRADO)
                    ojos_cerrados = cerrado
                    estado_ojos = "cerrados" if cerrado else "abiertos"
                if cnn_bocas is not None:
                    boca_caja = sub_caja(caja, PROPORCIONES["boca"])
                    x0, y0, x1, y1 = boca_caja
                    b = preparar(img[max(0, y0):y1, max(0, x0):x1], 48)
                    if b is not None:
                        probs = cnn_bocas(b[None, ..., None].astype("float32"), training=False).numpy()[0]
                        clase_boca = CLASES_BOCA[int(probs.argmax())]
                        bostezo = probs[1] >= UMBRAL_BOSTEZO
                        if bostezo:
                            cerrado = None  # al bostezar se entrecierran los ojos: no cuenta para PERCLOS
            ind.actualizar(t, cerrado, bostezo)

            if t - t_eval >= 0.5 and ind.t0 is not None and t - ind.t0 >= CALENTAMIENTO_S:
                t_eval = t
                valores = ind.valores(t)
                fatiga = evaluar(**valores)
                f_arbol = arbol_decision(**valores)
                if enlace and not pausa:
                    enlace.enviar(t, fatiga, caja is not None, valores["perclos"], valores["bostezos"])
                if registro:
                    reg.writerow([round(t, 2), int(caja is not None), None if p_abierto is None else round(p_abierto, 3),
                                  clase_boca, valores["perclos"], valores["parpadeos"], valores["bostezos"],
                                  valores["cierre_max"], fatiga, estado_de(fatiga), f_arbol, estado_de(f_arbol)])
            if enlace:
                for linea in enlace.leer():
                    print("ESP32:", linea)
                    if voz_pc:
                        voz_pc.escuchar(linea)
                for linea in enlace.leer_voz():
                    print(linea)

            n_fps += 1
            if time.time() - t_fps >= 1.0:
                fps, n_fps, t_fps = n_fps / (time.time() - t_fps), 0, time.time()
            if not a.sin_ventana:
                vista = img.copy()
                dibujar(vista, caja, ojos_cajas, boca_caja, estado_ojos, clase_boca, valores, fatiga, f_arbol, pausa, fps)
                cv2.imshow("DESOFI vision", vista)
                k = cv2.waitKey(1) & 0xFF
                if k == ord("q") or cv2.getWindowProperty("DESOFI vision", cv2.WND_PROP_VISIBLE) < 1:
                    break
                if k == ord("p"):
                    pausa = not pausa
                if k == ord("s"):
                    shot += 1
                    cv2.imwrite(f"desofi_vision_{shot:02d}.png", vista)
            if a.cuadros and n >= a.cuadros:
                break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        cv2.destroyAllWindows()
        if registro:
            registro.close()
        if enlace:
            enlace.cerrar()
    print(f"{n} cuadros procesados. Última fatiga: {fatiga:.1f} ({estado_de(fatiga)})")


if __name__ == "__main__":
    main()
