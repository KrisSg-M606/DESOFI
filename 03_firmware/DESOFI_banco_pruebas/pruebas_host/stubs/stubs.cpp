// Implementación de los stubs (solo para compilar y correr en la computadora)
#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
WiFiStub WiFi;
#ifdef STUB_VIVO
// Modo «vivo»: tiempo real y entrada por stdin (para probar el enlace con la PC)
#include <fcntl.h>
#include <unistd.h>

#include <chrono>
#include <string>
static const auto T0 = std::chrono::steady_clock::now();
uint32_t millis() {
  return (uint32_t)std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - T0).count();
}
void delay(uint32_t ms) { usleep(ms * 1000); }
static std::string entrada;
static void bombear() {
  static bool listo = false;
  if (!listo) {
    fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);
    listo = true;
  }
  char b[512];
  ssize_t n;
  while ((n = ::read(0, b, sizeof(b))) > 0) entrada.append(b, (size_t)n);
}
int HWSerial::available() {
  bombear();
  return (int)entrada.size();
}
int HWSerial::read() {
  bombear();
  if (entrada.empty()) return -1;
  int c = (uint8_t)entrada[0];
  entrada.erase(0, 1);
  return c;
}
#else
static uint32_t reloj = 0;
uint32_t millis() { return reloj += 1; }
void delay(uint32_t ms) { reloj += ms; }
int HWSerial::available() { return 0; }
int HWSerial::read() { return -1; }
#endif
void pinMode(uint8_t, uint8_t) {}
int digitalRead(uint8_t) { return HIGH; }
void digitalWrite(uint8_t, uint8_t) {}
uint32_t touchRead(uint8_t) { return 20000; }
bool ledcAttach(uint8_t, uint32_t, uint8_t) { return true; }
uint32_t ledcWriteTone(uint8_t, uint32_t f) { return f; }
bool ledcWrite(uint8_t, uint32_t) { return true; }
uint32_t esp_random() { return 12345; }
int xTaskCreatePinnedToCore(TaskFunction_t, const char *, uint32_t, void *, int, void *, int) { return 1; }
void EspClass::restart() {}
uint32_t EspClass::getFreeHeap() { return 300000; }
uint32_t EspClass::getFreePsram() { return 8000000; }
uint32_t EspClass::getPsramSize() { return 8388608; }
void tone(uint8_t, unsigned int, unsigned long) {}
void noTone(uint8_t) {}
esp_reset_reason_t esp_reset_reason() { return ESP_RST_POWERON; }
void *ps_malloc(size_t n) { return malloc(n); }
bool psramFound() { return true; }
void vTaskDelay(uint32_t) {}
// Cola mínima (los botones no existen en la PC: la tarea no se ejecuta)
QueueHandle_t xQueueCreate(uint32_t, uint32_t) { return (QueueHandle_t)1; }
int xQueueSend(QueueHandle_t, const void *, TickType_t) { return 1; }
int xQueueReceive(QueueHandle_t, void *, TickType_t) { return 0; }
int xQueueOverwrite(QueueHandle_t, const void *) { return 1; }
uint32_t uxQueueMessagesWaiting(QueueHandle_t) { return 0; }
TickType_t xTaskGetTickCount() { return millis(); }
void vTaskDelayUntil(TickType_t *u, TickType_t t) { *u += t; }
EspClass ESP;
String HWSerial::readStringUntil(char fin) {
  std::string s;
  uint32_t t0 = millis();
  while (millis() - t0 < 1000) {  // como Arduino: espera hasta 1 s
    int c = read();
    if (c < 0) {
      delay(1);
      continue;
    }
    if (c == fin) break;
    s += (char)c;
  }
  return String(s);
}
HWSerial Serial;
SPIClass SPI;
