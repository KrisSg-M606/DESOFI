// DESOFÍ · Protocolo con la computadora (ver protocolo.h)
#include "protocolo.h"

#include <ArduinoJson.h>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *IDS[C_TOTAL] = {"si", "no", "pausa", "cancela", "estoy_bien", "cuanto", "repite",
                                   "sube", "baja", "ayuda", "luz", "desconocido", "silencio"};
static const char *FRASES[C_TOTAL] = {"sí", "no", "pausa", "cancela", "estoy bien", "¿cuánto llevo?", "repite",
                                      "sube", "baja", "ayuda", "luz", "desconocido", "silencio"};

const char *comandoId(Comando c) { return c < C_TOTAL ? IDS[c] : "desconocido"; }
const char *comandoFrase(Comando c) { return c < C_TOTAL ? FRASES[c] : "desconocido"; }

// Quita acentos comunes (UTF-8) y pasa a minúsculas; espacios y guiones se vuelven «_»
static void normalizar(const char *s, char *out, size_t n) {
  size_t j = 0;
  for (size_t i = 0; s[i] && j + 1 < n; i++) {
    unsigned char ch = (unsigned char)s[i];
    if (ch == 0xC3 && s[i + 1]) {  // á é í ó ú ñ (minúsculas y mayúsculas)
      unsigned char c2 = (unsigned char)s[++i];
      char base = 0;
      switch (c2) {
        case 0xA1: case 0x81: base = 'a'; break;
        case 0xA9: case 0x89: base = 'e'; break;
        case 0xAD: case 0x8D: base = 'i'; break;
        case 0xB3: case 0x93: base = 'o'; break;
        case 0xBA: case 0x9A: base = 'u'; break;
        case 0xB1: case 0x91: base = 'n'; break;
      }
      if (base) out[j++] = base;
      continue;
    }
    if (ch == 0xC2 && s[i + 1]) {  // ¿ ¡ « »
      i++;
      continue;
    }
    if (ch == ' ' || ch == '-') {
      if (j > 0 && out[j - 1] != '_') out[j++] = '_';
      continue;
    }
    if (ch == '?' || ch == '!' || ch == '"' || ch == '.') continue;
    out[j++] = (char)tolower(ch);
  }
  while (j > 0 && out[j - 1] == '_') j--;
  out[j] = 0;
}

Comando comandoDesdeTexto(const char *s) {
  char k[32];
  normalizar(s ? s : "", k, sizeof(k));
  for (uint8_t i = 0; i < C_TOTAL; i++)
    if (!strcmp(k, IDS[i])) return (Comando)i;
  if (!strcmp(k, "cuanto_llevo")) return C_CUANTO;
  if (!strcmp(k, "estoybien")) return C_ESTOY_BIEN;
  if (!strcmp(k, "cancelar")) return C_CANCELA;
  return C_DESCONOCIDO;
}

NivelPC nivelDesdeNumero(uint8_t v) {
  if (v >= 80) return N_CRITICO;
  if (v >= 60) return N_ALERTA;
  if (v >= 35) return N_PRECAUCION;
  return N_MONITOREO;
}

const char *nivelTexto(NivelPC n) {
  switch (n) {
    case N_PRECAUCION: return "precaucion";
    case N_ALERTA: return "alerta";
    case N_CRITICO: return "critico";
    default: return "monitoreo";
  }
}

static bool nivelDesdeTexto(const char *s, NivelPC &n) {
  char k[24];
  normalizar(s ? s : "", k, sizeof(k));
  if (!strcmp(k, "monitoreo") || !strcmp(k, "normal")) n = N_MONITOREO;
  else if (!strcmp(k, "precaucion")) n = N_PRECAUCION;
  else if (!strcmp(k, "alerta")) n = N_ALERTA;
  else if (!strcmp(k, "critico")) n = N_CRITICO;
  else return false;
  return true;
}

static uint8_t limitar100(long v) { return (uint8_t)(v < 0 ? 0 : (v > 100 ? 100 : v)); }

