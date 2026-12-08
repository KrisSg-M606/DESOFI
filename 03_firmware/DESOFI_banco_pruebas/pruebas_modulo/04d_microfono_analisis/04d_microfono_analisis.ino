// =============================================================================
// DESOFÍ · Prueba 04d · Análisis del ruido del micrófono INMP441 (solo software) · v2 (2 dic)
//
// Mismas conexiones que la 04 / 04c. No cambia nada del circuito: analiza el
// silencio para saber QUÉ TIPO de ruido hay, porque cada tipo se arregla distinto:
//
//   1. Zumbido de 60 Hz (y 120, 180 Hz) → viene de la red eléctrica (cargador de la
//      laptop). Se quita por SOFTWARE con un filtro de muesca (60/120 Hz) antes del MFCC.
//   2. Ráfagas: unas cuantas ventanas muy fuertes y el resto en silencio → se
//      rechazan por software (las ventanas raras no se usan para reconocer voz).
//   3. Saltos imposibles entre muestras (bits corruptos) → problema de señal en los
//      cables SCK/SD (largos o flojos). Por software se descartan esas muestras.
//   4. Ruido parejo y alto en todo el espectro → alimentación ruidosa. Ese sí
//      necesita circuito (capacitores), y solo se toca si 1–3 no lo explican.
//
// Configuración I2S recomendada para el INMP441 con el núcleo esp32 3.x:
// datos de 32 bits (el micrófono manda 24 bits alineados a la izquierda), mono,
// ranura izquierda (L/R a GND). Es la misma de las pruebas 04 y 04c.
//
// Uso (Monitor serie 115200, «New Line»):
//   s   analiza 5 s de SILENCIO (no hablen, no toquen la mesa)   ← empieza solo
//   h   analiza 5 s HABLANDO a ~30 cm (para comparar)
//   i   alterna leer la ranura izquierda / derecha (diagnóstico del canal)
//   p   activa / quita la resistencia pull-down INTERNA de la ESP32 en SD (GPIO6)
//
// Referencia del fabricante (hoja de datos del INMP441): sensibilidad −26 dBFS a 94 dB SPL,
// piso de ruido −87 dBFS y rechazo a la alimentación (PSR) de −75 dBFS. En un cuarto
// callado un INMP441 sano marca cerca de −80 dBFS. Si el silencio sale en −20…−40 dBFS,
// eso NO puede ser sonido ni ruido de la fuente: son bits mal leídos (ruido digital).
// La hoja de datos pide una resistencia pull-down en SD porque el micrófono deja la línea
// flotando entre muestras; la ESP32 trae una interna que se activa por software (p).
// =============================================================================
#include <ESP_I2S.h>
#if __has_include("driver/gpio.h")
#include "driver/gpio.h"
#define HAY_GPIO 1
#endif

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

// Las estructuras van antes de cualquier función (Arduino genera los prototipos arriba).
struct Resultado {
  float brutoDb, filtradoDb;              // nivel sin filtro y con pasa-altos de 100 Hz
  float cdDb;                             // con el filtro de CD que usan la grabación (04) y el firmware
  float medianaDb, p90Db, maxDb;          // por ventanas de 100 ms (con filtro)
  int rafagas;                            // ventanas ≥ 10 dB arriba de la mediana
  float zumbidoPct;                       // % de la energía en 60/120/180 Hz
  float z60Db, z120Db, z180Db;            // nivel de cada armónico
  uint32_t saltos;                        // muestras con saltos imposibles
  uint32_t bajosNoCero;                   // muestras con los 8 bits bajos ≠ 0 (línea SD flotando)
  uint32_t mediaEscala;                   // muestras a más de media escala (imposible en silencio)
  uint32_t muestras;
};

struct Goertzel { float coef, s1, s2; };  // filtro de una sola frecuencia (zumbido)

const int PIN_MIC_SCK = 4, PIN_MIC_WS = 5, PIN_MIC_SD = 6;
const int SR = 16000;
const int VENTANA = 1600;                 // 100 ms
const int MAX_VENTANAS = 60;
I2SClass mic;
int32_t buf[512];
bool ranuraDerecha = false;
bool pullDown = false;

