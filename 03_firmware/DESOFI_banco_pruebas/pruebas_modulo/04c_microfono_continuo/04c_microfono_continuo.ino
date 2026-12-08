// =============================================================================
// DESOFÍ · Prueba 04c · Micrófono INMP441: prueba GUIADA (callar · hablar · callar)
//
// Configura el I2S UNA sola vez (mono, canal izquierdo, 32 bits), espera 1.5 s a que el
// micrófono se estabilice y luego te guía con mensajes en el Monitor serie:
//   1) CALLA 5 s      2) HABLA 5 s (voz normal, a unos 30 cm)      3) CALLA 5 s
// Al final imprime un RESUMEN de 3 líneas y se detiene. Escribe r + Enter para repetir.
// Niveles sin ganancia (escala de 16 bits). Mismas conexiones que la prueba 04.
// =============================================================================
#include <ESP_I2S.h>

// La estructura va antes de cualquier función: Arduino genera los prototipos arriba
// y si «Fase» se declara después, falla con «'Fase' does not name a type».
struct Fase {
  const char *nombre;
  double media, nivel, pico;
};

const int PIN_MIC_SCK = 4, PIN_MIC_WS = 5, PIN_MIC_SD = 6;
const int SR = 16000;
I2SClass mic;
int32_t buf[512];

float dbfs(double v) { return v > 0.5 ? 20.0f * log10f((float)(v / 32768.0)) : -90.0f; }

// Mide durante «ms» milisegundos e imprime una cuenta regresiva cada segundo.
Fase medir(const char *nombre, const char *instruccion, uint32_t ms) {
  Serial.printf("\n>>> %s <<<\n", instruccion);
  double suma = 0, suma2 = 0;
  int32_t pico = 0;
  uint32_t n = 0, t0 = millis(), ultimoSeg = 0;
  while (millis() - t0 < ms) {
    size_t m = mic.readBytes((char *)buf, sizeof(buf)) / 4;
    for (size_t i = 0; i < m; i++) {
      int32_t v = buf[i] >> 16;
      suma += v;
      suma2 += (double)v * v;
      if (abs(v) > pico) pico = abs(v);
    }
    n += m;
    uint32_t seg = (millis() - t0) / 1000;
    if (seg != ultimoSeg) {
      ultimoSeg = seg;
      Serial.printf("   %lu...\n", (unsigned long)(ms / 1000 - seg));
    }
  }
  double media = n ? suma / n : 0, var = n ? suma2 / n - media * media : 0;
  return {nombre, media, dbfs(sqrt(var > 0 ? var : 0)), dbfs(pico)};
}

void prueba() {
  Serial.println("\nPrepárate: empieza en 3 segundos...");
  delay(3000);
  Fase f[3] = {medir("callado 1", "CALLA (5 s)", 5000), medir("hablando", "HABLA con voz normal a ~30 cm (5 s)", 5000),
               medir("callado 2", "CALLA otra vez (5 s)", 5000)};
  Serial.println("\n================ RESUMEN ================");
  Serial.println("  fase         media    nivel dBFS   pico dBFS");
  for (auto &x : f) Serial.printf("  %-10s %7.0f     %7.1f     %7.1f\n", x.nombre, x.media, x.nivel, x.pico);
  float dif = f[1].nivel - (f[0].nivel + f[2].nivel) / 2;
  Serial.printf("  La voz quedó %.1f dB arriba del silencio. ", dif);
  if (dif >= 15) Serial.println("BIEN: el micrófono capta la voz con buena separación.");
  else if (dif >= 8) Serial.println("REGULAR: habla un poco más fuerte o busca un lugar más callado.");
  else Serial.println("MAL: casi no se distingue la voz del silencio.");
  if (f[1].pico > -1.0f) Serial.println("  Aviso: el pico llegó a 0 dBFS (saturó). Aléjate un poco o no soples directo al micrófono.");
  Serial.println("==========================================");
  Serial.println("Toma captura de este RESUMEN. Escribe r + Enter para repetir.");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · 04c micrófono: prueba guiada ===");
  mic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  if (!mic.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    Serial.println("ERROR: no arrancó el I2S");
    while (true) delay(1000);
  }
  uint32_t t0 = millis();
  while (millis() - t0 < 1500) mic.readBytes((char *)buf, sizeof(buf));  // el INMP441 tarda en estabilizarse
  prueba();
}

void loop() {
  if (Serial.available()) {
    String c = Serial.readStringUntil('\n');
    c.trim();
    if (c == "r") prueba();
  }
  mic.readBytes((char *)buf, sizeof(buf));  // sigue leyendo para que el micrófono no se detenga
}
