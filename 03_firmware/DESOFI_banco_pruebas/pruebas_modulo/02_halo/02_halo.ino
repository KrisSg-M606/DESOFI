// =============================================================================
// DESOFÍ · Prueba 02 · Anillo WS2812B de 16 LED (halo)
//
// Conexiones (solo esta prueba):
//   Anillo 5V → 5V (J1-21)    GND → G (J1-22)
//   Anillo DIN → resistencia de 330 Ω → GPIO18 (J1-11)
//   Capacitor de 1000 µF entre 5V y GND, cerca del anillo (respeta la polaridad)
//   Igual que en la carcasa: diodo 1N4007 en serie con el 5V del anillo (franja
//   hacia el anillo). Baja el 5V a ≈4.3 V para que el anillo entienda los 3.3 V.
//
// Qué debes ver (PASA si todo se cumple):
//   1. Un LED blanco que avanza uno por uno: cuenta 16 y anota si gira en el
//      sentido del reloj (el firmware asume que sí; si no, se ajusta).
//   2. Todo el anillo rojo, luego verde, luego azul (al 30 %).
//   3. Blanco cálido al 15 %, 40 % y 70 % (los tres niveles del toque).
//   4. Un «cometa» azul girando (así se ve cuando DESOFÍ escucha).
// Fallas comunes: nada enciende = DIN al revés (debe ser la flecha de entrada)
// o sin GND común; colores raros o parpadeo = falta el diodo, la resistencia o el capacitor.
// IMPORTANTE: con la tarjeta alimentada por el USB de la PC no pases de 40 %.
// =============================================================================
#include <Adafruit_NeoPixel.h>

const int PIN_HALO = 18, N = 16;
Adafruit_NeoPixel anillo(N, PIN_HALO, NEO_GRB + NEO_KHZ800);

void todos(uint8_t r, uint8_t g, uint8_t b) {
  for (int i = 0; i < N; i++) anillo.setPixelColor(i, r, g, b);
  anillo.show();
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 02: halo de 16 LED ===");
  anillo.begin();
  anillo.clear();
  anillo.show();

  Serial.println("  1. Un LED a la vez: cuenta 16 y fíjate en el sentido de giro");
  for (int i = 0; i < N; i++) {
    anillo.clear();
    anillo.setPixelColor(i, 60, 60, 60);
    anillo.show();
    Serial.printf("     LED %d\n", i + 1);
    delay(350);
  }
  Serial.println("  2. Rojo, verde y azul al 30 %");
  todos(77, 0, 0);
  delay(1000);
  todos(0, 77, 0);
  delay(1000);
  todos(0, 0, 77);
  delay(1000);
  const uint8_t niveles[] = {38, 102, 178};
  const char *nombres[] = {"15 %", "40 %", "70 % (no lo uses con el USB de la PC)"};
  for (int k = 0; k < 3; k++) {
    float f = niveles[k] / 255.0f;
    Serial.printf("  3. Blanco cálido al %s\n", nombres[k]);
    todos((uint8_t)(255 * f), (uint8_t)(147 * f), (uint8_t)(41 * f));
    delay(1500);
  }
  Serial.println("  4. Cometa azul (escuchando). Prueba terminada.");
}

void loop() {
  static uint8_t cabeza = 0;
  for (int i = 0; i < N; i++) {
    int d = (cabeza - i + N) % N;
    float k = d < 5 ? (1 - d / 5.0f) * (1 - d / 5.0f) : 0.03f;
    anillo.setPixelColor(i, (uint8_t)(40 * k), (uint8_t)(110 * k), (uint8_t)(255 * k));
  }
  anillo.show();
  cabeza = (cabeza + 1) % N;
  delay(60);
}
