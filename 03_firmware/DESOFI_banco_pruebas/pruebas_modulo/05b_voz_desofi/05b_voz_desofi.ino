// =============================================================================
// DESOFÍ · Prueba 05b · La voz de DESOFÍ por la bocina (frases pregrabadas) · v2 (2 dic)
//
// Mismas conexiones que la prueba 05 (MAX98357A):
//   VIN → 5V   GND → riel azul   DIN → GPIO7 (J1-7)   BCLK → GPIO15 (J1-8)
//   LRC → GPIO16 (J1-9)   SD → GPIO8 (J1-12)   GAIN sin conectar   Bocina a + y −
//
// Las frases están en frases_voz.h (16 kHz, 16 bits, voz femenina MBROLA es3).
//
// Cambios v2:
//   · Filtro de graves en 440 Hz desde el arranque (antes empezaba apagado).
//   · REFUERZO: las frases tienen picos muy altos y un nivel promedio bajo (≈ −23 dBFS),
//     por eso se oían bajitas aunque se subiera el volumen. Ahora pasan por un
//     limitador: se amplifican (12 dB por defecto) y los picos se contienen para que
//     no recorten. Resultado: la voz se oye bastante más fuerte con el mismo volumen.
//   · Volumen en pasos de 5 % hasta 100 % y escalera automática como en la 05c.
//
// Comandos por el Monitor serie (115200, «New Line»):
//   1 … 7    dice esa frase              t    dice todas            l   lista
//   + / -    volumen ±5 %                v60  volumen al 60 % (5–100)
//   a        escalera: dice la frase 1 al 30, 40 … 100 % (anota dónde suena mejor)
//   r12      refuerzo en dB (0–18; r0 lo apaga)
//   h440     filtro de graves en Hz (100–2000; h0 lo apaga)
//   p1.1     tono/velocidad (0.7–1.6; p1 normal)
//   x        tono de referencia de 440 Hz, 1 s, al volumen actual
//   ?        muestra los ajustes
// =============================================================================
#include <ESP_I2S.h>

#include "frases_voz.h"

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "Instala el núcleo esp32 3.x en el gestor de tarjetas"
#endif

const int PIN_AMP_DIN = 7, PIN_AMP_BCLK = 15, PIN_AMP_LRC = 16, PIN_AMP_SD = 8;
const int SR = 16000;
I2SClass amp;

float volumen = 0.60f;
float corteHz = 440.0f;   // filtro pasa-altos (0 = apagado)
float refuerzoDb = 12.0f; // amplificación antes del limitador
float tono = 1.0f;

float b0, b1, b2, a1, a2, fx1, fx2, fy1, fy2;  // filtro pasa-altos de 2.º orden (biquad)
float envolvente = 0;                           // del limitador

void configurarFiltro() {
  fx1 = fx2 = fy1 = fy2 = 0;
  if (corteHz <= 0) return;
  float w = 2 * 3.14159265f * corteHz / SR, al = sinf(w) / (2 * 0.7071f), cw = cosf(w), a0 = 1 + al;
  b0 = (1 + cw) / 2 / a0; b1 = -(1 + cw) / a0; b2 = (1 + cw) / 2 / a0;
  a1 = -2 * cw / a0; a2 = (1 - al) / a0;
}

float filtrar(float x) {
  if (corteHz <= 0) return x;
  float y = b0 * x + b1 * fx1 + b2 * fx2 - a1 * fy1 - a2 * fy2;
  fx2 = fx1; fx1 = x; fy2 = fy1; fy1 = y;
  return y;
}

// Limitador de picos: ataque inmediato, liberación de ~80 ms. Entrada y salida en −1…1.
float limitar(float x) {
  const float techo = 0.89f;                       // ≈ −1 dBFS
  const float suelta = 0.99922f;                   // exp(−1 / (0.08 s · 16000))
  float a = fabsf(x);
  envolvente = a > envolvente ? a : envolvente * suelta;
  float g = envolvente > techo ? techo / envolvente : 1.0f;
  return x * g;
}

void escribirMuestras(int16_t *buf, int n) { amp.write((uint8_t *)buf, n * sizeof(int16_t)); }

void silencio(uint32_t ms) {
  int16_t buf[256] = {0};
  for (uint32_t k = 0; k < (uint32_t)SR * ms / 1000; k += 256) escribirMuestras(buf, 256);
}

