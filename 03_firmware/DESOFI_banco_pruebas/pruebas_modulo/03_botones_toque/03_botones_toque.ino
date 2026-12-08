// =============================================================================
// DESOFÍ · Prueba 03 · Cinco botones (v3, 3 dic: el toque capacitivo pasó a ser un botón)
//
// Conexiones (solo esta prueba), cada botón cruzando el canal central del protoboard
// y usando dos patas en DIAGONAL (una arriba y otra abajo del canal):
//   HABLAR    → GPIO1  (J3-4)     SILENCIAR → GPIO2  (J3-5)
//   VOL−      → GPIO40 (J3-8)     VOL+      → GPIO39 (J3-9)
//   TOQUE     → GPIO13 (J1-19)    ← antes cinta de cobre; ahora botón normal
//   La otra pata de cada botón → riel azul (GND). Sin resistencias: pull-up interno.
//
// Por qué cambió: con el núcleo esp32 4.0.0, touchRead() siempre devuelve 0 en el
// ESP32-S3 (error conocido del núcleo, issue #13181). La versión con cinta de cobre
// quedó en _viejo/03_botones_toque_capacitivo_3dic.ino.
//
// Qué debes ver (PASA si todo se cumple):
//   1. Al arrancar no aparece ningún «OJO: … se lee presionado».
//   2. Cada botón imprime «presionado» y «soltado» UNA vez por pulsación.
//   3. «rebotes acumulados» se queda en 0 o 1 (el firmware filtra 25 ms).
// =============================================================================
#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int NB = 5;
const int PIN_BTN[NB] = {1, 2, 40, 39, 13};
const char *NOMBRE[NB] = {"HABLAR", "SILENCIAR", "VOL-", "VOL+", "TOQUE"};

bool estado[NB];
uint32_t tCambio[NB];
uint16_t rebotes[NB];

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 03 v3: cinco botones ===");
  for (int i = 0; i < NB; i++) {
    pinMode(PIN_BTN[i], INPUT_PULLUP);
    delay(2);
    estado[i] = digitalRead(PIN_BTN[i]) == LOW;
    if (estado[i]) Serial.printf("  OJO: %s se lee presionado sin tocarlo (¿patas del mismo lado o cable a GND?)\n", NOMBRE[i]);
  }
  Serial.println("  Presiona cada botón una vez: HABLAR, SILENCIAR, VOL-, VOL+ y TOQUE.");
}

void loop() {
  uint32_t t = millis();
  for (int i = 0; i < NB; i++) {
    bool p = digitalRead(PIN_BTN[i]) == LOW;
    if (p != estado[i]) {
      if (t - tCambio[i] < 20) rebotes[i]++;
      estado[i] = p;
      tCambio[i] = t;
      Serial.printf("  %-9s %s   (rebotes acumulados: %u)\n", NOMBRE[i], p ? "presionado" : "soltado", rebotes[i]);
    }
  }
  delay(2);
}
