// =============================================================================
// DESOFÍ · Prueba 07 · Energía con todo encendido (antes de cerrar la carcasa)
//
// Conexiones: TODO el circuito armado en la protoboard, con la placa de
// distribución (fusible 1.5 A, capacitor 1000 µF, diodo, 330 Ω) y alimentado
// por el USB-C de la base desde el cargador de 5 V y 3 A.
// Pon un medidor USB (amperímetro) entre el cargador y el cable.
//
// Durante 60 s se repite: pantalla blanca al 100 %, halo blanco cálido al 70 %,
// tono de 1 kHz al volumen máximo del firmware (−6 dBFS) y búsqueda de Wi-Fi.
//
// PASA si:
//   1. La tarjeta NO se reinicia (al arrancar dice el motivo del último reinicio;
//      «BROWNOUT» = caída de voltaje: la fuente o el cable no aguantan).
//   2. El medidor marca ≤ 1.5 A en los picos y ≈ 0.6–0.9 A en promedio.
//   3. El fusible PTC no se calienta (si se calienta: hay un corto o sobra consumo).
// Repite la prueba con el USB de la PC: el firmware final limita halo y volumen.
// =============================================================================
#include <Adafruit_GC9A01A.h>
#include <Adafruit_GFX.h>
#include <Adafruit_NeoPixel.h>
#include <ESP_I2S.h>
#include <SPI.h>
#include <WiFi.h>
#include <esp_system.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_TFT_MOSI = 11, PIN_TFT_SCK = 12, PIN_TFT_CS = 10, PIN_TFT_DC = 9, PIN_TFT_RST = 14, PIN_TFT_BL = 21;
const int PIN_HALO = 18;
const int PIN_AMP_DIN = 7, PIN_AMP_BCLK = 15, PIN_AMP_LRC = 16, PIN_AMP_SD = 8;
Adafruit_GC9A01A tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
Adafruit_NeoPixel anillo(16, PIN_HALO, NEO_GRB + NEO_KHZ800);
I2SClass amp;

const char *motivo(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON: return "encendido normal";
    case ESP_RST_BROWNOUT: return "BROWNOUT (caída de voltaje) ← la fuente no aguanta";
    case ESP_RST_PANIC: return "error del programa (panic)";
    case ESP_RST_SW: return "reinicio por software";
    case ESP_RST_EXT: return "botón RST";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "watchdog";
    default: return "otro";
  }
}

void tono(uint32_t ms) {
  int16_t buf[256];
  static float fase = 0;
  for (uint32_t k = 0; k < 16000UL * ms / 1000; k += 256) {
    for (int i = 0; i < 256; i++) {
      buf[i] = (int16_t)(16000 * sinf(fase));
      fase += 6.2831853f * 1000 / 16000;
      if (fase > 6.2831853f) fase -= 6.2831853f;
    }
    amp.write((uint8_t *)buf, sizeof(buf));
  }
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 07: energía ===");
  Serial.printf("  Motivo del último reinicio: %s\n", motivo(esp_reset_reason()));
  Serial.printf("  PSRAM: %s · memoria libre: %lu bytes\n", psramFound() ? "sí" : "NO (revisa OPI PSRAM)",
                (unsigned long)ESP.getFreeHeap());
  ledcAttach(PIN_TFT_BL, 5000, 8);
  ledcWrite(PIN_TFT_BL, 255);
  SPI.begin(PIN_TFT_SCK, -1, PIN_TFT_MOSI, -1);
  tft.begin(80000000);
  tft.fillScreen(GC9A01A_WHITE);
  anillo.begin();
  for (int i = 0; i < 16; i++) anillo.setPixelColor(i, 178, 103, 29);  // blanco cálido al 70 %
  anillo.show();
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);
  amp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  amp.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  WiFi.mode(WIFI_STA);
  Serial.println("  60 s de carga máxima. Mira el medidor USB.");
}

void loop() {
  static uint32_t t0 = millis(), ciclos = 0;
  if (millis() - t0 > 60000) {
    Serial.printf("  Terminó sin reiniciarse (%lu ciclos). PASA si el medidor no pasó de 1.5 A.\n", (unsigned long)ciclos);
    anillo.clear();
    anillo.show();
    ledcWrite(PIN_TFT_BL, 40);
    while (true) delay(1000);
  }
  if (WiFi.scanComplete() != WIFI_SCAN_RUNNING) {  // búsqueda en segundo plano: picos del radio
    WiFi.scanDelete();
    WiFi.scanNetworks(true);
  }
  tono(500);
  delay(500);
  ciclos++;
  Serial.printf("  ciclo %lu · %lu s\n", (unsigned long)ciclos, (unsigned long)((millis() - t0) / 1000));
}
