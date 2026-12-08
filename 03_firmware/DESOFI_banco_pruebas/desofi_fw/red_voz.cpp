// DESOFÍ · DS-CNN de voz: conv 10x4/2 + 4 bloques (depthwise 3x3 + pointwise 1x1) + promedio + densa.
// Mismo cálculo que Keras con padding "same" (BatchNorm ya viene fusionado en los pesos).
#include "red_voz.h"

// Sin red_voz_pesos.h (aún no se entrena el modelo) este archivo compila vacío y DESOFI_VOZ queda en 0.
#if __has_include("red_voz_pesos.h")

#include <math.h>
#include <string.h>

#include "mfcc.h"
#include "red_voz_pesos.h"

#define H0 VOZ_CUADROS        // 49
#define W0 VOZ_NMFCC          // 10
#define H1 ((H0 + 1) / 2)     // 25
#define W1 ((W0 + 1) / 2)     // 5
#define C VOZ_FILTROS         // 64

static float bufA_[H1 * W1 * C], bufB_[H1 * W1 * C];

static inline float relu(float v) { return v > 0 ? v : 0; }

static void conv0(const float *x, float *y) {  // x: H0 x W0 (1 canal), pesos HWIO (10,4,1,C)
  const int KH = 10, KW = 4;
  const int padT = ((H1 - 1) * 2 + KH - H0) / 2, padL = ((W1 - 1) * 2 + KW - W0) / 2;  // 4, 1
  for (int oh = 0; oh < H1; oh++)
    for (int ow = 0; ow < W1; ow++) {
      float *o = y + (oh * W1 + ow) * C;
      for (int c = 0; c < C; c++) o[c] = VOZ_CONV0_B[c];
      for (int kh = 0; kh < KH; kh++) {
        int ih = oh * 2 + kh - padT;
        if (ih < 0 || ih >= H0) continue;
        for (int kw = 0; kw < KW; kw++) {
          int iw = ow * 2 + kw - padL;
          if (iw < 0 || iw >= W0) continue;
          float v = x[ih * W0 + iw];
          const float *w = VOZ_CONV0_W + (kh * KW + kw) * C;
          for (int c = 0; c < C; c++) o[c] += v * w[c];
        }
      }
      for (int c = 0; c < C; c++) o[c] = relu(o[c]);
    }
}

static void depthwise(const float *x, float *y, const float *W, const float *B) {  // 3x3, same, pesos (3,3,C,1)
  for (int oh = 0; oh < H1; oh++)
    for (int ow = 0; ow < W1; ow++) {
      float *o = y + (oh * W1 + ow) * C;
      for (int c = 0; c < C; c++) o[c] = B[c];
      for (int kh = 0; kh < 3; kh++) {
        int ih = oh + kh - 1;
        if (ih < 0 || ih >= H1) continue;
        for (int kw = 0; kw < 3; kw++) {
          int iw = ow + kw - 1;
          if (iw < 0 || iw >= W1) continue;
          const float *xi = x + (ih * W1 + iw) * C, *w = W + (kh * 3 + kw) * C;
          for (int c = 0; c < C; c++) o[c] += xi[c] * w[c];
        }
      }
      for (int c = 0; c < C; c++) o[c] = relu(o[c]);
    }
}

static void pointwise(const float *x, float *y, const float *W, const float *B) {  // 1x1, pesos (1,1,C,C)
  for (int p = 0; p < H1 * W1; p++) {
    const float *xi = x + p * C;
    float *o = y + p * C;
    for (int co = 0; co < C; co++) o[co] = B[co];
    for (int ci = 0; ci < C; ci++) {
      float v = xi[ci];
      const float *w = W + ci * C;
      for (int co = 0; co < C; co++) o[co] += v * w[co];
    }
    for (int co = 0; co < C; co++) o[co] = relu(o[co]);
  }
}

int redVozClasificar(const float *mfcc, float *prob) {
  float x[H0 * W0];
  for (int i = 0; i < H0 * W0; i++) x[i] = (mfcc[i] - VOZ_MU[i % W0]) / VOZ_SD[i % W0];
  conv0(x, bufA_);
  for (int b = 1; b <= VOZ_BLOQUES; b++) {
    depthwise(bufA_, bufB_, VOZ_DW_W(b), VOZ_DW_B(b));
    pointwise(bufB_, bufA_, VOZ_PW_W(b), VOZ_PW_B(b));
  }
  float media[C] = {0};
  for (int p = 0; p < H1 * W1; p++)
    for (int c = 0; c < C; c++) media[c] += bufA_[p * C + c];
  for (int c = 0; c < C; c++) media[c] /= (H1 * W1);
  float logit[VOZ_CLASES], mx = -1e30f;
  for (int k = 0; k < VOZ_CLASES; k++) {
    float s = VOZ_DENSA_B[k];
    for (int c = 0; c < C; c++) s += media[c] * VOZ_DENSA_W[c * VOZ_CLASES + k];
    logit[k] = s;
    if (s > mx) mx = s;
  }
  float suma = 0;
  int mejor = 0;
  for (int k = 0; k < VOZ_CLASES; k++) {
    prob[k] = expf(logit[k] - mx);
    suma += prob[k];
  }
  for (int k = 0; k < VOZ_CLASES; k++) {
    prob[k] /= suma;
    if (prob[k] > prob[mejor]) mejor = k;
  }
  return mejor;
}

int redVozDesdeAudio(const int16_t *audio, float *conf, float *prob) {
  static float feats[MFCC_CUADROS * MFCC_NMFCC];
  float p[VOZ_CLASES];
  mfccCalcular(audio, feats);
  int k = redVozClasificar(feats, prob ? prob : p);
  if (conf) *conf = (prob ? prob : p)[k];
  return k;
}

const char *redVozNombre(int clase) { return clase >= 0 && clase < VOZ_CLASES ? VOZ_NOMBRES[clase] : "?"; }

#endif  // __has_include("red_voz_pesos.h")
