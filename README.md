<p align="center">
  <img src="docs/img/logo.png" width="160" alt="DESOFÍ">
</p>

<h1 align="center">DESOFÍ</h1>
<p align="center"><b>Detector Embebido de Somnolencia con Observación Facial e Interacción por voz</b><br>
<i>«Cuida tu descanso mientras trabajas»</i></p>

<p align="center">
  <img alt="ESP32-S3" src="https://img.shields.io/badge/ESP32--S3-FreeRTOS-6C3FC5">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-0D9488">
  <img alt="TensorFlow" src="https://img.shields.io/badge/TensorFlow-2.21-EA580C">
  <img alt="OpenCV" src="https://img.shields.io/badge/OpenCV-YuNet%20%2B%20dlib-4338CA">
  <img alt="Lógica difusa" src="https://img.shields.io/badge/L%C3%B3gica%20difusa-Mamdani%20R1%E2%80%93R22-DB2777">
</p>

Proyecto final de **Sistemas Inteligentes** · Ingeniería en Sistemas Computacionales · UNITEC Campus Sur
**Equipo:** Cristian González Marín (software, IA y aplicación) · Diego Chávez Álvarez (hardware, circuito y carcasa)
**Profesor:** Miguel Ángel Aguilar Cruz · Diciembre 2026

---

## ¿Qué es?

DESOFÍ es un asistente físico contra la somnolencia que acompaña a una persona mientras trabaja o estudia frente a la computadora.

- Una **cámara web** y una **app de escritorio en Python** miden, unas 30 veces por segundo, qué tan abiertos están los ojos (CNN + EAR), si la boca bosteza o habla (MAR) y hacia dónde se inclina la cabeza (solvePnP).
- Un **motor de lógica difusa Mamdani de 22 reglas**, apoyado por un **modelo personal de regresión logística**, calcula un nivel de fatiga de 0 a 100 y **explica por qué** llegó a él.
- Un **ESP32-S3** le da cuerpo: cara animada en una pantalla redonda GC9A01, halo de 16 LED WS2812B, bocina con **voz neural juvenil** y micrófono con reconocimiento de comandos (**DS-CNN programada desde cero en C**).
- Se puede **conversar** con DESOFÍ («Hey DESOFÍ, ¿qué hora es?»), pedirle una respiración guiada o un descanso, y **aprende del usuario** con un solo botón: «Entrenar todo».

<p align="center"><img src="docs/img/app_monitoreo.jpg" width="820" alt="Vista de monitoreo"></p>

## Resultados principales

| Indicador | Resultado |
|---|---|
| CNN de ojos · prueba pública MRL (5,085 ojos de personas no vistas) | **88.5 %** |
| CNN de ojos · fotos del usuario (1,444) | **88.4 %** |
| Modelo personal de fatiga · validación cruzada temporal (5 pliegues) | **74.4 %** |
| Escenarios de fatiga · motor v2 vs. motor original | **15/15** vs. 6/11 |
| Comandos de voz en la PC (Google + Vosk) | **96 %** · 14/14 en vivo |
| Pruebas automáticas del firmware | **145** verificaciones, 0 fallas |
| Velocidad de la visión en laptop | ≈ **30 fps** |
| Costo total de materiales | **$2,630 MXN** |

## Arquitectura

<p align="center"><img src="docs/img/d_arquitectura.png" width="820" alt="Arquitectura"></p>

La PC y el ESP32-S3 se comunican por **USB serie (115200)** con mensajes **JSON de una línea**: `estado`, `anim`, `pcm` (voz), `escucha`, `latido`, `boton`, `comando`… (detalle en la documentación, cap. 7.3).

Diagramas UML (casos de uso, clases, secuencia, estados, actividad y despliegue): [`docs/img`](docs/img) y capítulo 5 de la [documentación](docs/DESOFI_Documentacion_Final.pdf).

## Estructura del repositorio

