// =============================================================================
// DESOFÍ · Detector Embebido de Somnolencia con Observación Facial e
//          Interacción por voz — firmware v0.1 (banco de pruebas)
// Cristian González Marín y Diego · Sistemas Inteligentes, UNITEC
//
// Este archivo solo conecta el hardware con la lógica. Toda la lógica
// (gestos, estados, protocolo, cara, halo, sonidos) está en los .cpp y se
// prueba en la computadora con pruebas_host/.
//
// DESOFI_SIM = 1 (config.h): Wokwi. Pantalla ILI9341, buzzer, botón como toque.
// DESOFI_SIM = 0: hardware real. GC9A01A, MAX98357A por I2S, INMP441, botón TOQUE (GPIO13).
//
// Arduino IDE: placa «ESP32S3 Dev Module», núcleo esp32 3.x.
//   Hardware real: USB CDC On Boot = Enabled, Flash 16 MB, PSRAM = OPI PSRAM.
// Bibliotecas: Adafruit GFX, Adafruit ILI9341, Adafruit GC9A01A,
//              Adafruit NeoPixel, ArduinoJson (7.x).
// =============================================================================
#include <Arduino.h>

#include "config.h"

#include <Adafruit_GFX.h>
#include <Adafruit_NeoPixel.h>
#include <Preferences.h>
#include <SPI.h>

#if DESOFI_SIM
#include <Adafruit_ILI9341.h>
Adafruit_ILI9341 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
static const int16_t CARA_Y = 40;  // la ILI9341 mide 240 x 320: la cara va centrada
#else
#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "El hardware real necesita el núcleo esp32 3.x (Herramientas > Placa > Gestor de tarjetas)"
#endif
#include <Adafruit_GC9A01A.h>
#include <ESP_I2S.h>
Adafruit_GC9A01A tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
static const int16_t CARA_Y = 0;
#endif

#include "app.h"
#include "cara.h"
#include "gestos.h"
#include "halo.h"
#include "protocolo.h"
#include "sonido.h"
#include "mfcc.h"
#include "red_voz.h"  // DESOFI_VOZ = 1 cuando existe red_voz_pesos.h (modelo entrenado)
// Frases habladas (3 dic): frases_voz.h en esta carpeta = 7 frases de voz femenina (MBROLA, 16 kHz, ~580 KB de flash).
// Sin ese archivo el firmware funciona igual, solo con tonos.
#if !DESOFI_SIM && __has_include("frases_voz.h")
#include "frases_voz.h"
#define DESOFI_FRASES 1
#else
#define DESOFI_FRASES 0
#endif

Adafruit_NeoPixel anillo(HALO_LEDS, PIN_HALO, NEO_GRB + NEO_KHZ800);
Preferences prefs;
Gestos gestos;
App app;
Cara cara;
HaloRender halo;
Reproductor sonido;
GFXcanvas16 *lienzo = nullptr;

static uint32_t tCara = 0, tHalo = 0;
#if !DESOFI_SIM
static uint32_t tFuente = 0;
#endif
static char rx[1200];  // 7 dic: 256 → 1200 para los pedazos de audio de la PC ({"t":"pcm",...})
static size_t nrx = 0;
static Expr exprLog = E_TOTAL;
static char infLog[48] = "";
// 4 dic: reconocimiento de voz en la PC (Google + Vosk, ver 04_vision/reconocedor_voz.py).
// La app de la PC anuncia en su latido {"t":"latido","voz_pc":1}. Mientras ese latido siga
// llegando, al soltar HABLAR la ESP32 manda el audio por USB ({"t":"audio",…,"b64":…}) y espera
// {"t":"voz","cmd":…,"conf":…,"pc":1,"id":N}. Si no llega a tiempo usa su propio modelo (DS-CNN)
// como respaldo. Sin la PC (o con la app vieja) todo funciona igual que antes.
static const uint32_t VOZ_PC_VIGENCIA = 7000;  // el latido de la PC llega cada 2 s
static const uint32_t ESPERA_PC_MS = 4500;     // Google tarda ~1–3 s; Vosk ~0.3 s
static const uint32_t PENSAR_CON_PC = 6500;    // «pensando» dura más que la espera
static uint32_t vozPCHasta = 0, tEsperaPC = 0, idAudio = 0;
static bool esperandoPC = false;
static Comando cmdLocal = C_DESCONOCIDO;
static float confLocal = 0;
static inline bool vozPCActiva(uint32_t t) { return (int32_t)(vozPCHasta - t) > 0; }

// =============================================================================
// Audio
// =============================================================================
#if DESOFI_SIM
static void audioBegin() { pinMode(PIN_BUZZER_SIM, OUTPUT); }
static void audioFrecuencia(uint16_t f, uint8_t /*vol*/) {  // el buzzer de Wokwi no tiene volumen
  if (f) tone(PIN_BUZZER_SIM, f);
  else noTone(PIN_BUZZER_SIM);
}
static void micInicio() {}
static void micFin(bool /*reconocer*/, uint32_t /*t*/) { Serial.println(F("# micrófono: no existe en Wokwi; escribe «voz pausa» para simular")); }
static bool leerToque() { return digitalRead(PIN_TOQUE) == LOW; }
static void toqueBegin() { pinMode(PIN_TOQUE, INPUT_PULLUP); }
static void brilloPantalla(uint8_t) {}  // la ILI9341 de Wokwi no simula la luz de fondo

