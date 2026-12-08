// DESOFÍ · Animaciones del halo (anillo WS2812). Calcula los colores de cada
// LED; el envío al anillo lo hace Adafruit_NeoPixel en el programa principal.
#pragma once
#include <stdint.h>

#include "app.h"

class HaloRender {
 public:
  static const uint8_t MAX_LEDS = 24;
  // Escribe n colores RGB (ya con corrección gamma) en out. Hace un fundido
  // suave (~0.7 s) entre estados para que el halo nunca «brinque».
  void calcular(const HaloVista &h, uint32_t ahora, uint8_t out[][3], uint8_t n);

 private:
  float cur_[MAX_LEDS][3] = {};
  uint32_t tPrev_ = 0;
  bool init_ = false;
};
