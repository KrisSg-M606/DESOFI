"""DESOFÍ · Entrena la CNN de bocas (cerrada / bostezo / hablando) desde cero, sin pesos preentrenados.

Entrada: el .npz de preparar_bocas.py (48 x 48 en grises, separado por persona).
Salida (en --carpeta-salida): cnn_bocas_v1.keras, cnn_bocas_v1_resultados.json, cnn_bocas_v1_curvas.png
La meta del proyecto es F1 >= 0.85 en la clase "bostezo" con personas nunca vistas.

Ejemplo:
  python entrenar_cnn_bocas.py --datos D:/DESOFI_datos/bocas_48.npz --carpeta-salida D:/DESOFI_datos/modelos
"""
import argparse
import json
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import tensorflow as tf
from sklearn.metrics import classification_report, confusion_matrix, f1_score

CLASES = ["cerrada", "bostezo", "hablando"]


def construir_modelo(tam=48, n_clases=3):
    aumentos = tf.keras.Sequential([
        tf.keras.layers.RandomFlip("horizontal"),
        tf.keras.layers.RandomRotation(0.08),
        tf.keras.layers.RandomTranslation(0.1, 0.1),
        tf.keras.layers.RandomZoom(0.15),
        tf.keras.layers.RandomContrast(0.3),
    ], name="aumentos")

    def bloque(x, filtros):
        for _ in range(2):
            x = tf.keras.layers.Conv2D(filtros, 3, padding="same", use_bias=False)(x)
            x = tf.keras.layers.BatchNormalization(momentum=0.9)(x)
            x = tf.keras.layers.ReLU()(x)
        return tf.keras.layers.MaxPooling2D()(x)

    entrada = tf.keras.Input((tam, tam, 1), name="boca")
    x = aumentos(entrada)
    x = tf.keras.layers.Rescaling(1 / 255.0)(x)
    for f in (16, 32, 48, 64):
        x = bloque(x, f)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.4)(x)
    salida = tf.keras.layers.Dense(n_clases, activation="softmax", name="clase")(x)
    return tf.keras.Model(entrada, salida, name="cnn_bocas_v1")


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
    fig.tight_layout(); fig.savefig(ruta, dpi=120); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--datos", required=True)
    ap.add_argument("--carpeta-salida", default="modelos")
    ap.add_argument("--nombre", default="cnn_bocas_v1")
    ap.add_argument("--epocas", type=int, default=50)
    ap.add_argument("--lote", type=int, default=64)
    ap.add_argument("--tasa", type=float, default=1e-3)
    ap.add_argument("--paciencia", type=int, default=8)
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()

    tf.keras.utils.set_random_seed(a.semilla)
    d = np.load(a.datos)
    X_tr, y_tr = d["X_entrenamiento"][..., None], d["y_entrenamiento"].astype("int32")
    X_va, y_va = d["X_validacion"][..., None], d["y_validacion"].astype("int32")
    X_te, y_te = d["X_prueba"][..., None], d["y_prueba"].astype("int32")
    print(f"Entrenamiento {len(y_tr)} · validación {len(y_va)} · prueba {len(y_te)}")
    if len(y_tr) == 0:
        raise SystemExit("El conjunto de entrenamiento está vacío.")
    hay_val = len(y_va) > 0

    cuentas = np.bincount(y_tr, minlength=len(CLASES)).astype(float)
    pesos = {i: float(cuentas.sum() / (len(CLASES) * c)) if c else 0.0 for i, c in enumerate(cuentas)}

    modelo = construir_modelo(X_tr.shape[1], len(CLASES))
    modelo.compile(optimizer=tf.keras.optimizers.Adam(a.tasa), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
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
    hist = modelo.fit(X_tr, y_tr, validation_data=(X_va, y_va) if hay_val else None, epochs=a.epocas,
                      batch_size=a.lote, class_weight=pesos, callbacks=callbacks, verbose=2)
    modelo.save(ruta_modelo)

    res = {"modelo": a.nombre, "clases": CLASES, "parametros": int(modelo.count_params()),
           "epocas_entrenadas": len(hist.history["loss"]), "segundos": round(time.time() - t0, 1),
           "entrenamiento_por_clase": dict(zip(CLASES, cuentas.astype(int).tolist()))}
    if len(y_te):
        pred = modelo.predict(X_te, batch_size=256, verbose=0).argmax(1)
        res["prueba"] = classification_report(y_te, pred, labels=list(range(len(CLASES))), target_names=CLASES,
                                              output_dict=True, zero_division=0)
        res["f1_bostezo"] = round(float(f1_score(y_te, pred, labels=[1], average="macro", zero_division=0)), 4)
        res["matriz_confusion (filas real, columnas predicha)"] = confusion_matrix(y_te, pred, labels=[0, 1, 2]).tolist()
        print(classification_report(y_te, pred, labels=[0, 1, 2], target_names=CLASES, zero_division=0))
        print(f"F1 bostezo (personas nunca vistas): {res['f1_bostezo']:.3f} · meta >= 0.85")
    with open(os.path.join(a.carpeta_salida, a.nombre + "_resultados.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    guardar_curvas(hist.history, os.path.join(a.carpeta_salida, a.nombre + "_curvas.png"))
    print(f"Modelo: {ruta_modelo}")


if __name__ == "__main__":
    main()
