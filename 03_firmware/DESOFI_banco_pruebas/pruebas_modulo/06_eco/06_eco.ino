// =============================================================================
// DESOFÍ · Prueba 06 · Eco: micrófono + bocina + botón HABLAR al mismo tiempo
//
// Conexiones: las de las pruebas 03 (solo HABLAR), 04 y 05 juntas.
//
// Qué debes ver/oír (PASA si todo se cumple):
//   1. Mantén HABLAR y di una frase (máx. 3 s); al soltar, DESOFÍ la repite.
//   2. Tu voz se entiende, sin chillidos ni cortes. Si hay un zumbido de fondo
//      fuerte, aleja el micrófono de los cables de la bocina.
//   3. Las dos interfaces I2S funcionan a la vez (I2S0 micrófono, I2S1 bocina):
//      esta es la combinación que usará el firmware final.
// También se puede grabar escribiendo «g» en el monitor serie (graba 2 s).
// =============================================================================
#include <ESP_I2S.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_MIC_SCK = 4, PIN_MIC_WS = 5, PIN_MIC_SD = 6;
const int PIN_AMP_DIN = 7, PIN_AMP_BCLK = 15, PIN_AMP_LRC = 16, PIN_AMP_SD = 8;
const int PIN_BTN_HABLAR = 1;
const int SR = 16000, MAX_MS = 3000, DESPLAZAMIENTO = 14;
const float GANANCIA_SALIDA = 2.0f;  // sube la voz grabada al reproducir

I2SClass mic(I2S_NUM_0);
I2SClass amp(I2S_NUM_1);
int16_t *clip = nullptr;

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

size_t grabar(bool hastaSoltar) {
  size_t n = 0, max = (size_t)SR * MAX_MS / 1000;
  int32_t buf[256];
  uint32_t t0 = millis();
  while (n < max) {
    if (hastaSoltar && digitalRead(PIN_BTN_HABLAR) == HIGH && millis() - t0 > 150) break;
    if (!hastaSoltar && millis() - t0 > 2000) break;
    size_t m = mic.readBytes((char *)buf, sizeof(buf)) / 4;
    for (size_t i = 0; i < m && n < max; i++) clip[n++] = convertir(buf[i]);
  }
  return n;
}

void reproducir(size_t n) {
  const size_t B = 256;
  int16_t out[B];
  for (size_t i = 0; i < n; i += B) {
    size_t m = n - i < B ? n - i : B;
    for (size_t k = 0; k < m; k++) {
      float v = clip[i + k] * GANANCIA_SALIDA;
      out[k] = (int16_t)(v > 32767 ? 32767 : (v < -32768 ? -32768 : v));
    }
    amp.write((uint8_t *)out, m * 2);
  }
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 06: eco ===");
  pinMode(PIN_BTN_HABLAR, INPUT_PULLUP);
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);
  size_t bytes = (size_t)SR * MAX_MS / 1000 * 2;
  clip = (int16_t *)(psramFound() ? ps_malloc(bytes) : malloc(bytes));
  mic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  amp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  bool ok = clip && mic.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT) &&
            amp.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  Serial.println(ok ? "  Mantén HABLAR, habla y suelta (o escribe g)." : "  ERROR al iniciar el audio o la memoria");
}

void loop() {
  bool porBoton = digitalRead(PIN_BTN_HABLAR) == LOW;
  bool porSerie = false;
  if (Serial.available()) {
    String c = Serial.readStringUntil('\n');
    c.trim();
    porSerie = c == "g";
  }
  if ((porBoton || porSerie) && clip) {
    Serial.println("  grabando…");
    size_t n = grabar(porBoton);
    Serial.printf("  %u ms grabados; reproduciendo\n", (unsigned)(n * 1000 / SR));
    delay(150);
    reproducir(n);
    while (digitalRead(PIN_BTN_HABLAR) == LOW) delay(10);
  }
  int32_t buf[64];
  mic.readBytes((char *)buf, sizeof(buf));  // mantiene vacío el búfer del micrófono
}
