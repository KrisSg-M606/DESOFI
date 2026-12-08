"""DESOFÍ · Captura del dataset propio de rostros, ojos y boca (webcam).

Pone una guía en pantalla: tú acomodas la cara dentro del óvalo y el programa
guarda ráfagas de fotos ya etiquetadas. Como la cara está siempre dentro de la
guía, cada foto sale con su caja del rostro anotada (para entrenar el detector
HOG + SVM con dlib) y con los recortes de ojos y boca (para las CNN).
No usa ningún modelo preentrenado: solo OpenCV para la cámara y el dibujo.

Uso:
  python captura_rostros.py --persona diego
  python captura_rostros.py --persona cristian --camara 1 --rafaga 40

Teclas (en la ventana de la cámara):
  1  ojos ABIERTOS, boca cerrada      → ojos/abiertos  + boca/cerrada
  2  ojos CERRADOS, boca cerrada      → ojos/cerrados  + boca/cerrada
  3  BOSTEZO                          → boca/bostezo
  4  HABLANDO, ojos abiertos          → ojos/abiertos  + boca/hablando
  g  muestra u oculta la guía de ojos y boca
  e  marca un evento en el video (p. ej. un bostezo o cabeceo real); solo con --grabar-video
  q  salir (el índice y las anotaciones también se guardan después de cada ráfaga)
Cada tecla da 3 s para acomodarse y luego guarda una ráfaga (30 fotos a 5 por segundo).

Video: con --grabar-video también graba toda la sesión (sin guía dibujada) en videos/ y
guarda en un CSV en qué cuadros empieza y termina cada modo. Sirve para volver a extraer
fotos después con otras proporciones o para evaluar la detección de fatiga en secuencias.
  python captura_rostros.py --persona diego --grabar-video
  python captura_rostros.py --persona diego --grabar-video --carpeta E:/DESOFI_datos/dataset_vision

Limpieza: después de borrar a mano las fotos malas de rostros/, corre
  python captura_rostros.py --persona diego --limpiar
para quitarlas del índice y de las anotaciones (y borrar sus recortes).
Requiere:  pip install opencv-python numpy
"""
import argparse
import csv
import datetime
import os
import time

import cv2
import numpy as np

# Proporciones de la guía respecto a la imagen y de ojos/boca respecto a la caja del rostro.
# La app de visión debe recortar con ESTAS MISMAS proporciones a partir de la caja que dé el detector.
GUIA = {"ancho": 0.34, "alto_rel": 1.28, "arriba": 0.14}
PROPORCIONES = {
    "ojo_izq": (0.16, 0.28, 0.46, 0.50),  # (x0, y0, x1, y1) en fracciones de la caja del rostro
    "ojo_der": (0.54, 0.28, 0.84, 0.50),
    "boca": (0.25, 0.66, 0.75, 0.92),
}
MODOS = {
    "1": ("abiertos", "abiertos", "cerrada"),
    "2": ("cerrados", "cerrados", "cerrada"),
    "3": ("bostezo", None, "bostezo"),
    "4": ("hablando", "abiertos", "hablando"),
}
NITIDEZ_MIN = 40.0      # varianza del laplaciano: menos = foto movida
BRILLO_MIN, BRILLO_MAX = 40, 215


def caja_rostro(w, h):
    fw = int(GUIA["ancho"] * w)
    fh = int(fw * GUIA["alto_rel"])
    x = (w - fw) // 2
    y = int(GUIA["arriba"] * h)
    return x, y, fw, fh


def sub_caja(caja, prop):
    x, y, w, h = caja
    x0, y0, x1, y1 = prop
    return int(x + x0 * w), int(y + y0 * h), int(x + x1 * w), int(y + y1 * h)


def iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    return inter / float(aw * ah + bw * bh - inter)


def consejo(det_caja, guia):
    """Dice cómo moverse para que la cara coincida con la guía."""
    if det_caja is None:
        return "NO VEO TU CARA"
    dx, dy, dw, _ = det_caja
    gx, gy, gw, gh = guia
    if dw > gw * 1.18:
        return "ALEJATE UN POCO"
    if dw < gw * 0.82:
        return "ACERCATE UN POCO"
    cy, gcy = dy + det_caja[3] / 2, gy + gh / 2
    if cy > gcy + gh * 0.10:
        return "SUBE LA CARA (o baja la camara)"
    if cy < gcy - gh * 0.10:
        return "BAJA LA CARA"
    cx, gcx = dx + dw / 2, gx + gw / 2
    if abs(cx - gcx) > gw * 0.10:
        return "CENTRA LA CARA"
    return "OK"


