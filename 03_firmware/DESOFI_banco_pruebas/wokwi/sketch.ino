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
// DESOFI_SIM = 0: hardware real. GC9A01A, MAX98357A por I2S, INMP441, toque.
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
static char rx[256];
static size_t nrx = 0;
static Expr exprLog = E_TOTAL;
static char infLog[48] = "";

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
static void micFin() { Serial.println(F("# micrófono: no existe en Wokwi; escribe «voz pausa» para simular")); }
static bool leerToque() { return digitalRead(PIN_TOQUE) == LOW; }
static void toqueBegin() { pinMode(PIN_TOQUE, INPUT_PULLUP); }
static void brilloPantalla(uint8_t) {}  // la ILI9341 de Wokwi no simula la luz de fondo

#else  // ---------------- hardware real ----------------
I2SClass i2sAmp;
I2SClass i2sMic;
static volatile uint16_t audioF = 0;
static volatile uint8_t audioVol = 6;
static volatile bool capturando = false;
static volatile uint32_t micMuestras = 0;
static volatile double micSuma2 = 0;
static volatile int32_t micPico = 0;
static uint32_t toqueBase = 0;

static void tareaAudio(void *) {
  const float SR = 16000.0f;
  int16_t buf[256];
  float fase = 0, amp = 0;
  for (;;) {
    uint16_t f = audioF;
    float v = audioVol / 10.0f;
    float objetivo = f ? 16000.0f * v * v : 0;  // −6 dBFS como máximo: cuida la bocina y el consumo
    for (int i = 0; i < 256; i++) {
      amp += (objetivo - amp) * 0.02f;  // rampa corta: evita «clics»
      buf[i] = (int16_t)(amp * sinf(fase));
      fase += 6.2831853f * f / SR;
      if (fase > 6.2831853f) fase -= 6.2831853f;
    }
    i2sAmp.write((uint8_t *)buf, sizeof(buf));  // se bloquea hasta que hay lugar: marca el ritmo
  }
}

static void tareaMic(void *) {
  int32_t buf[256];
  for (;;) {
    size_t n = i2sMic.readBytes((char *)buf, sizeof(buf)) / 4;
    if (!capturando) continue;
    double suma = 0;
    int32_t pico = micPico;
    for (size_t i = 0; i < n; i++) {
      int32_t s = buf[i] >> 14;  // dato de 24 bits alineado a la izquierda → ~18 bits útiles
      suma += (double)s * s;
      if (abs(s) > pico) pico = abs(s);
    }
    micSuma2 = micSuma2 + suma;
    micPico = pico;
    micMuestras = micMuestras + n;
  }
}

static void audioBegin() {
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);  // enciende el MAX98357A (canal izquierdo)
  i2sAmp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  if (!i2sAmp.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT))
    Serial.println(F("# ERROR: no arrancó el I2S del amplificador"));
  i2sMic.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  if (!i2sMic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT))
    Serial.println(F("# ERROR: no arrancó el I2S del micrófono"));
  xTaskCreatePinnedToCore(tareaAudio, "audio", 4096, nullptr, 3, nullptr, 0);
  xTaskCreatePinnedToCore(tareaMic, "mic", 4096, nullptr, 2, nullptr, 0);
}
static void audioFrecuencia(uint16_t f, uint8_t vol) {
  audioVol = vol;
  audioF = f;
}
static void micInicio() {
  micSuma2 = 0;
  micPico = 0;
  micMuestras = 0;
  capturando = true;
}
static void micFin() {
  capturando = false;
  uint32_t n = micMuestras;
  double rms = n ? sqrt(micSuma2 / n) : 0;
  Serial.printf("# micrófono: %lu ms, rms=%.0f, pico=%ld (el modelo de voz llega en la v0.2)\n",
                (unsigned long)(n / 16), rms, (long)micPico);
}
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
static void brilloPantalla(uint8_t b) { ledcWrite(PIN_TFT_BL, b); }
#endif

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

static void ayuda() {
  Serial.println(F("# ---- DESOFI: atajos para el monitor serie ----"));
  Serial.println(F("#  n 20 | n 45 | n 70 | n 90   nivel de fatiga (monitoreo, precaución, alerta, crítico)"));
  Serial.println(F("#  rostro 0 | rostro 1        sin rostro / con rostro"));
  Serial.println(F("#  voz pausa | voz si | voz no | voz cancela | voz estoy bien | voz cuanto"));
  Serial.println(F("#  voz repite | voz sube | voz baja | voz ayuda | voz luz | voz xyz (desconocido)"));
  Serial.println(F("#  fuente pc | fuente cargador   límites de energía"));
  Serial.println(F("#  calibrado                      la PC terminó de calibrar"));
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
      MsgPC m;
      if (parsearLinea(rx, m)) {
        if (m.tipo == M_AYUDA) ayuda();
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
  tft.fillScreen(0);
#endif
  lienzo = new GFXcanvas16(CARA_LADO, CARA_LADO);
  if (!lienzo || !lienzo->getBuffer()) Serial.println(F("# ERROR: sin memoria para el lienzo de la cara"));

  anillo.begin();
  anillo.setBrightness(255);  // el brillo ya viene calculado por HaloRender
  anillo.clear();
  anillo.show();

  audioBegin();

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
      case A_ESCUCHAR_INICIO: micInicio(); break;
      case A_ESCUCHAR_FIN:
      case A_ESCUCHAR_CANCELA: micFin(); break;
      default: break;
    }
  }
  Sonido s;
  while (app.sacarSonido(s)) sonido.tocar(s, t);
  uint16_t f;
  if (sonido.tick(t, f)) audioFrecuencia(f, app.vista().volumen);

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
