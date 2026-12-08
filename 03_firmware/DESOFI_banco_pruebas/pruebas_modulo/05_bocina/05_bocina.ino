// =============================================================================
// DESOFÍ · Prueba 05 · Amplificador MAX98357A y bocina Ø40 mm
//
// Conexiones (solo esta prueba):
//   MAX98357A VIN → 5V (J1-21)   GND → G (J1-22)   GAIN sin conectar (9 dB)
//   DIN → GPIO7 (J1-7)   BCLK → GPIO15 (J1-8)   LRC → GPIO16 (J1-9)   SD → GPIO8 (J1-12)
//   Bocina a las terminales + y − del amplificador
//
// Qué debes ver/oír (PASA si todo se cumple):
//   1. Tres tonos limpios (440, 1000 y 2000 Hz) al 30 % de volumen.
//   2. Un barrido de grave a agudo SIN zumbidos ni vibración de la carcasa.
//   3. Volumen del 10 % al 80 %: anota a qué nivel empieza a distorsionar.
//      El firmware limita el máximo a −6 dBFS (≈ 50 %); confirma que se oye bien.
//   4. La melodía de arranque de DESOFÍ.
//   5. Si la tarjeta se reinicia en los tonos fuertes: la fuente no da la
//      corriente (usa el cargador de 5 V y 3 A, no el USB de la PC).
// Comandos por el monitor serie: f1000 (tono), + / − (volumen), b (barrido), m (melodía)
// =============================================================================
#include <ESP_I2S.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_AMP_DIN = 7, PIN_AMP_BCLK = 15, PIN_AMP_LRC = 16, PIN_AMP_SD = 8;
const int SR = 16000;
I2SClass amp;
float volumen = 0.3f;
float fase = 0;

// Genera un tono con subida y bajada de 5 ms (evita los «clics»)
void tono(float f0, float f1, uint32_t ms, float vol) {
  const int N = 256;
  int16_t buf[N];
  uint32_t total = (uint32_t)SR * ms / 1000, k = 0, rampa = SR / 200;
  while (k < total) {
    for (int i = 0; i < N; i++, k++) {
      float env = 1.0f;
      if (k < rampa) env = (float)k / rampa;
      else if (k + rampa > total) env = k < total ? (float)(total - k) / rampa : 0;
      float f = f0 + (f1 - f0) * (float)k / total;  // barrido lineal si f1 ≠ f0
      buf[i] = (int16_t)(32767.0f * vol * env * sinf(fase));
      fase += 6.2831853f * f / SR;
      if (fase > 6.2831853f) fase -= 6.2831853f;
    }
    amp.write((uint8_t *)buf, sizeof(buf));
  }
}

void silencio(uint32_t ms) { tono(0, 0, ms, 0); }

void melodia() {
  const float notas[][2] = {{523, 100}, {784, 100}, {1047, 160}};
  for (auto &n : notas) tono(n[0], n[0], (uint32_t)n[1], volumen);
  silencio(100);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 05: amplificador y bocina ===");
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);  // enciende el amplificador (canal izquierdo)
  amp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  if (!amp.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    Serial.println("  ERROR: no arrancó el I2S. Revisa los pines.");
    while (true) delay(1000);
  }
  const float f[] = {440, 1000, 2000};
  for (float x : f) {
    Serial.printf("  1. Tono de %.0f Hz al 30 %%\n", x);
    tono(x, x, 1000, 0.3f);
    silencio(300);
  }
  Serial.println("  2. Barrido de 150 a 5000 Hz");
  tono(150, 5000, 4000, 0.3f);
  silencio(400);
  for (int v = 1; v <= 8; v++) {
    Serial.printf("  3. Volumen %d0 %%\n", v);
    tono(1000, 1000, 600, v / 10.0f);
    silencio(250);
  }
  Serial.println("  4. Melodía de arranque");
  melodia();
  Serial.println("  Listo. Comandos: f1000, +, -, b, m");
}

void loop() {
  if (!Serial.available()) {
    silencio(20);
    return;
  }
  String c = Serial.readStringUntil('\n');
  c.trim();
  if (c.startsWith("f")) {
    float f = c.substring(1).toFloat();
    if (f >= 50 && f <= 8000) {
      Serial.printf("  tono %.0f Hz al %.0f %%\n", f, volumen * 100);
      tono(f, f, 1000, volumen);
    }
  } else if (c == "+" && volumen < 0.95f) {
    volumen += 0.1f;
    Serial.printf("  volumen %.0f %%\n", volumen * 100);
    tono(1000, 1000, 300, volumen);
  } else if (c == "-" && volumen > 0.15f) {
    volumen -= 0.1f;
    Serial.printf("  volumen %.0f %%\n", volumen * 100);
    tono(1000, 1000, 300, volumen);
  } else if (c == "b") {
    tono(150, 5000, 4000, volumen);
  } else if (c == "m") {
    melodia();
  }
}