#else  // ---------------- hardware real ----------------
I2SClass i2sAmp;
I2SClass i2sMic;
static volatile uint16_t audioF = 0;
static volatile uint8_t audioVol = 6;
static volatile bool capturando = false;
static bool ampOk = false, micOk = false;  // resultado del begin() de cada I2S (comando «audio»)
// 3 dic: el audio sale en ESTÉREO con la misma muestra en los dos canales. El MAX98357A elige el canal
// según el voltaje del pin SD (> 1.4 V izquierdo · 0.77–1.4 V derecho · 0.16–0.77 V promedio). Con un
// falso en SD el voltaje cae y, si solo mandábamos el izquierdo, se quedaba mudo o sonaba a medias.
// Con L = R suena igual en cualquier modo (solo se calla si SD queda en 0 V: apagado).
static int16_t estereo[512];
static void escribirAmp(const int16_t *m, int n) {
  for (int i = 0; i < n; i++) estereo[2 * i] = estereo[2 * i + 1] = m[i];
  i2sAmp.write((uint8_t *)estereo, (size_t)n * 2 * sizeof(int16_t));  // se bloquea hasta que hay lugar: marca el ritmo
}
#if DESOFI_FRASES
// La tarea de audio reproduce la frase pedida; mientras habla, los tonos esperan.
struct PedidoVoz {
  const int16_t *d;
  uint32_t n;
};
static QueueHandle_t colaVoz = nullptr;  // 1 lugar: el pedido nuevo reemplaza al anterior (d = nullptr: callar)
static volatile bool vozSonando = false;
static const float VOZ_REFUERZO = 3.98f;  // +12 dB antes del limitador, como la 05b v2 (r12)
static const float VOZ_ESCALA = 0.85f;    // a volumen 10 los picos quedan en ≈ −2.5 dBFS
#endif
static volatile uint32_t micMuestras = 0;
// 3 dic: al empezar a escuchar suena el bip de «te escucho» (≈ 170 ms + la cola del I2S). Ese bip
// entraba a la grabación (rms y pico altos) y al modelo de voz, que se entrenó SIN bip. Se descartan
// los primeros 300 ms (el filtro sigue corriendo para quedar asentado).
static volatile uint32_t micDescartar = 0;
static const uint32_t MIC_DESCARTE = 4800;  // 300 ms a 16 kHz
static volatile double micSuma2 = 0;
static volatile int32_t micPico = 0;
// Grabación para el modelo de voz: se guarda con la MISMA conversión que la prueba 04
// (>>14 y pasa-altos de 100 Hz), que es como se graba el dataset con grabar_comandos.py.
static const uint32_t VOZ_MAX = 16000 * 3;  // hasta 3 s mientras se mantiene HABLAR
static int16_t *vozClip = nullptr;
// Conversión del INMP441 (24 bits alineado a la izquierda en 32 bits) a 16 bits con +12 dB (>>14)
// y filtro pasa-altos Butterworth de 2.º orden en 100 Hz (16 kHz). Quita la deriva lenta y las
// vibraciones por debajo de la voz: medido el 2 dic con la 04d, el silencio pasó de −34 a −67 dBFS
// y la voz quedó 37 dB arriba. DEBE ser idéntica en la prueba 04, la 06 y desofi_fw.
static float hx1 = 0, hx2 = 0, hy1 = 0, hy2 = 0;
static inline int16_t convertirVoz(int32_t crudo) {
  const float b0 = 0.972613898f, b1 = -1.945227797f, b2 = 0.972613898f, a1 = -1.944477658f, a2 = 0.945977936f;
  float x = (float)(crudo >> 14);
  float y = b0 * x + b1 * hx1 + b2 * hx2 - a1 * hy1 - a2 * hy2;
  hx2 = hx1;
  hx1 = x;
  hy2 = hy1;
  hy1 = y;
  if (y > 32767) y = 32767;
  if (y < -32768) y = -32768;
  return (int16_t)y;
}
#if !TOQUE_COMO_BOTON
static uint32_t toqueBase = 0;
#endif

