"""DESOFÍ · Afina (fine-tuning) la CNN de ojos con TUS fotos, sin entrenar desde cero (7 dic 2026).

Por qué: la CNN se entrenó sobre todo con MRL (infrarrojo, otras personas). Con tus recortes de la webcam
(«Conóceme», aprendizaje en segundo plano y las dudosas que etiquetaste) el modelo aprende tu cara, tu luz
y tus lentes en 1–3 minutos, en vez de los ~20 min de reentrenar todo.

Cómo:
  1. Carga el modelo actual (el que usa la app) y congela los primeros bloques convolucionales y TODAS las
     BatchNormalization (con pocas fotos, recalcular sus estadísticas estropea el modelo).
  2. Entrena el último bloque + la capa final con tasa baja (1e-4) usando:
       - tus recortes: dataset_vision/<persona>*/ojos/{abiertos,cerrados}  (las de «_fondo» pesan la mitad,
         porque las etiquetó la propia CNN)
       - un «repaso» de 4 000 ojos públicos del .npz para que no olvide lo que ya sabía.
  3. Separa por TIEMPO: el 20 % más reciente de tus fotos de cada clase es tu validación (fotos seguidas de un mismo video
     son casi iguales; separarlas al azar inflaría la exactitud).
  4. Compara antes/después en tu validación y en la prueba pública (personas nunca vistas). Solo guarda el
     modelo si mejora contigo y no pierde más de 2 puntos en la prueba pública.

Uso:
  python afinar_cnn_ojos.py --modelo modelos/cnn_ojos_app.keras --propios D:/DESOFI_datos/dataset_vision --persona cristian
Salida: modelos/cnn_ojos_afinado.keras + cnn_ojos_afinado_resultados.json (mismo formato que entrenar_cnn_ojos.py)
"""
import argparse
import glob
import json
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import cv2
import numpy as np
import tensorflow as tf

TAM = 32
EXT = (".png", ".jpg", ".jpeg", ".bmp")


