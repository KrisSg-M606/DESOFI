// =============================================================================
// DESOFÍ · Prueba 04b · Diagnóstico del micrófono INMP441 (no graba nada)
//
// Para qué: la prueba 04 dio niveles de −7 a −14 dBFS con picos de 0 dBFS en
// silencio (debería ser −60 a −45). Este programa prueba solo, una tras otra,
// las tres formas de leer el I2S (canal izquierdo, derecho y ambos) y muestra los
// datos CRUDOS para saber si el problema es de cables o de software.
//
// Mismas conexiones que la prueba 04. Sube, abre el Monitor Serie (cualquier
// velocidad) y deja el micrófono en SILENCIO unos 10 s. Luego escribe "h" y
// habla durante la prueba siguiente. Copia todo el texto del monitor.
//
// Cómo leer el resultado (lo imprime al final de cada ronda):
//   - Ceros siempre (crudo 0x00000000) ............ SD no llega o el micrófono no tiene 3V3/GND.
//   - Siempre 0xFFFFFFFF o un valor fijo ........... SD pegado a 3V3 o micrófono dañado.
//   - Los 8 bits bajos NO son 00 .................. datos desalineados: SCK o WS mal (o cruzados).
//   - IZQ ruidoso a tope y DER sano (o al revés) .. L/R no está en GND o el canal está invertido.
//   - Ambos canales sanos (−60 a −45 en silencio) .. el cableado está bien; el problema era la conversión.
// =============================================================================
#include <ESP_I2S.h>

const int PIN_MIC_SCK = 4, PIN_MIC_WS = 5, PIN_MIC_SD = 6;
const int SR = 16000;
const int N = 4096;  // ~0.25 s por canal

I2SClass mic;
int32_t buf[N];
bool iniciado = false;

struct Stats {
  int32_t mn, mx;
  double media, rms16;    // rms16: rms del valor desplazado >>16 (sin ganancia), en cuentas de 16 bits
  uint32_t ceros, unos, bajosNoCero, distintos;
};

float dbfs(double v) { return v > 0.5 ? 20.0f * log10f((float)(v / 32768.0)) : -90.0f; }

Stats medir(const int32_t *d, int n, int paso, int desfase) {
  Stats s = {INT32_MAX, INT32_MIN, 0, 0, 0, 0, 0, 0};
  double suma = 0;
  int k = 0;
  int32_t previo = d[desfase];
  for (int i = desfase; i < n; i += paso, k++) {
    int32_t v = d[i];
    if (v < s.mn) s.mn = v;
    if (v > s.mx) s.mx = v;
    suma += v;
    if (v == 0) s.ceros++;
    if (v == -1) s.unos++;
    if ((v & 0xFF) != 0) s.bajosNoCero++;
    if (v != previo) s.distintos++;
    previo = v;
  }
  s.media = suma / k;
  double sc = 0;
  for (int i = desfase; i < n; i += paso) {
    double x = ((double)d[i] - s.media) / 65536.0;  // quita la CD y pasa a escala de 16 bits
    sc += x * x;
  }
  s.rms16 = sqrt(sc / k);
  return s;
}

void imprimir(const char *nombre, const Stats &s, int n) {
  Serial.printf("  %-6s min %11ld  max %11ld  media %12.0f  nivel(sin ganancia) %6.1f dBFS  +24dB %6.1f dBFS\n",
                nombre, (long)s.mn, (long)s.mx, s.media, dbfs(s.rms16), dbfs(s.rms16 * 16));
  Serial.printf("         ceros %lu/%d  0xFFFFFFFF %lu  bits-bajos≠0 %lu  cambios %lu\n", (unsigned long)s.ceros, n,
                (unsigned long)s.unos, (unsigned long)s.bajosNoCero, (unsigned long)s.distintos);
}

bool iniciar(i2s_slot_mode_t modo, int8_t slot) {
  if (iniciado) mic.end();
  iniciado = false;
  mic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  if (!mic.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_32BIT, modo, slot)) return false;
  iniciado = true;
  for (int i = 0; i < 10; i++) mic.readBytes((char *)buf, 1024);  // descarta lo primero
  return true;
}

int leer() {
  size_t total = 0;
  while (total < sizeof(buf)) {
    size_t r = mic.readBytes((char *)buf + total, sizeof(buf) - total);
    if (r == 0) break;
    total += r;
  }
  return total / 4;
}

void ronda(const char *titulo) {
  Serial.printf("\n===== %s =====\n", titulo);

  if (iniciar(I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    int n = leer();
    Serial.printf("[A] MONO IZQUIERDO (lo que usa la prueba 04) · %d muestras · primeras 6 crudas:", n);
    for (int i = 0; i < 6 && i < n; i++) Serial.printf(" %08lX", (unsigned long)buf[i]);
    Serial.println();
    imprimir("IZQ", medir(buf, n, 1, 0), n);
  } else Serial.println("[A] ERROR: no arrancó MONO IZQUIERDO");

  if (iniciar(I2S_SLOT_MODE_MONO, I2S_STD_SLOT_RIGHT)) {
    int n = leer();
    Serial.printf("[B] MONO DERECHO · %d muestras · primeras 6 crudas:", n);
    for (int i = 0; i < 6 && i < n; i++) Serial.printf(" %08lX", (unsigned long)buf[i]);
    Serial.println();
    imprimir("DER", medir(buf, n, 1, 0), n);
  } else Serial.println("[B] ERROR: no arrancó MONO DERECHO");

  if (iniciar(I2S_SLOT_MODE_STEREO, I2S_STD_SLOT_BOTH)) {
    int n = leer();
    Serial.printf("[C] ESTÉREO (pares L,R) · %d muestras · primeras 6 crudas:", n);
    for (int i = 0; i < 6 && i < n; i++) Serial.printf(" %08lX", (unsigned long)buf[i]);
    Serial.println();
    imprimir("par 0", medir(buf, n, 2, 0), n / 2);
    imprimir("par 1", medir(buf, n, 2, 1), n / 2);
  } else Serial.println("[C] ERROR: no arrancó ESTÉREO");
}

void setup() {
  Serial.begin(921600);
  delay(2000);
#if defined(ESP_ARDUINO_VERSION_MINOR) && defined(ESP_ARDUINO_VERSION_PATCH)
  Serial.printf("\n=== DESOFI · 04b diagnóstico del micrófono · núcleo esp32 %d.%d.%d ===\n", ESP_ARDUINO_VERSION_MAJOR,
                ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH);
#else
  Serial.printf("\n=== DESOFI · 04b diagnóstico del micrófono · núcleo esp32 %d.x ===\n", ESP_ARDUINO_VERSION_MAJOR);
#endif
  Serial.println("Ronda 1 en SILENCIO. Después escribe h + Enter y HABLA durante la ronda 2.");
  delay(3000);
  ronda("RONDA 1 · SILENCIO");
  Serial.println("\nEscribe h + Enter y habla fuerte a 30 cm durante unos 2 s...");
}

void loop() {
  if (Serial.available()) {
    String c = Serial.readStringUntil('\n');
    c.trim();
    if (c == "h") {
      Serial.println("Habla ahora...");
      delay(300);
      ronda("RONDA 2 · HABLANDO");
      Serial.println("\nListo. Copia TODO el texto del monitor y mándalo. Escribe s para repetir en silencio.");
    } else if (c == "s") {
      ronda("RONDA EXTRA · SILENCIO");
    }
  }
  delay(20);
}