static void tareaAudio(void *) {
  const float SR = 16000.0f;
  int16_t buf[256];
  float fase = 0, amp = 0;
#if DESOFI_FRASES
  const int16_t *vd = nullptr;
  uint32_t vn = 0, vp = 0;
  // Pasa-altos de 440 Hz (igual que la 05b v2): la bocina chica no da graves y con ellos solo distorsiona
  const float w = 6.2831853f * 440.0f / SR, al = sinf(w) / (2 * 0.7071f), cw = cosf(w), a0 = 1 + al;
  const float hb0 = (1 + cw) / 2 / a0, hb1 = -(1 + cw) / a0, ha1 = -2 * cw / a0, ha2 = (1 - al) / a0;
  float vx1 = 0, vx2 = 0, vy1 = 0, vy2 = 0, env = 0;
#endif
  for (;;) {
#if DESOFI_FRASES
    PedidoVoz p;
    if (xQueueReceive(colaVoz, &p, 0) == pdTRUE) {
      vd = p.d;
      vn = p.n;
      vp = 0;
      vx1 = vx2 = vy1 = vy2 = env = 0;
      vozSonando = vd != nullptr;
    }
    if (vd) {
      float g = audioVol / 10.0f * VOZ_ESCALA * 32767.0f;
      for (int i = 0; i < 256; i++) {
        float x = vp < vn ? vd[vp++] * (VOZ_REFUERZO / 32768.0f) : 0.0f;
        float y = hb0 * x + hb1 * vx1 + hb0 * vx2 - ha1 * vy1 - ha2 * vy2;
        vx2 = vx1;
        vx1 = x;
        vy2 = vy1;
        vy1 = y;
        float a = fabsf(y);
        env = a > env ? a : env * 0.99922f;  // limitador: ataque inmediato, suelta en ~80 ms
        if (env > 0.89f) y *= 0.89f / env;   // techo ≈ −1 dBFS: los picos no recortan
        buf[i] = (int16_t)(y * g);
      }
      amp = 0;  // el tono que siga arranca con su rampa
      if (vp >= vn) {
        vd = nullptr;
        vozSonando = false;
      }
      escribirAmp(buf, 256);
      continue;
    }
#endif
    uint16_t f = audioF;
    float v = audioVol / 10.0f;
    float objetivo = f ? 16000.0f * v * v : 0;  // −6 dBFS como máximo: cuida la bocina y el consumo
    for (int i = 0; i < 256; i++) {
      amp += (objetivo - amp) * 0.02f;  // rampa corta: evita «clics»
      buf[i] = (int16_t)(amp * sinf(fase));
      fase += 6.2831853f * f / SR;
      if (fase > 6.2831853f) fase -= 6.2831853f;
    }
    escribirAmp(buf, 256);
  }
}

static void tareaMic(void *) {
  int32_t buf[256];
  for (;;) {
    size_t n = i2sMic.readBytes((char *)buf, sizeof(buf)) / 4;
    if (!capturando) continue;
    size_t i0 = 0;
    uint32_t desc = micDescartar;
    if (desc) {
      i0 = desc < n ? desc : n;
      for (size_t i = 0; i < i0; i++) convertirVoz(buf[i]);
      micDescartar = desc - i0;
    }
    double suma = 0;
    int32_t pico = micPico;
    uint32_t k = micMuestras;
    for (size_t i = i0; i < n; i++) {
      int16_t s = convertirVoz(buf[i]);
      suma += (double)s * s;
      if (abs(s) > pico) pico = abs(s);
      if (vozClip && k < VOZ_MAX) vozClip[k++] = s;
    }
    micSuma2 = micSuma2 + suma;
    micPico = pico;
    // 4 dic: antes sumaba n (también las muestras descartadas del bip) y la grabación empezaba en
    // vozClip[4800]: los primeros 0.3 s eran basura de la PSRAM a todo volumen (lo delató el audio que
    // llega a la PC). Eso también confundía al modelo de la ESP32, que elige «el mejor segundo» por energía.
    micMuestras = micMuestras + (uint32_t)(n - i0);
  }
}

static void audioBegin() {
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);  // enciende el MAX98357A (canal izquierdo)
  i2sAmp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  ampOk = i2sAmp.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO, I2S_STD_SLOT_BOTH);
  if (!ampOk) Serial.println(F("# ERROR: no arrancó el I2S del amplificador"));
  i2sMic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  micOk = i2sMic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  if (!micOk) Serial.println(F("# ERROR: no arrancó el I2S del micrófono"));
#if DESOFI_FRASES
  colaVoz = xQueueCreate(1, sizeof(PedidoVoz));
