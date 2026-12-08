// DESOFÍ · MFCC del modelo de voz (igual que voz_mfcc.py). 16 kHz, 1 s → 49 x 10.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define MFCC_SR 16000
#define MFCC_MUESTRAS 16000
#define MFCC_VENTANA 480
#define MFCC_SALTO 320
#define MFCC_NFFT 512
#define MFCC_NBINS 257
#define MFCC_NMEL 40
#define MFCC_NMFCC 10
#define MFCC_CUADROS 49

// Prepara tablas (ventana, filtros mel, DCT). Llamar una vez al arrancar.
void mfccIniciar();
// audio: MFCC_MUESTRAS muestras int16 → salida[MFCC_CUADROS * MFCC_NMFCC] (fila = cuadro).
void mfccCalcular(const int16_t *audio, float *salida);
// De una grabación más larga devuelve el índice donde empieza el segundo con más energía.
size_t mfccInicioMejorSegundo(const int16_t *audio, size_t n);
