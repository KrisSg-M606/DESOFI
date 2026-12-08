// =============================================================================
// DESOFÍ · Prueba 01 · Pantalla redonda GC9A01 (Waveshare 1.28")
//
// Conexiones (solo esta prueba):
//   Pantalla VCC → 3V3 (J1-2)      GND → G (J1-22)
//   DIN → GPIO11 (J1-17)   CLK → GPIO12 (J1-18)   CS → GPIO10 (J1-16)
//   DC  → GPIO9  (J1-15)   RST → GPIO14 (J1-20)   BL → GPIO21 (J3-18)
//
// Qué debes ver (PASA si todo se cumple):
//   1. Rojo, verde, azul, blanco y negro de pantalla completa, sin franjas.
//      Si los colores salen invertidos (rojo como cian), anota «invertir = sí».
//   2. Un círculo que toca el borde de la pantalla de forma pareja y una cruz centrada.
//   3. El monitor serie reporta el tiempo por cuadro completo: debe ser < 25 ms.
//   4. La luz de fondo baja y sube suave (si no cambia: revisa el cable BL).
//   5. Al final, dos ojos que parpadean cada 3 s (prueba de que no se congela).
// Fallas comunes: pantalla blanca = DC o CS cruzados; nada = sin 3V3 o RST suelto.
// =============================================================================
#include <Adafruit_GC9A01A.h>
#include <Adafruit_GFX.h>
#include <SPI.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_TFT_MOSI = 11, PIN_TFT_SCK = 12, PIN_TFT_CS = 10, PIN_TFT_DC = 9, PIN_TFT_RST = 14, PIN_TFT_BL = 21;
Adafruit_GC9A01A tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
GFXcanvas16 *lienzo = nullptr;

void ojos(bool abiertos) {
  tft.fillCircle(120, 120, 119, 0x0863);
  int h = abiertos ? 74 : 6;
  tft.fillRoundRect(76 - 23, 105 - h / 2, 46, h, h < 46 ? h / 2 : 23, GC9A01A_WHITE);
  tft.fillRoundRect(164 - 23, 105 - h / 2, 46, h, h < 46 ? h / 2 : 23, GC9A01A_WHITE);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 01: pantalla GC9A01 ===");
  ledcAttach(PIN_TFT_BL, 5000, 8);
  ledcWrite(PIN_TFT_BL, 255);
  SPI.begin(PIN_TFT_SCK, -1, PIN_TFT_MOSI, -1);
  tft.begin(80000000);

  const uint16_t colores[] = {GC9A01A_RED, GC9A01A_GREEN, GC9A01A_BLUE, GC9A01A_WHITE, GC9A01A_BLACK};
  const char *nombres[] = {"rojo", "verde", "azul", "blanco", "negro"};
  for (int i = 0; i < 5; i++) {
    tft.fillScreen(colores[i]);
    Serial.printf("  1. Pantalla completa: %s\n", nombres[i]);
    delay(700);
  }

  tft.fillScreen(GC9A01A_BLACK);
  tft.drawCircle(120, 120, 119, GC9A01A_WHITE);
  tft.drawCircle(120, 120, 118, GC9A01A_WHITE);
  tft.drawFastHLine(100, 120, 40, GC9A01A_YELLOW);
  tft.drawFastVLine(120, 100, 40, GC9A01A_YELLOW);
  tft.setTextColor(GC9A01A_WHITE);
  tft.setTextSize(3);
  tft.setCursor(66, 160);
  tft.print("DESOFI");
  Serial.println("  2. Círculo de borde y cruz al centro: ¿se ven parejos?");
  delay(2500);

  lienzo = new GFXcanvas16(240, 240);
  if (!lienzo || !lienzo->getBuffer()) {
    Serial.println("  ERROR: no hay memoria para el lienzo de 240x240");
  } else {
    uint32_t t0 = millis();
    for (int k = 0; k < 20; k++) {
      lienzo->fillScreen(k % 2 ? 0x18E3 : 0x0000);
      lienzo->fillCircle(120, 120, 20 + k * 4, GC9A01A_CYAN);
      tft.drawRGBBitmap(0, 0, lienzo->getBuffer(), 240, 240);
    }
    uint32_t ms = (millis() - t0) / 20;
    Serial.printf("  3. Cuadro completo: %lu ms (%s)\n", (unsigned long)ms, ms < 25 ? "PASA" : "LENTO: revisa cables cortos y 80 MHz");
  }

  Serial.println("  4. Luz de fondo: bajando y subiendo");
  for (int b = 255; b >= 0; b -= 5) {
    ledcWrite(PIN_TFT_BL, b);
    delay(12);
  }
  for (int b = 0; b <= 255; b += 5) {
    ledcWrite(PIN_TFT_BL, b);
    delay(12);
  }
  tft.fillScreen(GC9A01A_BLACK);
  ojos(true);
  Serial.println("  5. Ojos parpadeando. Prueba terminada.");
}

void loop() {
  static uint32_t t = 0;
  if (millis() - t > 3000) {
    t = millis();
    ojos(false);
    delay(120);
    ojos(true);
  }
}
