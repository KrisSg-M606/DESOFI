// =============================================================================
// DESOFÍ · Prueba 04 · Micrófono INMP441 (I2S) y grabadora del dataset de voz
//
// Conexiones (solo esta prueba):
//   INMP441 VDD → 3V3 (J1-1)   GND → G (J1-22)   L/R → GND (canal izquierdo)
//   SCK → GPIO4 (J1-4)   WS → GPIO5 (J1-5)   SD → GPIO6 (J1-6)
//
// Qué debes ver (PASA si todo se cumple):
//   1. En silencio, el nivel ronda −60 a −50 dBFS (barra corta y estable; con +12 dB y filtro de 100 Hz).
//   2. Al hablar normal a 30 cm sube unos 35 dB (≈ −25 a −15 dBFS). Medido 2 dic con la 04d.
//   3. Un aplauso cerca llega cerca de 0 dBFS sin que el programa se trabe.
//   Si se queda en −90 dBFS o en un valor fijo: revisa SD/WS/SCK y que L/R vaya a GND.
//
// Grabar (para el dataset del modelo de voz, con pc/grabar_comandos.py):
//   r       graba 1.5 s y manda el audio en una línea JSON (base64, 16 kHz, 16 bits)
//   r1000   graba 1000 ms (máximo 3000)
//   v0 / v1 apaga / enciende el medidor de nivel
//
// IMPORTANTE: el modelo de voz en la ESP32 debe usar exactamente la misma
// conversión de convertir() (ganancia y filtro), porque así se grabó el dataset.
// =============================================================================
#include <ESP_I2S.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_MIC_SCK = 4, PIN_MIC_WS = 5, PIN_MIC_SD = 6;
const int SR = 16000;
const int DESPLAZAMIENTO = 14;  // 32 → 16 bits con +12 dB de ganancia (26 nov: con +24 dB la voz a 10 cm se saturaba)
const uint32_t MAX_MS = 3000;

I2SClass mic;
int16_t *clip = nullptr;
bool vu = true;

// Conversión del INMP441 (24 bits alineado a la izquierda en 32 bits) a 16 bits con +12 dB (>>14)
// y filtro pasa-altos Butterworth de 2.º orden en 100 Hz (16 kHz). Quita la deriva lenta y las
// vibraciones por debajo de la voz: medido el 2 dic con la 04d, el silencio pasó de −34 a −67 dBFS
// y la voz quedó 37 dB arriba. DEBE ser idéntica en la prueba 04, la 06 y desofi_fw.
float hx1 = 0, hx2 = 0, hy1 = 0, hy2 = 0;
int16_t convertir(int32_t crudo) {
  const float b0 = 0.972613898f, b1 = -1.945227797f, b2 = 0.972613898f, a1 = -1.944477658f, a2 = 0.945977936f;
  float x = (float)(crudo >> DESPLAZAMIENTO);
  float y = b0 * x + b1 * hx1 + b2 * hx2 - a1 * hy1 - a2 * hy2;
  hx2 = hx1;
  hx1 = x;
  hy2 = hy1;
  hy1 = y;
  if (y > 32767) y = 32767;
  if (y < -32768) y = -32768;
  return (int16_t)y;
}

float dbfs(double v) { return v > 0.5 ? 20.0f * log10f((float)(v / 32768.0)) : -90.0f; }

void enviarBase64(const uint8_t *d, size_t n) {
  static const char T[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  char out[1024];
  size_t o = 0;
  for (size_t i = 0; i < n; i += 3) {
    uint32_t v = (uint32_t)d[i] << 16 | (i + 1 < n ? (uint32_t)d[i + 1] << 8 : 0) | (i + 2 < n ? d[i + 2] : 0);
    out[o++] = T[(v >> 18) & 63];
    out[o++] = T[(v >> 12) & 63];
    out[o++] = i + 1 < n ? T[(v >> 6) & 63] : '=';
    out[o++] = i + 2 < n ? T[v & 63] : '=';
    if (o >= sizeof(out) - 4) {
      Serial.write((const uint8_t *)out, o);
      o = 0;
    }
  }
  if (o) Serial.write((const uint8_t *)out, o);
}

void grabar(uint32_t ms) {
  if (ms > MAX_MS) ms = MAX_MS;
  size_t n = (size_t)SR * ms / 1000, k = 0;
  int32_t buf[256];
  double suma = 0;
  int32_t pico = 0;
  uint32_t recortes = 0;
  while (k < n) {
    size_t m = mic.readBytes((char *)buf, sizeof(buf)) / 4;
    for (size_t i = 0; i < m && k < n; i++) {
      int16_t s = convertir(buf[i]);
      clip[k++] = s;
      suma += (double)s * s;
      int32_t a = abs((int32_t)s);
      if (a > pico) pico = a;
      if (a >= 32767) recortes++;
    }
  }
  Serial.printf("{\"t\":\"audio\",\"sr\":%d,\"n\":%u,\"rms_db\":%.1f,\"pico_db\":%.1f,\"recortes\":%lu,\"b64\":\"", SR,
                (unsigned)n, dbfs(sqrt(suma / n)), dbfs(pico), (unsigned long)recortes);
  enviarBase64((const uint8_t *)clip, n * 2);
  Serial.println("\"}");
}

void setup() {
  Serial.begin(921600);  // por USB nativo la velocidad no importa; por el puerto COM sí
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 04: micrófono INMP441 ===");
  size_t bytes = (size_t)SR * MAX_MS / 1000 * 2;
  clip = (int16_t *)(psramFound() ? ps_malloc(bytes) : malloc(bytes));
  if (!clip) Serial.println("  ERROR: no hay memoria para grabar");
  mic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  if (!mic.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    Serial.println("  ERROR: no arrancó el I2S. Revisa los pines.");
    while (true) delay(1000);
  }
  int32_t basura[256];
  uint32_t t0 = millis();
  while (millis() - t0 < 1500) mic.readBytes((char *)basura, sizeof(basura));  // el INMP441 tarda ~1 s en estabilizarse (26 nov)
  Serial.println("  Habla, aplaude o guarda silencio. Comandos: r (grabar 1.5 s), r1000, v0, v1");
}

void loop() {
  if (Serial.available()) {
    String c = Serial.readStringUntil('\n');
    c.trim();
    if (c.startsWith("r") && clip) grabar(c.length() > 1 ? (uint32_t)c.substring(1).toInt() : 1500);
    else if (c == "v0") vu = false;
    else if (c == "v1") vu = true;
  }
  int32_t buf[256];
  size_t m = mic.readBytes((char *)buf, sizeof(buf)) / 4;  // 16 ms de audio
  static double suma = 0;
  static int32_t pico = 0;
  static uint32_t cuenta = 0;
  for (size_t i = 0; i < m; i++) {
    int16_t s = convertir(buf[i]);
    suma += (double)s * s;
    if (abs(s) > pico) pico = abs(s);
  }
  cuenta += m;
  if (cuenta >= SR / 10) {  // cada 100 ms
    float rms = dbfs(sqrt(suma / cuenta)), pk = dbfs(pico);
    if (vu) {
      int barra = (int)((rms + 70) / 2);
      if (barra < 0) barra = 0;
      if (barra > 35) barra = 35;
      char b[40];
      memset(b, '#', barra);
      b[barra] = 0;
      Serial.printf("nivel %6.1f dBFS  pico %6.1f  |%-35s|\n", rms, pk, b);
    }
    suma = 0;
    pico = 0;
    cuenta = 0;
  }
}