float db(double rms) { return rms > 0.5 ? 20.0f * log10f((float)(rms / 32768.0)) : -90.0f; }

// Filtro pasa-altos Butterworth de 2.º orden (biquad), 100 Hz
float hb0, hb1, hb2, ha1, ha2, hx1, hx2, hy1, hy2;
void configurarPasaAltos(float fc) {
  float w = 2 * 3.14159265f * fc / SR, al = sinf(w) / (2 * 0.7071f), cw = cosf(w), a0 = 1 + al;
  hb0 = (1 + cw) / 2 / a0; hb1 = -(1 + cw) / a0; hb2 = hb0; ha1 = -2 * cw / a0; ha2 = (1 - al) / a0;
  hx1 = hx2 = hy1 = hy2 = 0;
}
float pasaAltos(float x) {
  float y = hb0 * x + hb1 * hx1 + hb2 * hx2 - ha1 * hy1 - ha2 * hy2;
  hx2 = hx1; hx1 = x; hy2 = hy1; hy1 = y;
  return y;
}

// Goertzel: potencia de una frecuencia en un bloque
void gIniciar(Goertzel &g, float f) { g.coef = 2 * cosf(2 * 3.14159265f * f / SR); g.s1 = g.s2 = 0; }
void gMuestra(Goertzel &g, float x) { float s = x + g.coef * g.s1 - g.s2; g.s2 = g.s1; g.s1 = s; }
float gPotencia(const Goertzel &g, int n) {  // potencia media de la senoide (misma escala que x²)
  float m2 = g.s1 * g.s1 + g.s2 * g.s2 - g.coef * g.s1 * g.s2;
  return 2.0f * m2 / ((float)n * n);
}

void ordenar(float *v, int n) {
  for (int i = 1; i < n; i++) { float k = v[i]; int j = i - 1; while (j >= 0 && v[j] > k) { v[j + 1] = v[j]; j--; } v[j + 1] = k; }
}

void aplicarPullDown() {
#ifdef HAY_GPIO
  gpio_pullup_dis((gpio_num_t)PIN_MIC_SD);
  if (pullDown) gpio_pulldown_en((gpio_num_t)PIN_MIC_SD);
  else gpio_pulldown_dis((gpio_num_t)PIN_MIC_SD);
#endif
}

void iniciarMic() {
  mic.end();
  mic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  if (!mic.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO,
                 ranuraDerecha ? I2S_STD_SLOT_RIGHT : I2S_STD_SLOT_LEFT)) {
    Serial.println("ERROR: no arrancó el I2S");
    while (true) delay(1000);
  }
  aplicarPullDown();
  uint32_t t0 = millis();
  while (millis() - t0 < 1500) mic.readBytes((char *)buf, sizeof(buf));  // estabilización del INMP441
}

