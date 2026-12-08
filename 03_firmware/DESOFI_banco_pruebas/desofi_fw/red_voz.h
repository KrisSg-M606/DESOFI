// DESOFÍ · Inferencia de la DS-CNN de voz en C puro (sin librerías). Pesos en red_voz_pesos.h.
#pragma once
#include <stdint.h>

#if __has_include("red_voz_pesos.h")
#define DESOFI_VOZ 1
#else
#define DESOFI_VOZ 0
#endif

// mfcc: 49 x 10 (salida de mfccCalcular). prob: 13 probabilidades. Devuelve la clase más probable.
int redVozClasificar(const float *mfcc, float *prob);
// Atajo: audio de 1 s (16 000 muestras) → clase; conf = probabilidad de esa clase.
int redVozDesdeAudio(const int16_t *audio, float *conf, float *prob = nullptr);
const char *redVozNombre(int clase);