def calidad(gris):
    return float(cv2.Laplacian(gris, cv2.CV_64F).var()), float(gris.mean())


def guardar_xml(filas, ruta):
    """Anotaciones en el formato de dlib (imglab) para train_simple_object_detector."""
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("<?xml version='1.0' encoding='UTF-8'?>\n<dataset>\n<name>DESOFI rostros</name>\n<images>\n")
        for r in filas:
            f.write(f"  <image file='{os.path.basename(r['archivo'])}'>"
                    f"<box top='{r['y']}' left='{r['x']}' width='{r['w']}' height='{r['h']}'/></image>\n")
        f.write("</images>\n</dataset>\n")


def guardar_indice(filas, base):
    """Guarda indice.csv y anotaciones.xml. Se llama después de cada ráfaga y al salir."""
    with open(os.path.join(base, "indice.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["archivo", "modo", "x", "y", "w", "h", "fecha", "nitidez", "brillo"])
        w.writeheader()
        w.writerows(filas)
    guardar_xml(filas, os.path.join(base, "rostros", "anotaciones.xml"))


def guardar_segmentos(segmentos, ruta, fps):
    """CSV con el modo y los cuadros de inicio y fin de cada ráfaga (o de cada evento marcado con e)."""
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["modo", "cuadro_inicio", "cuadro_fin", "seg_inicio", "seg_fin"])
        for m, c0, c1 in segmentos:
            w.writerow([m, c0, c1, round(c0 / fps, 2), round(c1 / fps, 2)])


def limpiar(base):
    """Quita del índice las fotos de rostros/ que se borraron a mano y borra sus recortes."""
    ruta_csv = os.path.join(base, "indice.csv")
    if not os.path.exists(ruta_csv):
        raise SystemExit(f"No existe {ruta_csv}: primero captura fotos.")
    with open(ruta_csv, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    vivas, quitadas, recortes = [], 0, 0
    for r in filas:
        archivo = r["archivo"].replace("\\", "/")
        if os.path.exists(os.path.join(base, archivo)):
            vivas.append(r)
            continue
        quitadas += 1
        stem = os.path.splitext(os.path.basename(archivo))[0]
        for sub in ["ojos/abiertos", "ojos/cerrados", "boca/cerrada", "boca/bostezo", "boca/hablando"]:
            for suf in ("_izq.png", "_der.png", "_boca.png"):
                ruta = os.path.join(base, sub, stem + suf)
                if os.path.exists(ruta):
                    os.remove(ruta)
                    recortes += 1
    guardar_indice(vivas, base)
    print(f"Limpieza: {quitadas} fotos quitadas del índice, {recortes} recortes borrados, {len(vivas)} fotos quedan.")
    for sub in ["ojos/abiertos", "ojos/cerrados", "boca/cerrada", "boca/bostezo", "boca/hablando"]:
        print(f"  {sub:15s} {len(os.listdir(os.path.join(base, sub))):5d} recortes")


def main():
    ap = argparse.ArgumentParser(description="Captura del dataset de rostros de DESOFÍ")
    ap.add_argument("--persona", required=True)
    ap.add_argument("--camara", type=int, default=0)
    ap.add_argument("--carpeta", default="dataset_vision")
    ap.add_argument("--fps", type=float, default=5.0, help="fotos por segundo durante la ráfaga")
    ap.add_argument("--rafaga", type=int, default=30, help="fotos por ráfaga")
    ap.add_argument("--video", help="usar un video en lugar de la cámara (pruebas)")
    ap.add_argument("--auto", help="pruebas: secuencia de modos sin teclado, p. ej. 1,2,3,4")
    ap.add_argument("--sin-ventana", action="store_true", help="pruebas: no abre ventana")
    ap.add_argument("--limpiar", action="store_true", help="quita del índice las fotos borradas a mano")
    ap.add_argument("--grabar-video", action="store_true", help="graba también la sesión completa en video")
    ap.add_argument("--fps-video", type=float, default=15.0, help="cuadros por segundo del video grabado")
    ap.add_argument("--detector-guia", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos", "detector_rostro_v1.svm"),
                    help="detector para revisar que la cara coincida con la guía (si no existe, no se revisa)")
    a = ap.parse_args()
    fdet = None
    if a.detector_guia and os.path.exists(a.detector_guia):
        import dlib
        fdet = dlib.fhog_object_detector(a.detector_guia)
        print(f"Revisando la alineación con {a.detector_guia}: solo se guardan fotos con la cara dentro de la guía.")

    base = os.path.join(a.carpeta, a.persona)
    for sub in ["rostros", "ojos/abiertos", "ojos/cerrados", "boca/cerrada", "boca/bostezo", "boca/hablando"]:
        os.makedirs(os.path.join(base, sub), exist_ok=True)
    if a.limpiar:
        limpiar(base)
        return
    ruta_csv = os.path.join(base, "indice.csv")
    filas = []
    if os.path.exists(ruta_csv):
        with open(ruta_csv, encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
    n = len(filas)
    cuenta = {m[0]: sum(1 for r in filas if r["modo"] == m[0]) for m in MODOS.values()}

    cap = cv2.VideoCapture(a.video if a.video else a.camara)
    if not a.video:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not cap.isOpened():
        raise SystemExit("No se pudo abrir la cámara. Prueba con --camara 1 o revisa los permisos de Windows.")

    auto = a.auto.split(",") if a.auto else []
    modo, t_inicio, guardadas, rechazadas, ver_guia = None, 0.0, 0, 0, True
    t_ultima, cuadro_i = 0.0, 0
    det_caja, alineada, desalineadas = None, True, 0
    espera = 0.0 if a.auto else 3.0
    # --- video de la sesión (opcional) ---
    vw, vid_n, t_vid, seg_ini, segmentos, ruta_seg = None, 0, -1.0, None, [], None
    if a.grabar_video:
        os.makedirs(os.path.join(base, "videos"), exist_ok=True)
        stem_v = f"{a.persona}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
        ruta_vid = os.path.join(base, "videos", stem_v + ".mp4")
        ruta_seg = os.path.join(base, "videos", stem_v + "_segmentos.csv")
        print(f"Grabando video en {ruta_vid} a {a.fps_video:.0f} cuadros/s. Tecla e = marcar evento.")
    print("Acomoda tu cara dentro del óvalo y presiona 1, 2, 3 o 4. q = salir.")
    print("(Haz clic sobre la ventana de la cámara antes de presionar las teclas.)")
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                break
            cuadro_i += 1
            ahora = cuadro_i / 30.0 if a.video else time.time()
            H, W = img.shape[:2]
            if a.grabar_video:
                if vw is None:
                    vw = cv2.VideoWriter(ruta_vid, cv2.VideoWriter_fourcc(*"mp4v"), a.fps_video, (W, H))
                    if not vw.isOpened():
                        raise SystemExit("No se pudo crear el video. Revisa que la carpeta exista y no tenga acentos.")
                if ahora - t_vid >= 1.0 / a.fps_video:
                    t_vid = ahora
                    vw.write(img)
                    vid_n += 1
            caja = caja_rostro(W, H)
            x, y, fw, fh = caja
            if fdet is not None and cuadro_i % 3 == 0:
                peque = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
                ds, sc, _ = fdet.run(peque, 0, -1.0)
                if len(ds):
                    d = ds[max(range(len(ds)), key=lambda i: sc[i])]
                    det_caja = (int(d.left() * 2), int(d.top() * 2), int(d.width() * 2), int(d.height() * 2))
                else:
                    det_caja = None
                alineada = consejo(det_caja, caja) == "OK"

            if modo is None and auto:
                modo, t_inicio, guardadas = auto.pop(0), ahora, 0
            # --- ráfaga ---
            if modo and ahora - t_inicio >= espera and ahora - t_ultima >= 1.0 / a.fps:
                t_ultima = ahora
                if seg_ini is None:
                    seg_ini = vid_n
                nombre_modo, ojos, boca = MODOS[modo]
                rostro = cv2.cvtColor(img[y:y + fh, x:x + fw], cv2.COLOR_BGR2GRAY)
                nit, bri = calidad(rostro)
                if fdet is not None and not alineada:
                    rechazadas += 1
                    desalineadas += 1
                elif nit < NITIDEZ_MIN or not BRILLO_MIN <= bri <= BRILLO_MAX:
                    rechazadas += 1
                else:
                    n += 1
                    stem = f"{a.persona}_{nombre_modo}_{n:05d}"
                    archivo = os.path.join("rostros", stem + ".jpg")
                    cv2.imwrite(os.path.join(base, archivo), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
                    if ojos:
                        for lado in ("ojo_izq", "ojo_der"):
                            x0, y0, x1, y1 = sub_caja(caja, PROPORCIONES[lado])
                            cv2.imwrite(os.path.join(base, "ojos", ojos, f"{stem}_{lado[-3:]}.png"), img[y0:y1, x0:x1])
                    x0, y0, x1, y1 = sub_caja(caja, PROPORCIONES["boca"])
                    cv2.imwrite(os.path.join(base, "boca", boca, f"{stem}_boca.png"), img[y0:y1, x0:x1])
                    filas.append({"archivo": archivo, "modo": nombre_modo, "x": x, "y": y, "w": fw, "h": fh,
                                  "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
                                  "nitidez": round(nit, 1), "brillo": round(bri, 1)})
                    cuenta[nombre_modo] += 1
                    guardadas += 1
                if guardadas >= a.rafaga or rechazadas > 3 * a.rafaga:
                    print(f"  {nombre_modo}: +{guardadas} fotos ({rechazadas} rechazadas: {desalineadas} por cara fuera de la guía, "
                          f"{rechazadas - desalineadas} movidas u oscuras)")
                    desalineadas = 0
                    guardar_indice(filas, base)
                    if a.grabar_video:
                        segmentos.append((nombre_modo, seg_ini, vid_n))
                        guardar_segmentos(segmentos, ruta_seg, a.fps_video)
                    modo, rechazadas, seg_ini = None, 0, None
                    if a.auto and not auto:
                        break

            # --- dibujo (en espejo, para que sea natural acomodarse) ---
            if not a.sin_ventana:
                vista = cv2.flip(img, 1)
                xm = W - x - fw
                color = (60, 200, 255) if modo else (90, 220, 120)
                cv2.ellipse(vista, (xm + fw // 2, y + fh // 2), (fw // 2, fh // 2), 0, 0, 360, color, 2)
                if ver_guia:
                    for prop in PROPORCIONES.values():
                        x0, y0, x1, y1 = sub_caja((xm, y, fw, fh), prop)
                        cv2.rectangle(vista, (x0, y0), (x1, y1), (200, 200, 200), 1)
                if fdet is not None:
                    msg_al = consejo(det_caja, caja)
                    col_al = (90, 220, 120) if msg_al == "OK" else (0, 0, 255)
                    if det_caja is not None:
                        dx_, dy_, dw_, dh_ = det_caja
                        cv2.rectangle(vista, (W - dx_ - dw_, dy_), (W - dx_, dy_ + dh_), col_al, 1)
                    cv2.putText(vista, msg_al, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, col_al, 2)
                texto = "  ".join(f"{k}:{v}" for k, v in cuenta.items())
                cv2.putText(vista, texto, (10, H - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
                if modo:
                    falta = espera - (ahora - t_inicio)
                    msg = f"{MODOS[modo][0].upper()}  " + (f"en {falta:.0f} s" if falta > 0 else f"{guardadas}/{a.rafaga}")
                    cv2.putText(vista, msg, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                else:
                    cv2.putText(vista, "1 abiertos  2 cerrados  3 bostezo  4 hablando  q salir", (10, 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
                cv2.imshow("DESOFI - captura", vista)
                k = cv2.waitKey(1) & 0xFF
                if k == ord("q"):
                    break
                if k == ord("g"):
                    ver_guia = not ver_guia
                if k == ord("e") and a.grabar_video:
                    segmentos.append(("evento", vid_n, vid_n))
                    guardar_segmentos(segmentos, ruta_seg, a.fps_video)
                    print(f"  evento marcado en el cuadro {vid_n} ({vid_n / a.fps_video:.1f} s)")
                if chr(k) in MODOS and modo is None:
                    modo, t_inicio, guardadas, rechazadas = chr(k), ahora, 0, 0
                if cv2.getWindowProperty("DESOFI - captura", cv2.WND_PROP_VISIBLE) < 1:
                    break  # cerraron la ventana con la X
    except KeyboardInterrupt:
        print("\nInterrumpido con Ctrl+C: guardando lo capturado...")
    finally:
        cap.release()
        if vw is not None:
            vw.release()
            guardar_segmentos(segmentos, ruta_seg, a.fps_video)
            print(f"Video: {vid_n} cuadros ({vid_n / a.fps_video:.0f} s) · {len(segmentos)} segmentos en {ruta_seg}")
        if not a.sin_ventana:
            cv2.destroyAllWindows()
        guardar_indice(filas, base)
    print(f"Listo: {len(filas)} fotos de {a.persona} en {base}  ·  " + ", ".join(f"{k} {v}" for k, v in cuenta.items()))


if __name__ == "__main__":
    main()
