// DESOFÍ · Animaciones del halo (ver halo.h)
#include "halo.h"

#include <math.h>

static const float PI2 = 6.2831853f;

static uint8_t gamma8(float v) {  // v en 0–255
  if (v <= 0) return 0;
  if (v >= 255) return 255;
  return (uint8_t)(powf(v / 255.0f, 2.2f) * 255.0f + 0.5f);
}

void HaloRender::calcular(const HaloVista &h, uint32_t t, uint8_t out[][3], uint8_t n) {
  if (n > MAX_LEDS) n = MAX_LEDS;
  float dt = init_ ? (float)(uint32_t)(t - tPrev_) : 1000.0f;
  init_ = true;
  tPrev_ = t;
  float a = dt / 250.0f;  // constante de tiempo del fundido
  if (a > 1) a = 1;

  float base = h.brillo / 255.0f;
  float fase = h.periodo ? (float)(t % h.periodo) / (float)h.periodo : 0.0f;
  for (uint8_t i = 0; i < n; i++) {
    float k = 0;
    switch (h.modo) {
      case H_FIJO: k = 1; break;
      case H_RESPIRA: k = 0.12f + 0.88f * (0.5f - 0.5f * cosf(PI2 * fase)); break;
      case H_PULSO: {
        float s = 0.5f - 0.5f * cosf(PI2 * fase);
        k = 0.1f + 0.9f * s * s * s;
        break;
      }
      case H_GIRA: {  // cometa: cabeza brillante y cola que se apaga
        float cabeza = fase * n;
        float d = cabeza - i;
        while (d < -1) d += n;
        while (d >= n - 1) d -= n;
        if (d < 0) k = 1 + d;  // el LED al que va llegando la cabeza
        else k = d < 5 ? (1 - d / 5) * (1 - d / 5) : 0.04f;
        if (k < 0.04f) k = 0.04f;
        break;
      }
      default: k = 0; break;
    }
    float objetivo[3] = {h.r * base * k, h.g * base * k, h.b * base * k};
    for (uint8_t c = 0; c < 3; c++) {
      // Fijo y apagado se funden suavemente (~0.7 s); las animaciones ya son suaves por sí solas
      float sig = (h.modo == H_FIJO || h.modo == H_APAGADO) ? a : 1.0f;
      cur_[i][c] += (objetivo[c] - cur_[i][c]) * sig;
      out[i][c] = gamma8(cur_[i][c]);
    }
  }
}
