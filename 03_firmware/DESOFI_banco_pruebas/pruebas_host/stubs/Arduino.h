// Stub mínimo de Arduino/ESP32 para compilar el firmware en la computadora.
// Solo sirve para revisar que el código compila; no simula el hardware.
#pragma once
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <string>

#include "Print.h"
class String {
 public:
  String(const char *s = "") : s_(s ? s : "") {}
  String(const std::string &s) : s_(s) {}
  const char *c_str() const { return s_.c_str(); }
  unsigned int length() const { return (unsigned int)s_.size(); }
  void trim() {
    size_t a = s_.find_first_not_of(" \t\r\n"), b = s_.find_last_not_of(" \t\r\n");
    s_ = a == std::string::npos ? "" : s_.substr(a, b - a + 1);
  }
  bool startsWith(const char *p) const { return s_.rfind(p, 0) == 0; }
  String substring(unsigned int a) const { return String(a < s_.size() ? s_.substr(a) : std::string()); }
  long toInt() const { return atol(s_.c_str()); }
  float toFloat() const { return (float)atof(s_.c_str()); }
  bool operator==(const char *o) const { return s_ == o; }
  std::string s_;
};
inline size_t Print::printf(const char *fmt, ...) {
  char b[512];
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(b, sizeof(b), fmt, ap);
  va_end(ap);
  return n > 0 ? print(b) : 0;
}
#define PROGMEM
#define radians(d) ((d) * 0.017453292519943295)
#define degrees(r) ((r) * 57.29577951308232)
#define F(s) ((const __FlashStringHelper *)(s))
#define ESP_ARDUINO_VERSION_MAJOR 3
#define LOW 0
#define HIGH 1
#define INPUT 0x01
#define OUTPUT 0x03
#define INPUT_PULLUP 0x05
typedef bool boolean;
typedef uint8_t byte;
uint32_t millis();
void delay(uint32_t ms);
void pinMode(uint8_t p, uint8_t m);
int digitalRead(uint8_t p);
void digitalWrite(uint8_t p, uint8_t v);
uint32_t touchRead(uint8_t p);
bool ledcAttach(uint8_t pin, uint32_t freq, uint8_t res);
uint32_t ledcWriteTone(uint8_t pin, uint32_t freq);
bool ledcWrite(uint8_t pin, uint32_t duty);
uint32_t esp_random();
void tone(uint8_t pin, unsigned int f, unsigned long d = 0);
void noTone(uint8_t pin);
typedef enum { ESP_RST_UNKNOWN, ESP_RST_POWERON, ESP_RST_EXT, ESP_RST_SW, ESP_RST_PANIC, ESP_RST_INT_WDT, ESP_RST_TASK_WDT, ESP_RST_WDT, ESP_RST_DEEPSLEEP, ESP_RST_BROWNOUT, ESP_RST_SDIO } esp_reset_reason_t;
esp_reset_reason_t esp_reset_reason();
void *ps_malloc(size_t n);
bool psramFound();
uint32_t ESP_getFreeHeap();
#define portMAX_DELAY 0xFFFFFFFF
typedef uint32_t TickType_t;
typedef void *QueueHandle_t;
#define pdTRUE 1
#define pdPASS 1
QueueHandle_t xQueueCreate(uint32_t n, uint32_t tam);
int xQueueSend(QueueHandle_t q, const void *item, TickType_t espera);
int xQueueReceive(QueueHandle_t q, void *item, TickType_t espera);
int xQueueOverwrite(QueueHandle_t q, const void *item);
uint32_t uxQueueMessagesWaiting(QueueHandle_t q);
TickType_t xTaskGetTickCount();
void vTaskDelayUntil(TickType_t *ultimo, TickType_t ticks);
void vTaskDelay(uint32_t);
#define pdMS_TO_TICKS(x) (x)
typedef void (*TaskFunction_t)(void *);
int xTaskCreatePinnedToCore(TaskFunction_t f, const char *n, uint32_t st, void *p, int prio, void *h, int core);
struct EspClass { void restart(); uint32_t getFreeHeap(); uint32_t getFreePsram(); uint32_t getPsramSize(); };
extern EspClass ESP;
class HWSerial : public Print {
 public:
  void begin(unsigned long) {}
  void setRxBufferSize(size_t) {}
  int available();
  int read();
  String readStringUntil(char fin);
  size_t write(uint8_t c) override {
    int r = fputc(c, stdout);
    if (c == '\n') fflush(stdout);
    return r == EOF ? 0 : 1;
  }
  using Print::write;
  explicit operator bool() const { return true; }
};
extern HWSerial Serial;