Resultado analizar(uint32_t ms) {
  Resultado r = {};
  static float ventDb[MAX_VENTANAS];
  int nv = 0;
  configurarPasaAltos(100);
  double sc2 = 0;
  float cdX = 0, cdY = 0;
  bool cdIni = false;
  double sb = 0, sb2 = 0, sf2 = 0, pz60 = 0, pz120 = 0, pz180 = 0, ptot = 0;
  double wf2 = 0, wsum = 0, wsum2 = 0;
  Goertzel g60, g120, g180;
  gIniciar(g60, 60); gIniciar(g120, 120); gIniciar(g180, 180);
  static float bloque[VENTANA];
  int k = 0;
  int32_t previo = 0;
  bool hayPrevio = false;
  uint32_t total = (uint32_t)SR * ms / 1000;
  while (r.muestras < total) {
    size_t m = mic.readBytes((char *)buf, sizeof(buf)) / 4;
    for (size_t i = 0; i < m && r.muestras < total; i++, r.muestras++) {
      if ((buf[i] & 0xFF) != 0) r.bajosNoCero++;
      int32_t v = buf[i] >> 16;  // escala de 16 bits, sin ganancia (igual que la 04c)
      if (abs(v) > 16384) r.mediaEscala++;
      if (hayPrevio && abs(v - previo) > 16000) r.saltos++;
      previo = v; hayPrevio = true;
      sb += v; sb2 += (double)v * v;
      float f = pasaAltos((float)v);
      if (!cdIni) { cdX = (float)v; cdIni = true; }
      float c = (float)v - cdX + 0.995f * cdY;  // mismo filtro de CD que convertir() de la 04 y convertirVoz() del firmware
      cdX = (float)v; cdY = c;
      sc2 += (double)c * c;
      sf2 += (double)f * f;
      wf2 += (double)f * f;
      bloque[k] = (float)v; wsum += v; wsum2 += (double)v * v;
      if (++k == VENTANA) {
        float media = (float)(wsum / VENTANA);
        for (int j = 0; j < VENTANA; j++) { float x = bloque[j] - media; gMuestra(g60, x); gMuestra(g120, x); gMuestra(g180, x); }
        pz60 += gPotencia(g60, VENTANA); pz120 += gPotencia(g120, VENTANA); pz180 += gPotencia(g180, VENTANA);
        ptot += wsum2 / VENTANA - (double)media * media;
        gIniciar(g60, 60); gIniciar(g120, 120); gIniciar(g180, 180);
        if (nv < MAX_VENTANAS) ventDb[nv++] = db(sqrt(wf2 / VENTANA));
        k = 0; wf2 = wsum = wsum2 = 0;
      }
    }
  }
  double n = r.muestras, media = sb / n;
  r.brutoDb = db(sqrt(fmax(0.0, sb2 / n - media * media)));
  r.filtradoDb = db(sqrt(sf2 / n));
  r.cdDb = db(sqrt(sc2 / n));
  int bloques = nv > 0 ? nv : 1;
  r.z60Db = db(sqrt(pz60 / bloques)); r.z120Db = db(sqrt(pz120 / bloques)); r.z180Db = db(sqrt(pz180 / bloques));
  r.zumbidoPct = ptot > 0 ? (float)(100.0 * (pz60 + pz120 + pz180) / ptot) : 0;
  if (r.zumbidoPct > 100) r.zumbidoPct = 100;
  static float ord[MAX_VENTANAS];
  for (int i = 0; i < nv; i++) ord[i] = ventDb[i];
  ordenar(ord, nv);
  if (nv > 0) {
    r.medianaDb = ord[nv / 2]; r.p90Db = ord[(nv * 9) / 10 < nv ? (nv * 9) / 10 : nv - 1]; r.maxDb = ord[nv - 1];
    for (int i = 0; i < nv; i++) if (ventDb[i] >= r.medianaDb + 10) r.rafagas++;
  }
  return r;
}