```
├── 02_diseno_3d_e_imagenes/   carcasa paramétrica (OpenSCAD / Python + trimesh), STL e imágenes
├── 03_firmware/DESOFI_banco_pruebas/
│   ├── desofi_fw/             firmware del ESP32-S3 (Arduino + FreeRTOS)
│   ├── pruebas_host/          145 pruebas automáticas en la PC (make pruebas)
│   ├── pruebas_modulo/        un sketch de prueba por componente
│   └── wokwi/                 simulación
├── 04_vision/                 app de escritorio: visión, fatiga, voz, diálogos, interfaz web
│   ├── desofi_app.py          punto de entrada
│   ├── app_web/               interfaz (HTML/JS)
│   └── modelos/               modelos entrenados (ver LEEME_MODELOS.md)
├── 05_voz/                    dataset, entrenamiento y exportación de la DS-CNN; voces neurales
├── docs/                      documentación final (PDF) e imágenes
└── DESOFI_APP.bat · DESOFI_APP_DEMO.bat · CREAR_ACCESO_DIRECTO.bat
```

## Instalación (Windows 10/11)

```bat
:: 1. Entorno de Python 3.12 (fuera de la carpeta del proyecto)
py -3.12 -m venv C:\DESOFI\vision\desofi_env
C:\DESOFI\vision\desofi_env\Scripts\python.exe -m pip install -r requirements.txt

:: 2. Configuración inicial
copy 04_vision\app_config.example.json 04_vision\app_config.json

:: 3. (Opcional) modelo de 68 puntos: ver 04_vision\modelos\LEEME_MODELOS.md

:: 4. Abrir
DESOFI_APP.bat          :: con cámara y dispositivo
DESOFI_APP_DEMO.bat     :: modo demo: sin cámara, sin ESP32 y sin modelos
```

`CREAR_ACCESO_DIRECTO.bat` crea un acceso «DESOFI» con icono en el escritorio. La interfaz se abre en `http://127.0.0.1:8765`.

### Firmware

1. Arduino IDE 2.3 + núcleo **esp32 de Espressif ≥ 3.x** (probado 4.0.0).
2. Bibliotecas: Adafruit GFX, Adafruit GC9A01A, Adafruit NeoPixel, ArduinoJson 7.
3. Placa **ESP32S3 Dev Module** · Flash 16 MB · *16M Flash (3MB APP/9.9MB FATFS)* · PSRAM **OPI** · USB CDC On Boot **Enabled**.
4. Abrir `03_firmware/DESOFI_banco_pruebas/desofi_fw/desofi_fw.ino` y subir.

Pruebas de la lógica en Linux/WSL: `cd 03_firmware/DESOFI_banco_pruebas/pruebas_host && make pruebas`.

## Hardware

| Módulo | Pines (GPIO) |
|---|---|
| Micrófono INMP441 | SCK 4 · WS 5 · SD 6 |
| Amplificador MAX98357A | DIN 7 · BCLK 15 · LRC 16 · SD 8 |
| Pantalla GC9A01 | MOSI 11 · SCK 12 · CS 10 · DC 9 · RST 14 · BL 21 |
| Halo WS2812B (16 LED) | DI 18 (por 330 Ω, 1N4007 y 1000 µF) |
| Botones | TOQUE 13 · HABLAR 1 · SILENCIAR 2 · VOL− 40 · VOL+ 39 |

## Privacidad

Las imágenes y audios se procesan **solo en la computadora del usuario**. Las fotos, audios y sesiones de entrenamiento **no** forman parte de este repositorio (`.gitignore`). La vista desde el celular exige un token generado por la app.

## Datasets y referencias

MRL Eye (Fusek, 2018) · CEW (Song et al., 2014) · YawDD (Abtahi et al., 2014) · Speech Commands v0.02 (Warden, 2018) · MSWC (Mazumder et al., 2021) · YuNet (Wu et al., 2023) · dlib 68 puntos (Kazemi y Sullivan, 2014) · EAR (Soukupová y Čech, 2016). Lista completa en APA 7 en la documentación.

## Documentación

📘 **[Documentación técnica final (PDF)](docs/DESOFI_Documentacion_Final.pdf)**: requerimientos (ISO/IEC/IEEE 29148), arquitectura (arc42 / IEEE 1016), diagramas UML, hardware, firmware, aplicación, model cards, pruebas, manual de instalación y de usuario.
