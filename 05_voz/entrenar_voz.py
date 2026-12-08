"""DESOFÍ · Entrena la CNN de comandos de voz (DS-CNN, 13 clases) desde cero y la exporta para la ESP32.

Entrada: el .npz de preparar_voz.py (MFCC 49 x 10).
Evaluación honesta: --dejar-fuera <persona> entrena SIN esa persona y la usa de prueba (solo sus grabaciones
limpias). Si no se indica y hay 2 o más personas propias, prueba con cada una por turnos y reporta el promedio.
Después entrena el modelo final con TODOS los datos y lo exporta.

Salidas (en --carpeta-salida):
  modelo_voz.keras, modelo_voz_resultados.json, modelo_voz_curvas.png
  esp32/red_voz_pesos.h      pesos en float32 con BatchNorm ya fusionado (para esp32/red_voz.cpp)
  esp32/prueba_vectores.h    audio de prueba + MFCC y probabilidades esperadas (para la prueba en host)

Meta del proyecto: >= 90 % de exactitud con personas no vistas y respuesta < 1 s.
"""
import argparse
import json
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import tensorflow as tf
from sklearn.metrics import classification_report, confusion_matrix

from preparar_voz import CLASES
from voz_mfcc import CUADROS, MUESTRAS, NMFCC, mfcc

FILTROS = 64
BLOQUES = 4


def construir(n_clases=len(CLASES)):
    """DS-CNN pequeña (estilo «Hello Edge»): ~23 mil parámetros, ~2.6 M de multiplicaciones por inferencia."""
    L = tf.keras.layers
    ent = tf.keras.Input((CUADROS, NMFCC, 1), name="mfcc")
    x = L.Conv2D(FILTROS, (10, 4), strides=(2, 2), padding="same", use_bias=False, name="conv0")(ent)
    x = L.BatchNormalization(momentum=0.9, name="bn0")(x)
    x = L.ReLU()(x)
    for i in range(1, BLOQUES + 1):
        x = L.DepthwiseConv2D(3, padding="same", use_bias=False, name=f"dw{i}")(x)
        x = L.BatchNormalization(momentum=0.9, name=f"bn_dw{i}")(x)
        x = L.ReLU()(x)
        x = L.Conv2D(FILTROS, 1, use_bias=False, name=f"pw{i}")(x)
        x = L.BatchNormalization(momentum=0.9, name=f"bn_pw{i}")(x)
        x = L.ReLU()(x)
    x = L.GlobalAveragePooling2D()(x)
    x = L.Dropout(0.3)(x)
    sal = L.Dense(n_clases, activation="softmax", name="salida")(x)
    return tf.keras.Model(ent, sal, name="ds_cnn_voz")