// ---------- Atajos de texto ----------
static bool parsearTexto(const char *linea, MsgPC &m) {
  char cmd[16] = {0};
  const char *p = linea;
  while (*p == ' ') p++;
  size_t k = 0;
  while (*p && *p != ' ' && k + 1 < sizeof(cmd)) cmd[k++] = (char)tolower((unsigned char)*p++);
  cmd[k] = 0;
  while (*p == ' ') p++;
  const char *arg = p;
  m.manual = true;
  if (!strcmp(cmd, "n") || !strcmp(cmd, "nivel")) {
    if (!isdigit((unsigned char)*arg)) return false;
    m.tipo = M_ESTADO;
    m.nivel = limitar100(atol(arg));
    m.estado = nivelDesdeNumero(m.nivel);
    return true;
  }
  if (!strcmp(cmd, "rostro") || !strcmp(cmd, "r")) {
    m.tipo = M_ROSTRO;
    m.rostro = !(arg[0] == '0' || !strncmp(arg, "no", 2));
    return true;
  }
  if (!strcmp(cmd, "voz") || !strcmp(cmd, "v")) {
    if (!*arg) return false;
    m.tipo = M_VOZ;
    m.cmd = comandoDesdeTexto(arg);
    m.conf = 1.0f;
    return true;
  }
  if (!strcmp(cmd, "fuente")) {
    m.tipo = M_FUENTE;
    m.fuentePC = !strncmp(arg, "pc", 2);
    return true;
  }
  if (!strcmp(cmd, "latido") || !strcmp(cmd, "l")) {
    m.tipo = M_LATIDO;
    return true;
  }
  if (!strcmp(cmd, "calibrado")) {
    m.tipo = M_CONFIG;
    m.calibrado = true;
    return true;
  }
  if (!strcmp(cmd, "ayuda") || !strcmp(cmd, "?") || !strcmp(cmd, "help")) {
    m.tipo = M_AYUDA;
    return true;
  }
  return false;
}

bool parsearLinea(const char *linea, MsgPC &m) {
  m = MsgPC();
  if (!linea) return false;
  while (*linea == ' ' || *linea == '\t') linea++;
  if (!*linea) return false;
  if (*linea != '{') {
    if (parsearTexto(linea, m)) return true;
    m.tipo = M_INVALIDO;
    return false;
  }
  JsonDocument doc;
  if (deserializeJson(doc, linea)) {
    m.tipo = M_INVALIDO;
    return false;
  }
  const char *t = doc["t"] | "";
  if (!strcmp(t, "estado")) {
    m.tipo = M_ESTADO;
    m.nivel = limitar100(doc["nivel"] | 0L);
    const char *e = doc["estado"] | "";
    if (!nivelDesdeTexto(e, m.estado)) m.estado = nivelDesdeNumero(m.nivel);
    m.perclos = doc["perclos"] | 0.0f;
    m.bostezos = doc["bostezos"] | 0;
    m.sesionSeg = doc["sesion"] | -1L;
    return true;
  }
  if (!strcmp(t, "rostro")) {
    m.tipo = M_ROSTRO;
    m.rostro = doc["presente"] | true;
    return true;
  }
  if (!strcmp(t, "config")) {
    m.tipo = M_CONFIG;
    m.calibrado = doc["calibrado"] | false;
    return true;
  }
  if (!strcmp(t, "latido")) {
    m.tipo = M_LATIDO;
    return true;
  }
  if (!strcmp(t, "voz")) {
    m.tipo = M_VOZ;
    m.cmd = comandoDesdeTexto(doc["cmd"] | "");
    m.conf = doc["conf"] | 1.0f;
    return true;
  }
  if (!strcmp(t, "fuente")) {
    m.tipo = M_FUENTE;
    m.fuentePC = doc["pc"] | false;
    return true;
  }
  m.tipo = M_INVALIDO;
  return false;
}

// ---------- Salida ----------
int msgHola(char *b, size_t n, bool sim) {
  return snprintf(b, n, "{\"t\":\"hola\",\"fw\":\"%s\",\"sim\":%d}", "0.1", sim ? 1 : 0);
}
int msgLatido(char *b, size_t n, uint32_t up, uint8_t vol, bool sil, bool pausa) {
  return snprintf(b, n, "{\"t\":\"latido\",\"up\":%lu,\"vol\":%u,\"silencio\":%d,\"pausa\":%d}", (unsigned long)up,
                  (unsigned)vol, sil ? 1 : 0, pausa ? 1 : 0);
}
int msgBoton(char *b, size_t n, Gesto g) {
  return snprintf(b, n, "{\"t\":\"boton\",\"id\":\"%s\",\"gesto\":\"%s\"}", gestoBoton(g), gestoNombre(g));
}
int msgComando(char *b, size_t n, Comando c, float conf) {
  int pc = (int)(conf * 100.0f + 0.5f);
  if (pc < 0) pc = 0;
  if (pc > 100) pc = 100;
  return snprintf(b, n, "{\"t\":\"comando\",\"cmd\":\"%s\",\"conf\":%d.%02d}", comandoId(c), pc / 100, pc % 100);
}
int msgPausa(char *b, size_t n, uint16_t seg) { return snprintf(b, n, "{\"t\":\"pausa\",\"seg\":%u}", (unsigned)seg); }
int msgCalibrar(char *b, size_t n, uint16_t seg) {
  return snprintf(b, n, "{\"t\":\"calibrar\",\"seg\":%u}", (unsigned)seg);
}
