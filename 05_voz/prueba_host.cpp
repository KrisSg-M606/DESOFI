// DESOFÍ · Prueba en la PC: el MFCC y la red en C deben dar lo mismo que Python.
//   g++ -O2 -std=c++17 -I. -I<carpeta con red_voz_pesos.h y prueba_vectores.h> prueba_host.cpp mfcc.cpp red_voz.cpp -o prueba && ./prueba
#include <math.h>
#include <stdio.h>

#include "mfcc.h"
#include "prueba_vectores.h"
#include "red_voz.h"
#include "red_voz_pesos.h"

int main() {
  static float feats[MFCC_CUADROS * MFCC_NMFCC];
  mfccIniciar();
  mfccCalcular(PRUEBA_AUDIO, feats);
  float err = 0, escala = 0;
  for (int i = 0; i < MFCC_CUADROS * MFCC_NMFCC; i++) {
    err = fmaxf(err, fabsf(feats[i] - PRUEBA_MFCC[i]));
    escala = fmaxf(escala, fabsf(PRUEBA_MFCC[i]));
  }
  float prob[VOZ_CLASES];
  int k = redVozClasificar(feats, prob);
  float errp = 0;
  int kpy = 0;
  for (int i = 0; i < VOZ_CLASES; i++) {
    errp = fmaxf(errp, fabsf(prob[i] - PRUEBA_PROB[i]));
    if (PRUEBA_PROB[i] > PRUEBA_PROB[kpy]) kpy = i;
  }
  printf("MFCC: error máximo %.5f (escala %.2f)\n", err, escala);
  printf("Red: clase C=%s  Python=%s  error máximo de probabilidad %.5f\n", redVozNombre(k), VOZ_NOMBRES[kpy], errp);
  bool ok = err < 0.02f * (escala > 1 ? escala : 1) && errp < 0.01f && k == kpy;
  printf(ok ? "PASA\n" : "FALLA\n");
  return ok ? 0 : 1;
}
