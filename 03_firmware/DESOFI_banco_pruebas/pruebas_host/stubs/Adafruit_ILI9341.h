// Stub: misma interfaz que usa el firmware (begin + Adafruit_GFX)
#pragma once
#include <Adafruit_GFX.h>
#define ILI9341_BLACK 0x0000
class Adafruit_ILI9341 : public Adafruit_GFX {
 public:
  Adafruit_ILI9341(int16_t cs, int16_t dc, int16_t rst = -1) : Adafruit_GFX(240, 320) {}
  void begin(uint32_t freq = 0) {}
  void drawPixel(int16_t, int16_t, uint16_t) override {}
};