#endif
  xTaskCreatePinnedToCore(tareaAudio, "audio", 6144, nullptr, 3, nullptr, 0);
  size_t bytes = VOZ_MAX * sizeof(int16_t);
  vozClip = (int16_t *)(psramFound() ? ps_malloc(bytes) : malloc(bytes));
  if (!vozClip) Serial.println(F("# ERROR: sin memoria para grabar la voz"));
  mfccIniciar();
  xTaskCreatePinnedToCore(tareaMic, "mic", 4096, nullptr, 2, nullptr, 0);
}
static void audioFrecuencia(uint16_t f, uint8_t vol) {
  audioVol = vol;
  audioF = f;
}
// Manda bytes en base64 sin armar todo el texto en memoria (igual que la prueba 04_microfono).
static void enviarBase64(const uint8_t *d, size_t n) {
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
// Una sola línea JSON: {"t":"audio","id":N,"sr":16000,"n":muestras,"rms":R,"b64":"…"} (PCM 16 bits LE).
// 3 s de audio ≈ 128 KB de texto: por el USB nativo tarda ~0.3 s.
static void enviarAudioPC(const int16_t *m, uint32_t n, double rms, uint32_t id) {
  Serial.printf("{\"t\":\"audio\",\"id\":%lu,\"sr\":16000,\"n\":%lu,\"rms\":%.0f,\"b64\":\"", (unsigned long)id,
                (unsigned long)n, rms);
  enviarBase64((const uint8_t *)m, (size_t)n * sizeof(int16_t));
  Serial.println("\"}");
}
static void micInicio() {
  esperandoPC = false;  // una grabación nueva deja sin efecto la respuesta pendiente
  micSuma2 = 0;
  micPico = 0;
  micMuestras = 0;
  micDescartar = MIC_DESCARTE;
  capturando = true;
}
#if DESOFI_VOZ
// Modelo: si, no, pausa, cancela, estoy_bien, cuanto_llevo, repite, sube, baja, ayuda, luz, _ruido, _otras
// Comando (protocolo.h): C_SI … C_LUZ iguales; _ruido → C_SILENCIO; _otras → C_DESCONOCIDO.
static Comando claseAComando(int k) {
  if (k >= 0 && k <= (int)C_LUZ) return (Comando)k;
  return k == 11 ? C_SILENCIO : C_DESCONOCIDO;
}
#endif
static void micFin(bool reconocer, uint32_t t) {
  capturando = false;
  delay(20);  // deja terminar el último bloque de la tarea del micrófono
  uint32_t n = micMuestras;
  if (n > VOZ_MAX) n = VOZ_MAX;
  double rms = n ? sqrt(micSuma2 / n) : 0;
  Serial.printf("# micrófono: %lu ms, rms=%.0f, pico=%ld\n", (unsigned long)(n / 16), rms, (long)micPico);
  if (!reconocer || !vozClip) return;
  // 4 dic: con la app de la PC escuchando, el audio va primero a la PC (Google + Vosk). Mientras la
  // PC lo reconoce, la ESP32 calcula su propio resultado y lo guarda por si la PC no contesta.
  const bool aPC = vozPCActiva(millis()) && n > 1600;  // > 0.1 s de voz
  if (aPC) {
    idAudio++;
    Serial.println(F("# voz: mando el audio a la PC (Google + Vosk)…"));
    enviarAudioPC(vozClip, n, rms, idAudio);
    esperandoPC = true;
    tEsperaPC = millis();
  }
#if DESOFI_VOZ
  for (uint32_t i = n; i < MFCC_MUESTRAS && i < VOZ_MAX; i++) vozClip[i] = 0;  // menos de 1 s: se rellena
  size_t total = n < MFCC_MUESTRAS ? MFCC_MUESTRAS : n;
  size_t ini = mfccInicioMejorSegundo(vozClip, total);
  uint32_t t0 = millis();
  float conf = 0;
  int k = redVozDesdeAudio(vozClip + ini, &conf);
  Serial.printf("# voz%s: %s (%.0f %%) en %lu ms\n", aPC ? " (respaldo ESP32)" : "", redVozNombre(k), conf * 100,
                (unsigned long)(millis() - t0));
  if (aPC) {
    cmdLocal = claseAComando(k);
    confLocal = conf;
    return;
  }
  app.voz(claseAComando(k), conf, millis());
#else
  if (aPC) {
    cmdLocal = C_DESCONOCIDO;
    confLocal = 0;
    return;
  }
  Serial.println(F("# voz: falta el modelo (copia red_voz_pesos.h a desofi_fw y vuelve a subir)"));
#endif
}
#if TOQUE_COMO_BOTON  // 5.º botón en GPIO13 (igual que los otros: a GND, pull-up interno)
static void toqueBegin() { pinMode(PIN_TOQUE, INPUT_PULLUP); }
static bool leerToque() { return digitalRead(PIN_TOQUE) == LOW; }
#else  // sensor capacitivo con cinta de cobre
static void toqueBegin() {
  uint32_t s = 0;
  for (int i = 0; i < 16; i++) {
    s += touchRead(PIN_TOQUE);
    delay(5);
  }
  toqueBase = s / 16;
  Serial.printf("# toque: lectura en reposo %lu\n", (unsigned long)toqueBase);
}
static bool leerToque() {
  static uint32_t tLect = 0;
  static bool tocado = false;
  if (millis() - tLect < 20) return tocado;  // touchRead tarda: basta con leerlo cada 20 ms
  tLect = millis();
  uint32_t v = touchRead(PIN_TOQUE);  // en el S3 la lectura SUBE al tocar
  tocado = v > toqueBase + toqueBase * TOQUE_MARGEN_PCT / 100;
  if (!tocado) toqueBase = (toqueBase * 63 + v) / 64;  // sigue cambios lentos (temperatura, humedad)
  return tocado;
}
#endif
static void brilloPantalla(uint8_t b) { ledcWrite(PIN_TFT_BL, b); }
#endif

// =============================================================================
// Frases habladas. La App pide una frase (F_HOLA, F_CANSADO…); aquí se espera a que termine
// el tono del mismo evento y se manda a la tarea de audio. «¡Descansa ya!» no espera a nadie.
// =============================================================================
static Frase vozPendiente = F_NINGUNA;
#if DESOFI_FRASES
static int vozIdx[F_TOTAL];  // Frase → índice en FRASES[] (−1 si falta)
static void vozBegin() {
  int n = 0;
  for (int f = 0; f < F_TOTAL; f++) {
    vozIdx[f] = -1;
    for (int i = 0; i < NFRASES; i++)
      if (f != F_NINGUNA && !strcmp(FRASES[i].nombre, fraseNombre((Frase)f))) vozIdx[f] = i;
    n += vozIdx[f] >= 0;
  }
  Serial.printf("# voz: %d de %d frases cargadas\n", n, (int)F_TOTAL - 1);
}
static bool vozOcupada() { return vozSonando || uxQueueMessagesWaiting(colaVoz) > 0; }
static void vozParar() {
  vozPendiente = F_NINGUNA;
  if (!colaVoz || !vozOcupada()) return;
  PedidoVoz p = {nullptr, 0};
  xQueueOverwrite(colaVoz, &p);
}
static void vozTick() {
  if (vozPendiente == F_NINGUNA || sonido.sonando() || vozOcupada()) return;
  int i = vozIdx[vozPendiente];
  vozPendiente = F_NINGUNA;
  if (i < 0) return;
  PedidoVoz p = {FRASES[i].datos, FRASES[i].n};
  xQueueOverwrite(colaVoz, &p);
  Serial.printf("# voz: «%s»\n", FRASES[i].texto);
}
#else  // Wokwi o sin frases_voz.h: solo se anuncia en el monitor serie
static void vozBegin() {}
static void vozParar() { vozPendiente = F_NINGUNA; }
static void vozTick() {
  if (vozPendiente == F_NINGUNA) return;
  Serial.printf("# voz: %s (sin frases_voz.h: solo tonos)\n", fraseNombre(vozPendiente));
  vozPendiente = F_NINGUNA;
}
#endif
static void escuchaPedir(uint32_t seg, uint32_t t);
static bool escAutoOn = true;
static void vozPedir(Frase f) {
  if (f == F_DESCANSA) vozParar();  // el aviso crítico corta lo que se esté diciendo
  vozPendiente = f;
  // 7 dic (2): si DESOFÍ hace una pregunta, escucha la respuesta sin que presiones HABLAR
  if (escAutoOn && (f == F_CANSADO || f == F_REGRESO)) escuchaPedir(5, millis());
}

// =============================================================================
// 7 dic (2): ESCUCHA DE SEGUIMIENTO. Cuando DESOFÍ pregunta algo (ella misma o la app con
// {"t":"escucha","seg":5}), espera a terminar de hablar, suena el bip de «te escucho» y abre el
// micrófono sin botón: si oyes voz, graba hasta 0.7 s de silencio (máx. 3 s) y sigue el camino normal
// (PC con Google/Vosk o el modelo de la ESP32). Si nadie habla en `seg` segundos, se cierra sola.
// =============================================================================
static bool escPend = false, escAuto = false, escVoz = false;
static uint32_t escPedida = 0, escIni = 0, escUltVoz = 0, escSegMs = 5000, escTBloque = 0, escN0 = 0;
static double escS0 = 0, escRuido = 0;
static void escuchaPedir(uint32_t seg, uint32_t t) {
  if (!seg) return;
  escPend = true;
  escPedida = t;
  escSegMs = (seg > 10 ? 10 : seg) * 1000;
}
static void escuchaTick(uint32_t t) {
#if DESOFI_SIM  // en Wokwi no hay micrófono: solo se anuncia
  if (escPend) {
    escPend = false;
    Serial.println(F("# escucha: (simulación) aquí se abriría el micrófono sin botón"));
  }
  (void)t;
  return;
#else
  if (escPend) {
    if (capturando || app.escuchando()) {  // ya presionaste HABLAR: no hace falta
      escPend = false;
      return;
    }
#if DESOFI_FRASES
    if (vozSonando || vozPendiente != F_NINGUNA) {  // espera a que DESOFÍ termine de hablar
      escPedida = t;
      return;
    }
#endif
    if (t - escPedida < 350) return;
    escPend = false;
    escAuto = true;
    escVoz = false;
    escIni = escTBloque = t;
    escN0 = 0;
    escS0 = 0;
    escRuido = 0;
    EventoGesto e = {G_HABLAR_INICIO, t};
    app.gesto(e);
    Serial.println(F("# escucha: micrófono abierto sin botón"));
    return;
  }
  if (!escAuto) return;
  if (!capturando) {  // se canceló por otro lado
    escAuto = false;
    return;
  }
  if (t - escTBloque >= 100) {  // energía de los últimos 100 ms
    uint32_t n = micMuestras;
    double s2 = micSuma2;
    double rms = n > escN0 ? sqrt((s2 - escS0) / (double)(n - escN0)) : 0;
    escN0 = n;
    escS0 = s2;
    escTBloque = t;
    if (n > 0 && escRuido == 0) escRuido = rms;  // primer bloque tras el bip = ruido del lugar
    double umbral = escRuido * 3 > ESCUCHA_UMBRAL ? escRuido * 3 : ESCUCHA_UMBRAL;
    if (n > 0 && rms > umbral) {
      escVoz = true;
      escUltVoz = t;
    }
  }
  bool fin = escVoz && (t - escUltVoz > 700 || micMuestras >= VOZ_MAX);
  bool cancela = !escVoz && t - escIni > escSegMs;
  if (fin || cancela) {
    escAuto = false;
    EventoGesto e = {fin ? G_HABLAR_FIN : G_HABLAR_CANCELA, t};
    app.gesto(e);
    Serial.println(fin ? F("# escucha: listo, reconociendo") : F("# escucha: nadie habló, la cierro"));
  }
#endif
}

// =============================================================================
// 7 dic: audio de la PC por la bocina de DESOFÍ. La app manda frases nuevas (comando nuevo, guía de
// «Conóceme», recordatorios) en pedazos: {"t":"pcm","i":0,"d":"<base64 de int16 16 kHz>"} … y al final
// {"t":"pcm","fin":1,"n":N}. Se juntan en la PSRAM y se reproducen como una frase más (mismo filtro,
// limitador y volumen). Si falta un pedazo (i fuera de orden) el clip se descarta.
// =============================================================================
static const uint32_t PCM_MAX = 16000 * 12;  // 12 s = 384 KB en PSRAM
static int16_t *pcmBuf = nullptr;
static uint32_t pcmN = 0, pcmSig = 0;
static bool pcmOk = false;
static int8_t b64Valor(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}
static void pcmLinea(const char *linea) {
  if (strstr(linea, "\"fin\":1")) {
#if DESOFI_FRASES
    if (pcmOk && pcmN > 0) {
      vozPendiente = F_NINGUNA;
      PedidoVoz p = {pcmBuf, pcmN};
      xQueueOverwrite(colaVoz, &p);
      Serial.printf("# pcm: reproduciendo %.1f s de la PC\n", pcmN / 16000.0f);
    } else {
      Serial.println(F("# pcm: se perdió un pedazo, no lo reproduzco"));
    }
#else
    Serial.printf("# pcm: %u muestras (sin bocina en este modo)\n", (unsigned)pcmN);
#endif
    pcmOk = false;
    return;
  }
  const char *pi = strstr(linea, "\"i\":");
  const char *pd = strstr(linea, "\"d\":\"");
  if (!pi || !pd) return;
  uint32_t i = (uint32_t)atol(pi + 4);
  if (i == 0) {
    if (!pcmBuf) pcmBuf = (int16_t *)(psramFound() ? ps_malloc(PCM_MAX * 2) : nullptr);
    if (!pcmBuf) {
      Serial.println(F("# pcm: sin PSRAM para el audio de la PC"));
      return;
    }
    vozParar();  // lo nuevo reemplaza a lo que estuviera sonando
    pcmN = 0;
    pcmSig = 0;
    pcmOk = true;
  }
  if (!pcmOk || i != pcmSig) {
    pcmOk = false;
    return;
  }
  pcmSig++;
  // base64 → bytes little-endian → int16
  uint32_t acc = 0;
  int bits = 0;
  uint8_t bajo = 0;
  bool hayBajo = false;
  for (const char *c = pd + 5; *c && *c != '"'; c++) {
    int8_t v = b64Valor(*c);
    if (v < 0) continue;  // '=' de relleno
    acc = (acc << 6) | (uint32_t)v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      uint8_t b = (uint8_t)(acc >> bits);
      if (!hayBajo) {
        bajo = b;
        hayBajo = true;
      } else {
        if (pcmN < PCM_MAX) pcmBuf[pcmN++] = (int16_t)((uint16_t)bajo | ((uint16_t)b << 8));
        hayBajo = false;
      }
    }
  }
}