void reportar(const char *titulo, const Resultado &r, bool silencio) {
  Serial.printf("\n================ %s (ranura %s · pull-down %s) ================\n", titulo,
                ranuraDerecha ? "DERECHA" : "izquierda", pullDown ? "SÍ" : "no");
  Serial.printf("  Nivel sin filtro ............ %6.1f dBFS\n", r.brutoDb);
  Serial.printf("  Nivel con filtro de CD ...... %6.1f dBFS   (el de la grabación del dataset y del firmware, ≈13 Hz)\n", r.cdDb);
  Serial.printf("  Nivel con filtro de voz ..... %6.1f dBFS   (pasa-altos de 100 Hz)\n", r.filtradoDb);
  Serial.printf("  Ventanas de 100 ms .......... mediana %.1f · p90 %.1f · máxima %.1f dBFS\n", r.medianaDb, r.p90Db, r.maxDb);
  Serial.printf("  Ráfagas (≥10 dB sobre la mediana): %d de %lu ventanas\n", r.rafagas, (unsigned long)(r.muestras / VENTANA));
  Serial.printf("  Zumbido de la red ........... %.0f %% de la energía  (60 Hz %.1f · 120 Hz %.1f · 180 Hz %.1f dBFS)\n",
                r.zumbidoPct, r.z60Db, r.z120Db, r.z180Db);
  Serial.printf("  Saltos imposibles ........... %lu de %lu muestras\n", (unsigned long)r.saltos, (unsigned long)r.muestras);
  Serial.printf("  Muestras a media escala ..... %lu\n", (unsigned long)r.mediaEscala);
  Serial.printf("  Bits bajos ≠ 0 .............. %.0f %%  (con datos limpios de 24 bits debe ser ≈ 0 %%)\n",
                r.muestras ? 100.0 * r.bajosNoCero / r.muestras : 0.0);
  Serial.println("  Referencia: un INMP441 sano en un cuarto callado marca ≈ −80 dBFS (piso del fabricante −87).");
  if (!silencio) { Serial.println("==========================================================="); return; }
  Serial.println("  DIAGNÓSTICO:");
  float pctBajos = r.muestras ? 100.0f * r.bajosNoCero / r.muestras : 0;
  if (r.filtradoDb <= -60) {
    Serial.println("   · LIMPIO: nivel normal para el INMP441. Sirve para grabar el dataset de voz.");
  } else if (r.filtradoDb <= -45) {
    Serial.println("   · ACEPTABLE para grabar, aunque más alto de lo normal (un INMP441 sano marca ≈ −80 dBFS).");
  } else if (r.zumbidoPct < 30) {
    Serial.println("   · Este nivel es IMPOSIBLE para el INMP441 por sonido o por la fuente (su PSR es −75 dBFS):");
    Serial.println("     el ruido es DIGITAL (bits mal leídos). No lo causa la ganancia ni se arregla con capacitores.");
    if (pctBajos <= 50 && r.saltos == 0)
      Serial.println(pullDown ? "     Ya con pull-down: revisar que SCK, WS y SD estén firmes y cortos."
                              : "     Escribe p (pull-down interno en SD) y repite s.");
  }
  if (pctBajos > 50) {
    Serial.printf("   · La línea SD queda FLOTANDO entre muestras (bits bajos ≠ 0 en %.0f %%).\n", pctBajos);
    Serial.println(pullDown ? "     Aun con el pull-down interno: poner una resistencia de 100 kΩ de SD a GND (hoja de datos)."
                            : "     Escribe p para activar el pull-down interno de la ESP32 y repite s.");
  }
  if (r.saltos > 0)
    Serial.println("   · Hay muestras corruptas (saltos imposibles): por software se descartan; revisar SCK y SD.");
  if (r.zumbidoPct >= 30)
    Serial.println("   · Domina el zumbido de la red (60 Hz): prueben la laptop SIN cargador. Por software: filtro de muesca en 60 Hz.");
  if (r.rafagas >= 3) {
    Serial.println("   · Ruido en RÁFAGAS: casi todo el tiempo está limpio y a ratos sube.");
    if (r.medianaDb <= -45) Serial.println("     La mediana está limpia: por software se descartan las ventanas con ráfaga.");
  }
  Serial.println("===========================================================");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · 04d: análisis del ruido del micrófono ===");
  iniciarMic();
  Serial.println("Comandos: s silencio · h hablando · p pull-down en SD · i cambia de ranura");
  Serial.println("Silencio en 3 s: no hablen ni toquen la mesa...");
  delay(3000);
  reportar("SILENCIO 5 s", analizar(5000), true);
}

void loop() {
  if (Serial.available()) {
    String c = Serial.readStringUntil('\n');
    c.trim();
    if (c == "s") {
      Serial.println("Silencio en 3 s...");
      delay(3000);
      reportar("SILENCIO 5 s", analizar(5000), true);
    } else if (c == "h") {
      Serial.println("Habla con voz normal a ~30 cm durante 5 s, empieza en 2 s...");
      delay(2000);
      reportar("HABLANDO 5 s", analizar(5000), false);
    } else if (c == "p") {
#ifdef HAY_GPIO
      pullDown = !pullDown;
      aplicarPullDown();
      Serial.printf("Pull-down interno en SD: %s. Escribe s para analizar.\n", pullDown ? "ACTIVADO" : "quitado");
#else
      Serial.println("Este núcleo no expone driver/gpio.h");
#endif
    } else if (c == "i") {
      ranuraDerecha = !ranuraDerecha;
      Serial.printf("Leyendo la ranura %s. Escribe s para analizar.\n", ranuraDerecha ? "DERECHA" : "izquierda");
      iniciarMic();
    }
  }
  mic.readBytes((char *)buf, sizeof(buf));
}