void decir(int i) {
  if (i < 0 || i >= NFRASES) return;
  const FraseVoz &f = FRASES[i];
  Serial.printf("  %d · «%s»  (vol %.0f %% · refuerzo %.0f dB · filtro %.0f Hz · tono x%.2f)\n", i + 1, f.texto,
                volumen * 100, refuerzoDb, corteHz, tono);
  configurarFiltro();
  envolvente = 0;
  const float ganancia = powf(10.0f, refuerzoDb / 20.0f) / 32768.0f;
  int16_t buf[256];
  float pos = 0;
  while (pos < f.n - 1) {
    for (int j = 0; j < 256; j++) {
      float v = 0;
      if (pos < f.n - 1) {
        uint32_t k = (uint32_t)pos;
        float fr = pos - k;
        v = f.datos[k] * (1 - fr) + f.datos[k + 1] * fr;  // interpolación lineal
        pos += tono;
      }
      float y = limitar(filtrar(v) * ganancia) * volumen * 32767.0f;
      if (y > 32767) y = 32767;
      if (y < -32768) y = -32768;
      buf[j] = (int16_t)y;
    }
    escribirMuestras(buf, 256);
  }
  silencio(150);
}

void tonoReferencia() {
  Serial.printf("  tono de 440 Hz al %.0f %%\n", volumen * 100);
  int16_t buf[256];
  float fase = 0;
  for (int k = 0; k < SR; k += 256) {
    for (int j = 0; j < 256; j++) {
      int m = k + j;
      float env = m < 80 ? m / 80.0f : (m > SR - 80 ? (SR - m) / 80.0f : 1.0f);  // sin clics
      buf[j] = (int16_t)(32767.0f * volumen * env * sinf(fase));
      fase += 6.2831853f * 440.0f / SR;
      
      if (fase > 6.2831853f) fase -= 6.2831853f;
    }
    escribirMuestras(buf, 256);
  }
  silencio(150);
}

void escalera() {
  float antes = volumen;
  Serial.println("  Escalera con la frase 1: anota el % que suena mejor y si alguno distorsiona");
  for (int v = 30; v <= 100; v += 10) {
    volumen = v / 100.0f;
    decir(0);
    silencio(400);
  }
  volumen = antes;
  Serial.printf("  Fin de la escalera. Volumen de regreso a %.0f %%\n", volumen * 100);
}

void ajustes() {
  Serial.printf("  volumen %.0f %% · refuerzo %.0f dB · filtro %.0f Hz (0 = apagado) · tono x%.2f\n", volumen * 100,
                refuerzoDb, corteHz, tono);
}

void lista() {
  Serial.println("  Frases:");
  for (int i = 0; i < NFRASES; i++) Serial.printf("    %d  %s\n", i + 1, FRASES[i].texto);
  Serial.println("  Comandos: 1-7 frase · t todas · + / - volumen · v60 · a escalera · r12 refuerzo");
  Serial.println("            h440 filtro · p1.1 tono · x tono 440 Hz · ? ajustes · l lista");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== DESOFI · Prueba 05b v2: la voz de DESOFI ===");
  pinMode(PIN_AMP_SD, OUTPUT);
  digitalWrite(PIN_AMP_SD, HIGH);
  amp.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
  if (!amp.begin(I2S_MODE_STD, SR, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    Serial.println("  ERROR: no arrancó el I2S. Revisa los pines.");
    while (true) delay(1000);
  }
  lista();
  ajustes();
  decir(0);
}

void loop() {
  if (!Serial.available()) {
    silencio(20);
    return;
  }
  String c = Serial.readStringUntil('\n');
  c.trim();
  if (c == "+") {
    volumen += 0.05f;
    if (volumen > 1.0f) volumen = 1.0f;
    ajustes();
  } else if (c == "-") {
    volumen -= 0.05f;
    if (volumen < 0.05f) volumen = 0.05f;
    ajustes();
  } else if (c.startsWith("v")) {
    int v = c.substring(1).toInt();
    if (v >= 5 && v <= 100) volumen = v / 100.0f;
    ajustes();
  } else if (c == "a") {
    escalera();
  } else if (c == "t") {
    for (int i = 0; i < NFRASES; i++) decir(i);
  } else if (c == "l") {
    lista();
  } else if (c == "x") {
    tonoReferencia();
  } else if (c.startsWith("r")) {
    float r = c.substring(1).toFloat();
    if (r >= 0 && r <= 18) refuerzoDb = r;
    ajustes();
  } else if (c.startsWith("h")) {
    float f = c.substring(1).toFloat();
    if (f < 1) corteHz = 0;
    else if (f >= 100 && f <= 2000) corteHz = f;
    ajustes();
  } else if (c.startsWith("p")) {
    float r = c.substring(1).toFloat();
    if (r >= 0.7f && r <= 1.6f) tono = r;
    ajustes();
  } else if (c == "?") {
    ajustes();
  } else if (c.toInt() >= 1 && c.toInt() <= NFRASES) {
    decir(c.toInt() - 1);
  }
}