// =============================================================================
static uint8_t leerBotones() {
  uint8_t m = 0;
  if (digitalRead(PIN_BTN_HABLAR) == LOW) m |= 1 << B_HABLAR;
  if (digitalRead(PIN_BTN_SILENCIAR) == LOW) m |= 1 << B_SILENCIAR;
  if (digitalRead(PIN_BTN_VOLMENOS) == LOW) m |= 1 << B_VOLMENOS;
  if (digitalRead(PIN_BTN_VOLMAS) == LOW) m |= 1 << B_VOLMAS;
  if (leerToque()) m |= 1 << B_TOQUE;
  return m;
}

// Los botones se leen en su propia tarea cada 5 ms. Así un clic corto no se
// pierde aunque el programa principal esté ocupado dibujando la cara
// (importante en Wokwi, que corre más lento que la tarjeta real).
static QueueHandle_t colaGestos = nullptr;
static void tareaBotones(void *) {
  TickType_t ultimo = xTaskGetTickCount();
  for (;;) {
    gestos.actualizar(millis(), leerBotones());
    EventoGesto e;
    while (gestos.siguiente(e)) xQueueSend(colaGestos, &e, 0);
    vTaskDelayUntil(&ultimo, pdMS_TO_TICKS(5));
  }
}

static void diagnosticoAudio() {
#if DESOFI_SIM
  Serial.println(F("# audio: en Wokwi solo hay buzzer"));
#else
  digitalWrite(PIN_AMP_SD, HIGH);  // por si acaso: amplificador encendido
  Serial.printf("# audio: I2S amplificador %s · I2S micrófono %s · SD = GPIO%d en alto · volumen %u/%u%s\n",
                ampOk ? "OK" : "ERROR", micOk ? "OK" : "ERROR", PIN_AMP_SD, app.vista().volumen, app.vista().volMax,
                app.silencio() ? " · EN SILENCIO (presiona SILENCIAR)" : "");
  Serial.printf("# audio: frases %s · tono de 440 Hz por 1 s…\n", DESOFI_FRASES ? "cargadas" : "NO incluidas");
  uint8_t v = app.vista().volumen ? app.vista().volumen : 5;
  audioFrecuencia(440, v);
  delay(1000);
  audioFrecuencia(0, v);
  delay(150);
  vozPedir(F_ENTENDIDO);
  Serial.println(F("# audio: si no oíste el tono, revisa VIN (≈5 V), GND, SD (≈3.3 V), DIN, BCLK, LRC y la bocina"));
#endif
}

