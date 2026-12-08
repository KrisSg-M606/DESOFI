// Stub con las mismas firmas que libraries/ESP_I2S/src/ESP_I2S.h (núcleo esp32 3.3.x)
#pragma once
#include <stddef.h>
#include <stdint.h>
typedef enum { I2S_MODE_STD, I2S_MODE_TDM, I2S_MODE_PDM_TX, I2S_MODE_PDM_RX } i2s_mode_t;
typedef enum { I2S_DATA_BIT_WIDTH_8BIT = 8, I2S_DATA_BIT_WIDTH_16BIT = 16, I2S_DATA_BIT_WIDTH_24BIT = 24, I2S_DATA_BIT_WIDTH_32BIT = 32 } i2s_data_bit_width_t;
typedef enum { I2S_SLOT_MODE_MONO = 1, I2S_SLOT_MODE_STEREO = 2 } i2s_slot_mode_t;
typedef enum { I2S_STD_SLOT_LEFT = 1, I2S_STD_SLOT_RIGHT = 2, I2S_STD_SLOT_BOTH = 3 } i2s_std_slot_mask_t;
typedef enum { I2S_ROLE_MASTER, I2S_ROLE_SLAVE } i2s_role_t;
#define I2S_NUM_0 0
#define I2S_NUM_1 1
#define I2S_NUM_AUTO -1
class I2SClass {
 public:
  explicit I2SClass(int port = I2S_NUM_AUTO) {}
  void setPins(int8_t bclk, int8_t ws, int8_t dout, int8_t din = -1, int8_t mclk = -1) {}
  bool begin(i2s_mode_t mode, uint32_t rate, i2s_data_bit_width_t bits, i2s_slot_mode_t ch, int8_t slot_mask = -1,
             i2s_role_t role = I2S_ROLE_MASTER) { return true; }
  bool end() { return true; }
  // Entrega un tono de 440 Hz (−20 dBFS después de la conversión de la prueba 04),
  // con el formato del INMP441: 24 bits alineados a la izquierda en 32 bits.
  size_t readBytes(char *b, size_t n) {
    static double fase = 0;
    int32_t *p = (int32_t *)b;
    for (size_t i = 0; i < n / 4; i++) {
      p[i] = (int32_t)(3277.0 * 4096.0 * __builtin_sin(fase));
      fase += 2 * 3.141592653589793 * 440 / 16000;
    }
    return n;
  }
  size_t write(const uint8_t *b, size_t n) { return n; }
  size_t write(const void *b, size_t n) { return n; }
  int available() { return 0; }
};