def entrenar(Xtr, ytr, Xva, yva, epocas, lote, semilla, verbose=2):
    tf.keras.utils.set_random_seed(semilla)
    cuentas = np.bincount(ytr, minlength=len(CLASES)).astype(float)
    pesos = {i: float(cuentas.sum() / (len(CLASES) * c)) if c else 0.0 for i, c in enumerate(cuentas)}
    m = construir()
    m.compile(optimizer=tf.keras.optimizers.Adam(2e-3), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    vig = "val_loss" if len(yva) else "loss"
    cb = [tf.keras.callbacks.EarlyStopping(vig, patience=8, restore_best_weights=True),
          tf.keras.callbacks.ReduceLROnPlateau(vig, factor=0.5, patience=3, min_lr=1e-5)]
    h = m.fit(Xtr[..., None], ytr, validation_data=(Xva[..., None], yva) if len(yva) else None,
              epochs=epocas, batch_size=lote, class_weight=pesos, callbacks=cb, verbose=verbose)
    return m, h


# ------------------------------------------------------------------ exportación a C

def fusionar_bn(w, bn, depthwise=False):
    gamma, beta, media, var = [v.numpy() for v in (bn.gamma, bn.beta, bn.moving_mean, bn.moving_variance)]
    esc = gamma / np.sqrt(var + bn.epsilon)
    if depthwise:  # w: (kh, kw, cin, 1)
        w = w * esc[None, None, :, None]
    else:          # w: (kh, kw, cin, cout)
        w = w * esc[None, None, None, :]
    b = beta - media * esc
    return w.astype(np.float32), b.astype(np.float32)


def arreglo_c(nombre, a):
    plano = np.asarray(a, dtype=np.float32).ravel()
    filas = [", ".join(f"{v:.8e}f" for v in plano[i:i + 6]) for i in range(0, len(plano), 6)]
    return f"static const float {nombre}[{len(plano)}] = {{\n  " + ",\n  ".join(filas) + "\n};\n"


def exportar_c(m, mu, sd, carpeta):
    os.makedirs(carpeta, exist_ok=True)
    partes = ["// DESOFÍ · pesos del modelo de voz generados por entrenar_voz.py. NO editar a mano.",
              "#pragma once", f"#define VOZ_FILTROS {FILTROS}", f"#define VOZ_BLOQUES {BLOQUES}",
              f"#define VOZ_CLASES {len(CLASES)}", f"#define VOZ_CUADROS {CUADROS}", f"#define VOZ_NMFCC {NMFCC}",
              "static const char *VOZ_NOMBRES[VOZ_CLASES] = {" + ", ".join(f'"{c}"' for c in CLASES) + "};",
              arreglo_c("VOZ_MU", mu), arreglo_c("VOZ_SD", sd)]
    w, b = fusionar_bn(m.get_layer("conv0").get_weights()[0], m.get_layer("bn0"))
    partes += [arreglo_c("VOZ_CONV0_W", w), arreglo_c("VOZ_CONV0_B", b)]  # (10,4,1,64) HWIO
    for i in range(1, BLOQUES + 1):
        w, b = fusionar_bn(m.get_layer(f"dw{i}").get_weights()[0], m.get_layer(f"bn_dw{i}"), depthwise=True)
        partes += [arreglo_c(f"VOZ_DW{i}_W", w), arreglo_c(f"VOZ_DW{i}_B", b)]  # (3,3,64,1)
        w, b = fusionar_bn(m.get_layer(f"pw{i}").get_weights()[0], m.get_layer(f"bn_pw{i}"))
        partes += [arreglo_c(f"VOZ_PW{i}_W", w), arreglo_c(f"VOZ_PW{i}_B", b)]  # (1,1,64,64)
    wd, bd = m.get_layer("salida").get_weights()
    partes += [arreglo_c("VOZ_DENSA_W", wd), arreglo_c("VOZ_DENSA_B", bd)]  # (64,13)
    partes.append("#define VOZ_DW_W(i) (i == 1 ? VOZ_DW1_W : i == 2 ? VOZ_DW2_W : i == 3 ? VOZ_DW3_W : VOZ_DW4_W)")
    partes.append("#define VOZ_DW_B(i) (i == 1 ? VOZ_DW1_B : i == 2 ? VOZ_DW2_B : i == 3 ? VOZ_DW3_B : VOZ_DW4_B)")
    partes.append("#define VOZ_PW_W(i) (i == 1 ? VOZ_PW1_W : i == 2 ? VOZ_PW2_W : i == 3 ? VOZ_PW3_W : VOZ_PW4_W)")
    partes.append("#define VOZ_PW_B(i) (i == 1 ? VOZ_PW1_B : i == 2 ? VOZ_PW2_B : i == 3 ? VOZ_PW3_B : VOZ_PW4_B)")
    with open(os.path.join(carpeta, "red_voz_pesos.h"), "w", encoding="utf-8") as f:
        f.write("\n".join(partes) + "\n")


def exportar_prueba(m, mu, sd, carpeta, audio):
    feats = mfcc(audio)
    prob = m.predict(((feats - mu) / sd)[None, ..., None], verbose=0)[0]
    with open(os.path.join(carpeta, "prueba_vectores.h"), "w", encoding="utf-8") as f:
        f.write("// Vectores de prueba generados por entrenar_voz.py\n#pragma once\n#include <stdint.h>\n")
        f.write(f"static const int16_t PRUEBA_AUDIO[{MUESTRAS}] = {{\n  " +
                ",".join(str(int(v)) for v in audio) + "\n};\n")
        f.write(arreglo_c("PRUEBA_MFCC", feats))
        f.write(arreglo_c("PRUEBA_PROB", prob))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--datos", required=True)
    ap.add_argument("--carpeta-salida", default="modelos")
    ap.add_argument("--dejar-fuera", nargs="*", help="personas para evaluar (por defecto, cada persona propia)")
    ap.add_argument("--epocas", type=int, default=60)
    ap.add_argument("--lote", type=int, default=64)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--audio-prueba", help="WAV para los vectores de prueba en host (por defecto, uno sintético)")
    a = ap.parse_args()

    d = np.load(a.datos)
    X, y, g, aum = d["X"], d["y"].astype("int32"), d["grupo"], d["aumentada"]
    # Personas propias = las que grabamos con el INMP441. Speech Commands, MSWC y el ruido sintético siempre entrenan.
    propias = sorted({p for p in np.unique(g) if not (p.startswith("sc_") or p.startswith("mswc") or p == "sintetico")})
    print(f"{len(y)} muestras · personas propias: {propias}")
    mu, sd = X.reshape(-1, NMFCC).mean(0), X.reshape(-1, NMFCC).std(0) + 1e-6
    Xn = (X - mu) / sd

    res = {"clases": CLASES, "personas": propias, "evaluaciones": {}}
    evaluar_con = a.dejar_fuera if a.dejar_fuera is not None else (propias if len(propias) >= 2 else [])
    for persona in evaluar_con:
        tr = g != persona
        te = (g == persona) & (~aum)
        print(f"\n=== Prueba con «{persona}» fuera del entrenamiento: {tr.sum()} entrenamiento · {te.sum()} prueba ===")
        idx = np.where(tr)[0]
        rng = np.random.default_rng(a.semilla)
        rng.shuffle(idx)
        nva = len(idx) // 10
        m, _ = entrenar(Xn[idx[nva:]], y[idx[nva:]], Xn[idx[:nva]], y[idx[:nva]], a.epocas, a.lote, a.semilla, verbose=0)
        pred = m.predict(Xn[te][..., None], verbose=0).argmax(1)
        rep = classification_report(y[te], pred, labels=list(range(len(CLASES))), target_names=CLASES,
                                    output_dict=True, zero_division=0)
        print(classification_report(y[te], pred, labels=list(range(len(CLASES))), target_names=CLASES, zero_division=0))
        res["evaluaciones"][persona] = {"exactitud": round(rep["accuracy"], 4), "reporte": rep,
                                        "matriz": confusion_matrix(y[te], pred, labels=list(range(len(CLASES)))).tolist()}
    if res["evaluaciones"]:
        res["exactitud_promedio_personas_no_vistas"] = round(
            float(np.mean([e["exactitud"] for e in res["evaluaciones"].values()])), 4)
        print(f"Exactitud promedio con personas no vistas: {res['exactitud_promedio_personas_no_vistas']:.3f} (meta 0.90)")
    else:
        print("Aviso: con una sola persona no hay evaluación con personas no vistas.")

    print("\n=== Modelo final con todos los datos ===")
    idx = np.arange(len(y))
    np.random.default_rng(a.semilla).shuffle(idx)
    nva = len(idx) // 10
    t0 = time.time()
    m, h = entrenar(Xn[idx[nva:]], y[idx[nva:]], Xn[idx[:nva]], y[idx[:nva]], a.epocas, a.lote, a.semilla)
    res["segundos_modelo_final"] = round(time.time() - t0, 1)
    res["parametros"] = int(m.count_params())
    os.makedirs(a.carpeta_salida, exist_ok=True)
    m.save(os.path.join(a.carpeta_salida, "modelo_voz.keras"))
    np.savez(os.path.join(a.carpeta_salida, "modelo_voz_normalizacion.npz"), mu=mu, sd=sd)

    carpeta_c = os.path.join(a.carpeta_salida, "esp32")
    exportar_c(m, mu, sd, carpeta_c)
    if a.audio_prueba:
        from preparar_voz import leer_wav
        from voz_mfcc import recortar_1s
        audio = recortar_1s(leer_wav(a.audio_prueba))
    else:
        t = np.arange(MUESTRAS) / 16000.0
        audio = (3000 * np.sin(2 * np.pi * 440 * t) * np.exp(-((t - 0.5) ** 2) / 0.02)).astype(np.int16)
    exportar_prueba(m, mu, sd, carpeta_c, audio)

    with open(os.path.join(a.carpeta_salida, "modelo_voz_resultados.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ej = plt.subplots(1, 2, figsize=(10, 4))
        for e, k, t in ((ej[0], "loss", "Pérdida"), (ej[1], "accuracy", "Exactitud")):
            e.plot(h.history[k], label="entrenamiento")
            if "val_" + k in h.history:
                e.plot(h.history["val_" + k], label="validación")
            e.set_title(t); e.grid(alpha=0.3); e.legend()
        fig.tight_layout(); fig.savefig(os.path.join(a.carpeta_salida, "modelo_voz_curvas.png"), dpi=120)
    except ImportError:
        pass
    print(f"\nModelo: {a.carpeta_salida}/modelo_voz.keras · pesos para la ESP32: {carpeta_c}/red_voz_pesos.h")


if __name__ == "__main__":
    main()