static void ayuda() {
  Serial.println(F("# ---- DESOFI: atajos para el monitor serie ----"));
  Serial.println(F("#  n 20 | n 45 | n 70 | n 90   nivel de fatiga (monitoreo, precaución, alerta, crítico)"));
  Serial.println(F("#  rostro 0 | rostro 1        sin rostro / con rostro"));
  Serial.println(F("#  voz pausa | voz si | voz no | voz cancela | voz estoy bien | voz cuanto"));
  Serial.println(F("#  voz repite | voz sube | voz baja | voz ayuda | voz luz | voz xyz (desconocido)"));
  Serial.println(F("#  fuente pc | fuente cargador   límites de energía"));
  Serial.println(F("#  calibrado                      la PC terminó de calibrar"));
  Serial.println(F("#  audio                          diagnóstico: estado del I2S + tono de 440 Hz + «Entendido»"));
  Serial.println(F("#  También acepta JSON: {\"t\":\"estado\",\"nivel\":63,\"estado\":\"alerta\"}"));
}

static void guardarAjustes() {
  const Ajustes &a = app.ajustes();
  prefs.putUChar("vol", a.volumen);
  prefs.putBool("halo", a.haloOn);
  prefs.putUChar("brillo", a.brilloIdx);
  Serial.println(F("# ajustes guardados"));
}

