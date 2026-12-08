"""DESOFÍ · Entrena la CNN de ojos (abierto / cerrado) desde cero, sin pesos preentrenados.

Entrada: el .npz de preparar_ojos.py (32 x 32 en grises, separado por persona).
Salida (en --carpeta-salida):
  cnn_ojos_v1.keras            modelo entrenado
  cnn_ojos_v1_resultados.json  métricas en prueba (total y por fuente), matriz de confusión, arquitectura
  cnn_ojos_v1_curvas.png       pérdida y exactitud por época

Ejemplo:
  python entrenar_cnn_ojos.py --datos D:/DESOFI_datos/ojos_32.npz --carpeta-salida D:/DESOFI_datos/modelos
"""
import argparse
import json
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")  # oculta avisos informativos de TensorFlow

import numpy as np
import tensorflow as tf
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score


def construir_modelo(tam=32):
    """CNN pequeña: 3 bloques conv + promedio global. ~25 mil parámetros, corre en tiempo real en CPU."""
    aumentos = tf.keras.Sequential([
        tf.keras.layers.RandomFlip("horizontal"),
        tf.keras.layers.RandomRotation(0.06),
        tf.keras.layers.RandomTranslation(0.08, 0.08),
        tf.keras.layers.RandomZoom(0.1),
        tf.keras.layers.RandomContrast(0.25),
    ], name="aumentos")

    def bloque(x, filtros):
        x = tf.keras.layers.Conv2D(filtros, 3, padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization(momentum=0.9)(x)
        x = tf.keras.layers.ReLU()(x)
        x = tf.keras.layers.Conv2D(filtros, 3, padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization(momentum=0.9)(x)
        x = tf.keras.layers.ReLU()(x)
        return tf.keras.layers.MaxPooling2D()(x)

    entrada = tf.keras.Input((tam, tam, 1), name="ojo")
    x = aumentos(entrada)
    x = tf.keras.layers.Rescaling(1 / 255.0)(x)
    x = bloque(x, 16)
    x = bloque(x, 32)
    x = bloque(x, 48)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.3)(x)
    salida = tf.keras.layers.Dense(1, activation="sigmoid", name="p_abierto")(x)
    return tf.keras.Model(entrada, salida, name="cnn_ojos_v1")


def metricas(y, p, umbral=0.5):
    pred = (p >= umbral).astype(int)
    # La clase de interés para la fatiga es "cerrado" (0): se reporta precisión y exhaustividad de esa clase.
    return {
        "n": int(len(y)),
        "exactitud": round(float(accuracy_score(y, pred)), 4),
        "precision_cerrado": round(float(precision_score(y, pred, pos_label=0, zero_division=0)), 4),
        "exhaustividad_cerrado": round(float(recall_score(y, pred, pos_label=0, zero_division=0)), 4),
        "f1_cerrado": round(float(f1_score(y, pred, pos_label=0, zero_division=0)), 4),
        "matriz_confusion [[cc, ca], [ac, aa]]": confusion_matrix(y, pred, labels=[0, 1]).tolist(),
    }


def guardar_curvas(hist, ruta):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ejes = plt.subplots(1, 2, figsize=(10, 4))
    for eje, clave, titulo in ((ejes[0], "loss", "Pérdida"), (ejes[1], "accuracy", "Exactitud")):
        eje.plot(hist[clave], label="entrenamiento")
        if "val_" + clave in hist:
            eje.plot(hist["val_" + clave], label="validación")
        eje.set_title(titulo); eje.set_xlabel("época"); eje.grid(alpha=0.3); eje.legend()
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--datos", required=True, help=".npz de preparar_ojos.py")
    ap.add_argument("--carpeta-salida", default="modelos")
    ap.add_argument("--nombre", default="cnn_ojos_v1")
    ap.add_argument("--epocas", type=int, default=40)
    ap.add_argument("--lote", type=int, default=128)
    ap.add_argument("--tasa", type=float, default=1e-3, help="tasa de aprendizaje inicial (Adam)")
    ap.add_argument("--paciencia", type=int, default=6, help="épocas sin mejorar antes de parar")
    ap.add_argument("--repetir-propios", type=int, default=15, help="veces que se repiten las fotos propias (webcam)")
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()

    tf.keras.utils.set_random_seed(a.semilla)
    d = np.load(a.datos)
    X_tr, y_tr = d["X_entrenamiento"][..., None], d["y_entrenamiento"].astype("float32")
    X_va, y_va = d["X_validacion"][..., None], d["y_validacion"].astype("float32")
    X_te, y_te = d["X_prueba"][..., None], d["y_prueba"].astype("float32")
    f_te = d["fuente_prueba"]
    # Las fotos propias (webcam a color) son pocas frente a MRL (infrarrojo): se repiten para que pesen más.
    f_tr = d["fuente_entrenamiento"]
    propios = np.where(f_tr == "propio")[0]
    if len(propios) and a.repetir_propios > 1:
        extra = np.tile(propios, a.repetir_propios - 1)
        X_tr, y_tr = np.concatenate([X_tr, X_tr[extra]]), np.concatenate([y_tr, y_tr[extra]])
        print(f"Fotos propias: {len(propios)} repetidas x{a.repetir_propios}")
    print(f"Entrenamiento {len(y_tr)} · validación {len(y_va)} · prueba {len(y_te)}")
    if len(y_tr) == 0:
        raise SystemExit("El conjunto de entrenamiento está vacío.")
    hay_val = len(y_va) > 0

    # Pesos por clase para que cerrado y abierto cuenten igual aunque haya más de una.
    n0, n1 = float((y_tr == 0).sum()), float((y_tr == 1).sum())
    pesos = {0: (n0 + n1) / (2 * max(n0, 1)), 1: (n0 + n1) / (2 * max(n1, 1))}

    modelo = construir_modelo(X_tr.shape[1])
    modelo.compile(optimizer=tf.keras.optimizers.Adam(a.tasa), loss="binary_crossentropy", metrics=["accuracy"])
    modelo.summary()

    os.makedirs(a.carpeta_salida, exist_ok=True)
    ruta_modelo = os.path.join(a.carpeta_salida, a.nombre + ".keras")
    vigilar = "val_loss" if hay_val else "loss"
    callbacks = [
        tf.keras.callbacks.EarlyStopping(vigilar, patience=a.paciencia, restore_best_weights=True),
        tf.keras.callbacks.ReduceLROnPlateau(vigilar, factor=0.5, patience=max(2, a.paciencia // 2), min_lr=1e-5),
        tf.keras.callbacks.ModelCheckpoint(ruta_modelo, monitor=vigilar, save_best_only=True),
    ]
    t0 = time.time()
    hist = modelo.fit(X_tr, y_tr, validation_data=(X_va, y_va) if hay_val else None,
                      epochs=a.epocas, batch_size=a.lote, class_weight=pesos, callbacks=callbacks, verbose=2)
    duracion = time.time() - t0
    modelo.save(ruta_modelo)

    resultados = {"modelo": a.nombre, "parametros": int(modelo.count_params()),
                  "epocas_entrenadas": len(hist.history["loss"]), "segundos": round(duracion, 1),
                  "datos": os.path.abspath(a.datos), "umbral": 0.5,
                  "entrenamiento": {"n": int(len(y_tr)), "cerrados": int(n0), "abiertos": int(n1)}}
    if len(y_te):
        p = modelo.predict(X_te, batch_size=512, verbose=0).ravel()
        resultados["prueba_total"] = metricas(y_te, p)
        resultados["prueba_por_fuente"] = {str(f): metricas(y_te[f_te == f], p[f_te == f]) for f in np.unique(f_te)}
        # Velocidad de inferencia de un solo ojo (lo que importa en tiempo real).
        uno = X_te[:1]
        modelo(uno, training=False)
        t1 = time.perf_counter()
        for _ in range(50):
            modelo(uno, training=False)
        resultados["ms_por_ojo"] = round((time.perf_counter() - t1) / 50 * 1000, 2)

    ruta_json = os.path.join(a.carpeta_salida, a.nombre + "_resultados.json")
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(resultados, f, indent=2, ensure_ascii=False)
    guardar_curvas(hist.history, os.path.join(a.carpeta_salida, a.nombre + "_curvas.png"))

    print(f"\nEntrenado en {duracion / 60:.1f} min · {resultados['epocas_entrenadas']} épocas")
    if "prueba_total" in resultados:
        m = resultados["prueba_total"]
        print(f"PRUEBA (personas nunca vistas): exactitud {m['exactitud']:.3f} · F1 cerrado {m['f1_cerrado']:.3f}")
        for fuente, mf in resultados["prueba_por_fuente"].items():
            print(f"   {fuente:8s} n={mf['n']:5d}  exactitud {mf['exactitud']:.3f}  F1 cerrado {mf['f1_cerrado']:.3f}")
        print(f"Inferencia: {resultados['ms_por_ojo']} ms por ojo")
        print("Meta del proyecto: exactitud >= 0.90 separando por persona.")
    print(f"Modelo: {ruta_modelo}\nResultados: {ruta_json}")


if __name__ == "__main__":
    main()