def leer(ruta):
    img = cv2.imdecode(np.fromfile(ruta, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None or img.size == 0:
        return None
    return cv2.equalizeHist(cv2.resize(img, (TAM, TAM), interpolation=cv2.INTER_AREA))


def cargar_propios(raiz, persona):
    filas = []  # (mtime, img, etiqueta, peso)
    for carpeta in sorted(glob.glob(os.path.join(raiz, f"{persona}*"))):
        peso = 0.5 if carpeta.endswith("_fondo") else 1.0
        for sub, y in (("cerrados", 0), ("abiertos", 1)):
            for ruta in glob.glob(os.path.join(carpeta, "ojos", sub, "*")):
                if ruta.lower().endswith(EXT):
                    img = leer(ruta)
                    if img is not None:
                        filas.append((os.path.getmtime(ruta), img, y, peso))
    filas.sort(key=lambda f: f[0])
    return filas


def exactitud(modelo, X, y):
    if len(y) == 0:
        return None
    p = modelo.predict(X[..., None], batch_size=512, verbose=0).ravel()
    pred = (p >= 0.5).astype(int)
    cerr = y == 0
    return {"n": int(len(y)), "exactitud": round(float((pred == y).mean()), 4),
            "recall_cerrado": round(float((pred[cerr] == 0).mean()), 4) if cerr.any() else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelo", required=True, help="modelo actual (.keras)")
    ap.add_argument("--propios", required=True, help="carpeta dataset_vision")
    ap.add_argument("--persona", required=True)
    ap.add_argument("--publico", default=os.path.join("datos_prep", "ojos_32.npz"), help=".npz de preparar_ojos.py")
    ap.add_argument("--carpeta-salida", default="modelos")
    ap.add_argument("--nombre", default="cnn_ojos_afinado")
    ap.add_argument("--epocas", type=int, default=15)
    ap.add_argument("--repaso", type=int, default=4000, help="ojos públicos que se mezclan para no olvidar")
    ap.add_argument("--min-fotos", type=int, default=80)
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()
    tf.keras.utils.set_random_seed(a.semilla)
    rng = np.random.default_rng(a.semilla)

    filas = cargar_propios(a.propios, a.persona)
    n0 = sum(1 for f in filas if f[2] == 0)
    print(f"Tus fotos de ojos: {len(filas)} (cerrados {n0}, abiertos {len(filas) - n0})")
    if len(filas) < a.min_fotos or n0 < 10 or len(filas) - n0 < 10:
        raise SystemExit(f"Faltan fotos: necesito al menos {a.min_fotos} con 10 de cada clase. Haz «Conóceme · Mi cara» "
                         "(tiene pasos con los ojos cerrados) y vuelve a intentarlo.")
    X_u = np.stack([f[1] for f in filas]).astype("uint8")
    y_u = np.array([f[2] for f in filas], dtype="float32")
    w_u = np.array([f[3] for f in filas], dtype="float32")
    va = np.zeros(len(filas), bool)
    for c in (0, 1):  # el 20 % más reciente DE CADA CLASE (los pasos de «Conóceme» van por bloques)
        idx = np.where(y_u == c)[0]
        va[idx[int(len(idx) * 0.8):]] = True
    X_tr, y_tr, w_tr = X_u[~va], y_u[~va], w_u[~va]
    X_va, y_va = X_u[va], y_u[va]

    X_pub_te = y_pub_te = None
    if os.path.exists(a.publico):
        d = np.load(a.publico)
        X_pub_te, y_pub_te = d["X_prueba"], d["y_prueba"].astype("float32")
        Xp, yp = d["X_entrenamiento"], d["y_entrenamiento"].astype("float32")
        k = rng.choice(len(yp), size=min(a.repaso, len(yp)), replace=False)
        X_tr = np.concatenate([X_tr, Xp[k]])
        y_tr = np.concatenate([y_tr, yp[k]])
        w_tr = np.concatenate([w_tr, np.full(len(k), 0.5, "float32")])
        print(f"Repaso público: {len(k)} ojos · prueba pública: {len(y_pub_te)}")
    else:
        print(f"Sin {a.publico}: no hay repaso ni prueba pública (corre una vez «Reentrenar ojos» completo)")

    # pesos por clase
    for c in (0, 1):
        m = y_tr == c
        w_tr[m] *= len(y_tr) / (2.0 * max(m.sum(), 1))

    modelo = tf.keras.models.load_model(a.modelo)
    antes_u = exactitud(modelo, X_va, y_va)
    antes_p = exactitud(modelo, X_pub_te, y_pub_te) if X_pub_te is not None else None
    print(f"ANTES  · tu validación {antes_u} · prueba pública {antes_p}")

    convs = [l for l in modelo.layers if isinstance(l, tf.keras.layers.Conv2D)]
    entrenables = set(id(l) for l in convs[-2:])  # último bloque
    for l in modelo.layers:
        if isinstance(l, tf.keras.layers.BatchNormalization):
            l.trainable = False
        elif isinstance(l, tf.keras.layers.Conv2D):
            l.trainable = id(l) in entrenables
    modelo.compile(optimizer=tf.keras.optimizers.Adam(1e-4), loss="binary_crossentropy", metrics=["accuracy"])
    entr = sum(int(np.prod(v.shape)) for v in modelo.trainable_weights)
    print(f"Parámetros que se ajustan: {entr} de {modelo.count_params()}")

    t0 = time.time()
    hist = modelo.fit(X_tr[..., None], y_tr, sample_weight=w_tr, validation_data=(X_va[..., None], y_va),
                      epochs=a.epocas, batch_size=64, verbose=2,
                      callbacks=[tf.keras.callbacks.EarlyStopping("val_loss", patience=4, restore_best_weights=True)])
    seg = time.time() - t0
    despues_u = exactitud(modelo, X_va, y_va)
    despues_p = exactitud(modelo, X_pub_te, y_pub_te) if X_pub_te is not None else None
    print(f"DESPUÉS · tu validación {despues_u} · prueba pública {despues_p}")

    mejora = despues_u["exactitud"] > antes_u["exactitud"] or despues_u["exactitud"] >= 0.98
    olvido = antes_p and despues_p and despues_p["exactitud"] < antes_p["exactitud"] - 0.02
    aceptado = bool(mejora and not olvido)
    os.makedirs(a.carpeta_salida, exist_ok=True)
    ruta = os.path.join(a.carpeta_salida, a.nombre + ".keras")
    for l in modelo.layers:  # se guarda con todo entrenable para poder volver a afinarlo
        l.trainable = True
    if aceptado:
        modelo.save(ruta)
    res = {"modelo": a.nombre, "base": os.path.basename(a.modelo), "tipo": "afinado", "segundos": round(seg, 1),
           "epocas_entrenadas": len(hist.history["loss"]), "fotos_propias": len(filas), "aceptado": aceptado,
           "usuario_antes": antes_u, "usuario": despues_u, "prueba_antes": antes_p,
           "prueba_total": despues_p or despues_u}
    with open(os.path.join(a.carpeta_salida, a.nombre + "_resultados.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    if aceptado:
        print(f"\nListo en {seg:.0f} s. Contigo: {antes_u['exactitud']:.3f} → {despues_u['exactitud']:.3f}. Modelo: {ruta}")
    else:
        print("\nNo se guardó: " + ("no mejoró contigo" if not mejora else "olvidaba demasiado la prueba pública")
              + ". Junta más fotos (Conóceme) y vuelve a intentarlo.")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