static void leerSerial(uint32_t t) {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n' || ch == '\r') {
      if (!nrx) continue;
      rx[nrx] = 0;
      nrx = 0;
      if (!strcmp(rx, "audio")) {  // diagnóstico: estado del audio + tono de 440 Hz por 1 s + «Entendido»
        diagnosticoAudio();
        continue;
      }
      if (strstr(rx, "\"t\":\"escucha\"")) {  // 7 dic (2): escucha de seguimiento sin botón
        const char *ps = strstr(rx, "\"seg\":");
        const char *po = strstr(rx, "\"on\":");
        if (po) {
          escAutoOn = atoi(po + 5) != 0;
          Serial.printf("# escucha: seguimiento %s\n", escAutoOn ? "encendido" : "apagado");
        }
        if (ps) escuchaPedir((uint32_t)atoi(ps + 6), t);
        continue;
      }
      if (!strncmp(rx, "{\"t\":\"pcm\"", 10)) {  // 7 dic: audio de la PC
        pcmLinea(rx);
        continue;
      }
      if (strstr(rx, "\"t\":\"anim\"") || !strncmp(rx, "anim ", 5)) {  // 7 dic: animación pedida por la app
        char id[16] = {0};
        const char *p = strstr(rx, "\"id\":\"");
        if (p) p += 6;
        else p = rx + 5;  // atajo de texto: «anim confeti»
        uint8_t k = 0;
        while (p[k] && p[k] != '"' && p[k] != ' ' && k < sizeof(id) - 1) { id[k] = p[k]; k++; }
        Anim a = animDesdeTexto(id);
        if (a != AN_NINGUNA) {
          cara.animar(a, t);
          Serial.printf("# anim: %s\n", id);
        } else {
          Serial.printf("# anim desconocida: %s\n", id);
        }
        continue;
      }
      if (strstr(rx, "\"voz_pc\":1")) vozPCHasta = t + VOZ_PC_VIGENCIA;  // latido de la PC con reconocedor
      if (strstr(rx, "\"pc\":1")) {  // respuesta del reconocedor de la PC a un audio
        const char *pid = strstr(rx, "\"id\":");
        uint32_t id = pid ? (uint32_t)atol(pid + 5) : 0;
        if (!esperandoPC || id != idAudio) {
          Serial.println(F("# voz: la respuesta de la PC llegó tarde; la ignoro"));
          continue;
        }
      }
      MsgPC m;
      if (parsearLinea(rx, m)) {
        if (m.tipo == M_VOZ) esperandoPC = false;  // ya hay respuesta (de la PC o escrita a mano)
        if (m.tipo == M_VOZ && (strstr(rx, "\"app\":1") || strstr(rx, "\"cmd\":\"app\""))) app.vozAtendidaPC(t);  // 7 dic (2): la PC contesta
        else if (m.tipo == M_AYUDA) ayuda();
        else app.mensaje(m, t);
      } else {
        Serial.printf("# no entendí la línea: %s  (escribe «ayuda»)\n", rx);
      }
    } else if (nrx < sizeof(rx) - 1) {
      rx[nrx++] = ch;
    }
  }
}

