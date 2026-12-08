// =============================================================================
// DESOFÍ · Prueba 05c · Volumen máximo limpio con tono continuo de 440 Hz
//
// Mismas conexiones que la prueba 05 (MAX98357A):
//   VIN → 5V   GND → riel azul   DIN → GPIO7   BCLK → GPIO15   LRC → GPIO16
//   SD → GPIO8   GAIN sin conectar   Bocina a + y − (nunca el − a GND)
//
// Suena un tono CONTINUO de 440 Hz y el volumen se cambia en vivo, sin cortes,
// para escuchar exactamente en qué punto empieza a distorsionar.
//
// Comandos por el Monitor serie (115200, «New Line»):
//   +  /  -     sube / baja 5 %
//   35          pone el volumen en 35 % (5–95)
//   a           escalera automática: 10 → 90 % en pasos de 10, 2 s cada uno
//   s           silencio / reanudar el tono
//   f1000       cambia la frecuencia (100–4000 Hz); f440 regresa al de prueba
//   ?           muestra frecuencia y volumen
// =============================================================================
#include <ESP_I2S.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_AMP_DIN = 7, PIN_AMP_BCLK = 15, PIN_AMP_LRC = 16, PIN_AMP_SD = 8;
const int SR = 16000;
const int N = 256;
I2SClass amp;

float frecuencia = 440.0f;
float volumen = 0.10f;    // volumen pedido
float volActual = 0.0f;   // volumen que suena (se acerca suave al pedido, sin clics)
float fase = 0.0f;
bool sonando = true;

// Escribe un bloque de 256 muestras (16 ms) del tono
void bloque() {
  int16_t buf[N];
  float objetivo = sonando ? volumen : 0.0f;
  for (int i = 0; i < N; i++) {
    volActual += (objetivo - volActual) * 0.002f;  // rampa suave de ~30 ms
    buf[i] = (int16_t)(32767.0f * volActual * sinf(fase));
    fase += 6.2831853f * frecuencia / SR;
    if (fase > 6.2831853f) fase -= 6.2831853f;
  }
  amp.write((uint8_t *)buf, sizeof(buf));
}

void sonarMs(uint32_t ms) {
  for (uint32_t t = 0; t < ms; t += 16) bloque();
}

void mostrar() {
  Serial.printf("  %s · %.0f Hz · volumen %.0f %%\n", sonando ? "SONANDO" : "en silencio", frecuencia, volumen * 100);
}

void escalera() {
  bool antes = sonando;
  sonando = true;
  Serial.println("  Escalera: anota el primer % donde suene feo");
  for (int v = 10; v <= 90; v += 10) {
    volumen = v / 100.0f;
    Serial.printf("    volumen %d %%\n", v);
    sonarMs(2000);
  }
  volumen = 0.10f;
  sonando = antes;
  Serial.println("  Fin de la escalera. Volumen de regreso a 10 %");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 05c: volumen máximo limpio (tono continuo) ===");
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);
  amp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  if (!amp.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    Serial.println("  ERROR: no arrancó el I2S. Revisa los pines.");
    while (true) delay(1000);
  }
  Serial.println("  Comandos: + / - (5 %) · 35 (pone 35 %) · a escalera · s silencio · f1000 · ?");
  mostrar();
}

void loop() {
  bloque();
  if (!Serial.available()) return;
  String c = Serial.readStringUntil('\n');
  c.trim();
  if (c == "+") {
    volumen += 0.05f;
    if (volumen > 0.95f) volumen = 0.95f;
    mostrar();
  } else if (c == "-") {
    volumen -= 0.05f;
    if (volumen < 0.05f) volumen = 0.05f;
    mostrar();
  } else if (c == "a") {
    escalera();
  } else if (c == "s") {
    sonando = !sonando;
    mostrar();
  } else if (c.startsWith("f")) {
    float f = c.substring(1).toFloat();
    if (f >= 100 && f <= 4000) {
      frecuencia = f;
      mostrar();
    }
  } else if (c == "?") {
    mostrar();
  } else if (c.toInt() >= 5 && c.toInt() <= 95) {
    volumen = c.toInt() / 100.0f;
    mostrar();
  }
}
