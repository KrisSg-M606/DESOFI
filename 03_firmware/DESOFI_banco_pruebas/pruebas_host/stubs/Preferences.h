#pragma once
#include <stddef.h>
#include <stdint.h>
class Preferences {
 public:
  bool begin(const char *, bool = false) { return true; }
  uint8_t getUChar(const char *, uint8_t d = 0) { return d; }
  bool getBool(const char *, bool d = false) { return d; }
  size_t putUChar(const char *, uint8_t) { return 1; }
  size_t putBool(const char *, bool) { return 1; }
};