// =============================================================================
void setup() {
  Serial.setRxBufferSize(8192);  // 7 dic: el audio de la PC llega a ~85 KB/s; con 256 B se perdían pedazos
  Serial.begin(SERIAL_BAUD);
  delay(300);
  pinMode(PIN_BTN_HABLAR, INPUT_PULLUP);
  pinMode(PIN_BTN_SILENCIAR, INPUT_PULLUP);
  pinMode(PIN_BTN_VOLMENOS, INPUT_PULLUP);
  pinMode(PIN_BTN_VOLMAS, INPUT_PULLUP);
  toqueBegin();

  // Pantalla: SPI con los pines de la tarjeta, sin MISO (GPIO13 queda para el toque)
  SPI.begin(PIN_TFT_SCK, -1, PIN_TFT_MOSI, -1);
#if DESOFI_SIM
  tft.begin(40000000);
  tft.fillScreen(ILI9341_BLACK);
  tft.setTextColor(0x8C71);
  tft.setTextSize(1);
  tft.setCursor(36, 300);
  tft.print(F("DESOFI - simulacion (GC9A01 -> ILI9341)"));
#else
  ledcAttach(PIN_TFT_BL, 5000, 8);
  brilloPantalla(0);
  tft.begin(80000000);
  tft.setRotation(PANTALLA_ROTACION);  // 6 dic: 2 = gira la cara 180° (carcasa v5, pines hacia arriba)
  tft.fillScreen(0);
#endif
  lienzo = new GFXcanvas16(CARA_LADO, CARA_LADO);
  if (!lienzo || !lienzo->getBuffer()) Serial.println(F("# ERROR: sin memoria para el lienzo de la cara"));

  anillo.begin();
  anillo.setBrightness(255);  // el brillo ya viene calculado por HaloRender
  anillo.clear();
  anillo.show();

  audioBegin();
  vozBegin();

  prefs.begin("desofi", false);
  Ajustes a;
  a.volumen = prefs.getUChar("vol", 6);
  a.haloOn = prefs.getBool("halo", true);
  a.brilloIdx = prefs.getUChar("brillo", 1);

  uint32_t t = millis();
  app.begin(t, a, DESOFI_SIM);
  gestos.begin(t, leerBotones());
  colaGestos = xQueueCreate(24, sizeof(EventoGesto));
  xTaskCreatePinnedToCore(tareaBotones, "botones", 3072, nullptr, 4, nullptr, 1);
  cara.begin(esp_random(), t);
  Serial.printf("# DESOFI fw %s %s · escribe «ayuda» para ver los atajos\n", DESOFI_FW_VERSION,
                DESOFI_SIM ? "(simulación)" : "(hardware)");
}

void loop() {
  uint32_t t = millis();

  // 1) Entradas
  EventoGesto e;
  while (xQueueReceive(colaGestos, &e, 0) == pdTRUE) app.gesto(e);
  leerSerial(t);
  escuchaTick(t);
  if (esperandoPC && (int32_t)(t - tEsperaPC) > (int32_t)ESPERA_PC_MS) {
    esperandoPC = false;
    Serial.println(F("# voz: la PC no respondió a tiempo; uso el modelo de la ESP32"));
    app.voz(cmdLocal, confLocal, t);
  }
  app.esperaPensar(vozPCActiva(t) ? PENSAR_CON_PC : 0);  // 0 = lo normal (1.5 s)
#if !DESOFI_SIM
  if (t - tFuente > 1000) {  // con la PC conectada por USB se aplican los límites de energía
    tFuente = t;
    app.fuente((bool)Serial);
  }
#endif
  app.tick(t);

  // 2) Salidas hacia la PC y el hardware
  char linea[128];
  while (app.sacarLinea(linea, sizeof(linea))) Serial.println(linea);
  Accion a;
  while (app.sacarAccion(a)) {
    switch (a) {
      case A_GUARDAR: guardarAjustes(); break;
      case A_REINICIAR:
        Serial.println(F("# reiniciando…"));
        delay(200);
        ESP.restart();
        break;
      case A_WIFI: Serial.println(F("# Wi-Fi: el punto de acceso DESOFI-xxxx llega en la v0.2")); break;
      case A_ESCUCHAR_INICIO:
        vozParar();  // que el micrófono no grabe a DESOFÍ hablando
        micInicio();
        break;
      case A_ESCUCHAR_FIN: micFin(true, t); break;
      case A_ESCUCHAR_CANCELA: micFin(false, t); break;
      default: break;
    }
  }
  Sonido s;
  while (app.sacarSonido(s)) {
    if (prioridadSonido(s) >= 2) vozParar();  // aviso, alerta o crítico: lo nuevo manda
    sonido.tocar(s, t);
  }
  Frase fr;
  while (app.sacarFrase(fr)) vozPedir(fr);
  static bool callado = false;  // silencio o dormido: se corta la frase en curso
  bool c = app.silencio() || app.dormido();
  if (c && !callado) vozParar();
  callado = c;
  uint16_t f;
  if (sonido.tick(t, f)) audioFrecuencia(f, app.vista().volumen);
#if !DESOFI_SIM
  audioVol = app.vista().volumen;  // la frase en curso sigue los botones de volumen
#endif
  vozTick();

  // 3) Halo (50 Hz)
  if (t - tHalo >= 20) {
    tHalo = t;
    uint8_t cols[HALO_LEDS][3];
    halo.calcular(app.vista().halo, t, cols, HALO_LEDS);
    for (uint8_t i = 0; i < HALO_LEDS; i++) anillo.setPixelColor(i, cols[i][0], cols[i][1], cols[i][2]);
    anillo.show();
  }

  // 4) Cara (hasta 20 cuadros por segundo; solo se manda si cambió)
  if (lienzo && t - tCara >= CARA_FPS_MS) {
    tCara = t;
    const Vista &v = app.vista();
    if (cara.dibujar(*lienzo, v, t)) tft.drawRGBBitmap(0, CARA_Y, lienzo->getBuffer(), CARA_LADO, CARA_LADO);
    brilloPantalla(v.pantalla ? v.brilloPantalla : 0);
    if (v.expr != exprLog || strcmp(v.inf, infLog)) {  // registro legible de lo que muestra la cara
      exprLog = v.expr;
      strncpy(infLog, v.inf, sizeof(infLog) - 1);
      Serial.printf("# cara: %s", exprNombre(v.expr));
      if (v.inf[0]) {
        Serial.print(F(" | "));
        for (const char *p = v.inf; *p; p++) Serial.print(*p == '\n' ? ' ' : *p);
      }
      Serial.println();
    }
  }
}
