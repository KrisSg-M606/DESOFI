// Stub: misma interfaz que usa el firmware (begin + Adafruit_GFX)
#pragma once
#include <Adafruit_GFX.h>
#define GC9A01A_BLACK 0x0000
#define GC9A01A_BLUE 0x001F
#define GC9A01A_GREEN 0x07E0
#define GC9A01A_CYAN 0x07FF
#define GC9A01A_RED 0xF800
#define GC9A01A_YELLOW 0xFFE0
#define GC9A01A_WHITE 0xFFFF
class Adafruit_GC9A01A : public Adafruit_GFX {
 public:
  Adafruit_GC9A01A(int16_t cs, int16_t dc, int16_t rst = -1) : Adafruit_GFX(240, 240) {}
  void begin(uint32_t freq = 0) {}
  void drawPixel(int16_t, int16_t, uint16_t) override {}
};
