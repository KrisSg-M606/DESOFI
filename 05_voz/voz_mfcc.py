"""DESOFÍ · MFCC del modelo de voz (definición única, igual en la PC y en la ESP32).

La ESP32 calcula exactamente lo mismo en esp32/mfcc.cpp. Si cambias una constante aquí,
cámbiala allá y vuelve a correr la prueba en host (esp32/prueba_host.cpp).

Entrada: 1 s de audio a 16 kHz en int16 (16 000 muestras), ya convertido como en convertir()
de la prueba 04 (>>12 y filtro de CD), que es como se graba el dataset.
Salida: matriz de 49 cuadros x 10 coeficientes (float32).

Pasos por cuadro (30 ms, salto de 20 ms):
  1. ventana de Hann de 480 muestras, rellenada con ceros a 512
  2. FFT de 512 → potencia |X|^2 de los bins 0..256
  3. 40 filtros mel triangulares (20–7600 Hz)
  4. log(energía + 1e-6)
  5. DCT-II ortonormal → se quedan los 10 primeros coeficientes
"""
import numpy as np

SR = 16000
MUESTRAS = 16000          # 1 s
VENTANA = 480             # 30 ms
SALTO = 320               # 20 ms
NFFT = 512
NBINS = NFFT // 2 + 1     # 257
NMEL = 40
NMFCC = 10
FMIN, FMAX = 20.0, 7600.0
CUADROS = 1 + (MUESTRAS - VENTANA) // SALTO  # 49
LOG_EPS = 1e-6


def hz_a_mel(f):
    return 2595.0 * np.log10(1.0 + f / 700.0)


def mel_a_hz(m):
    return 700.0 * (10.0 ** (m / 2595.0) - 1.0)


def ventana_hann():
    n = np.arange(VENTANA)
    return (0.5 - 0.5 * np.cos(2 * np.pi * n / VENTANA)).astype(np.float32)  # Hann periódica


def banco_mel():
    """Matriz NMEL x NBINS de filtros triangulares (sin normalizar el área)."""
    mels = np.linspace(hz_a_mel(FMIN), hz_a_mel(FMAX), NMEL + 2)
    hz = mel_a_hz(mels)
    bins_hz = np.arange(NBINS) * SR / NFFT
    banco = np.zeros((NMEL, NBINS), dtype=np.float32)
    for m in range(NMEL):
        izq, centro, der = hz[m], hz[m + 1], hz[m + 2]
        sube = (bins_hz - izq) / (centro - izq)
        baja = (der - bins_hz) / (der - centro)
        banco[m] = np.maximum(0.0, np.minimum(sube, baja))
    return banco


def matriz_dct():
    """DCT-II ortonormal: NMFCC x NMEL."""
    k = np.arange(NMFCC)[:, None]
    n = np.arange(NMEL)[None, :]
    d = np.cos(np.pi * k * (2 * n + 1) / (2 * NMEL)) * np.sqrt(2.0 / NMEL)
    d[0] *= 1.0 / np.sqrt(2.0)
    return d.astype(np.float32)


_HANN, _MEL, _DCT = ventana_hann(), banco_mel(), matriz_dct()


def mfcc(audio_int16):
    """audio: 16 000 muestras int16 → (49, 10) float32."""
    x = np.asarray(audio_int16, dtype=np.float32)[:MUESTRAS] / 32768.0
    if len(x) < MUESTRAS:
        x = np.pad(x, (0, MUESTRAS - len(x)))
    salida = np.empty((CUADROS, NMFCC), dtype=np.float32)
    for i in range(CUADROS):
        cuadro = x[i * SALTO: i * SALTO + VENTANA] * _HANN
        espectro = np.fft.rfft(cuadro, NFFT)
        potencia = (espectro.real ** 2 + espectro.imag ** 2).astype(np.float32)
        energia_mel = _MEL @ potencia
        salida[i] = _DCT @ np.log(energia_mel + LOG_EPS)
    return salida


def recortar_1s(audio_int16):
    """De una grabación de 1.5 s toma el segundo con más energía (donde está la palabra)."""
    a = np.asarray(audio_int16, dtype=np.int16)
    if len(a) <= MUESTRAS:
        return np.pad(a, (0, MUESTRAS - len(a)))
    e = np.convolve(a.astype(np.float32) ** 2, np.ones(1600, dtype=np.float32), "valid")  # energía en 100 ms
    centro = int(np.argmax(e)) + 800
    ini = int(np.clip(centro - MUESTRAS // 2, 0, len(a) - MUESTRAS))
    return a[ini: ini + MUESTRAS]
