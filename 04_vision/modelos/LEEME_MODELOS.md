# Modelos de DESOFÍ

| Archivo | Qué es | Origen |
|---|---|---|
| `cnn_ojos_afinado.keras` | CNN de ojos (en uso). 88.5 % en MRL, 88.4 % con el usuario | Entrenada por el equipo |
| `cnn_ojos_app.keras`, `cnn_ojos_v2.keras` | Versiones anteriores de la CNN de ojos | Entrenadas por el equipo |
| `fatiga_personal.json` | Regresión logística personal (CV 74.4 %) | Entrenada por el equipo |
| `detector_rostro_v1.svm` | Detector HOG + SVM propio (AP 0.954), ya no se usa por defecto | Entrenado por el equipo |
| `face_detection_yunet_2023mar.onnx` | Detector de rostros YuNet | OpenCV Zoo |
| `shape_predictor_68_face_landmarks_GTX.dat` | 68 puntos de la cara (66 MB, **no está en el repositorio**) | dlib-models |

## Descargar el modelo de 68 puntos

1. Descarga `shape_predictor_68_face_landmarks_GTX.dat.bz2` de <https://github.com/davisking/dlib-models>.
2. Descomprímelo (7-Zip en Windows) y copia el `.dat` a esta carpeta.

Sin este archivo la app funciona igual, pero sin EAR/MAR, pupilas ni giro de cabeza.
