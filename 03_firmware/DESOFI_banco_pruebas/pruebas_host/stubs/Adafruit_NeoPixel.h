#pragma once
#include <stdint.h>
#define NEO_GRB 0x52
#define NEO_KHZ800 0x0000
typedef uint16_t neoPixelType;
class Adafruit_NeoPixel {
 public:
  Adafruit_NeoPixel(uint16_t n, int16_t pin, neoPixelType t = NEO_GRB + NEO_KHZ800) : n_(n) {}
  void begin() {}
  void show() {}
  void clear() {}
  void setBrightness(uint8_t) {}
  void setPixelColor(uint16_t i, uint8_t r, uint8_t g, uint8_t b) {}
  uint16_t numPixels() const { return n_; }
 private:
  uint16_t n_;
};
