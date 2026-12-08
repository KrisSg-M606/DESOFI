// DESOFÍ · Protocolo con la computadora: JSON, un mensaje por línea.
// Sirve igual por USB (serial) y, más adelante, por Wi-Fi (WebSocket).
//
// PC → ESP32
//   {"t":"estado","nivel":63,"estado":"alerta","perclos":0.21,"bostezos":3,"sesion":2700}
//   {"t":"rostro","presente":false}
//   {"t":"config","calibrado":true}
//   {"t":"latido"}
//   {"t":"voz","cmd":"pausa","conf":0.9}      solo pruebas: simula un comando reconocido
//   {"t":"fuente","pc":true}                   solo pruebas: simula la alimentación desde la PC
// ESP32 → PC
//   {"t":"hola","fw":"0.1","sim":1}
//   {"t":"latido","up":120,"vol":6,"silencio":0,"pausa":0}
//   {"t":"boton","id":"hablar","gesto":"doble"}
//   {"t":"comando","cmd":"pausa","conf":0.94}
//   {"t":"pausa","seg":300}                    300 = empezó · 0 = terminó o se canceló
//   {"t":"calibrar","seg":30}
//
// Atajos de texto para escribir a mano en el monitor serie (simulación):
//   n 63 · rostro 0 · voz pausa · voz estoy bien · fuente pc · latido · ayuda
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "gestos.h"

enum TipoMsg : uint8_t { M_NINGUNO = 0, M_ESTADO, M_ROSTRO, M_CONFIG, M_LATIDO, M_VOZ, M_FUENTE, M_AYUDA, M_INVALIDO };

enum NivelPC : uint8_t { N_MONITOREO = 0, N_PRECAUCION, N_ALERTA, N_CRITICO };

// 11 comandos + desconocido + silencio = las 13 clases del modelo de voz
enum Comando : uint8_t {
  C_SI = 0, C_NO, C_PAUSA, C_CANCELA, C_ESTOY_BIEN, C_CUANTO, C_REPITE, C_SUBE, C_BAJA, C_AYUDA, C_LUZ,
  C_DESCONOCIDO, C_SILENCIO, C_TOTAL
};

struct MsgPC {
  TipoMsg tipo = M_NINGUNO;
  bool manual = false;  // llegó como atajo de texto
  uint8_t nivel = 0;    // 0–100
  NivelPC estado = N_MONITOREO;
  float perclos = 0;
  uint16_t bostezos = 0;
  int32_t sesionSeg = -1;  // -1 = no vino
  bool rostro = true;
  bool calibrado = false;
  Comando cmd = C_DESCONOCIDO;
  float conf = 1.0f;
  bool fuentePC = false;
};

bool parsearLinea(const char *linea, MsgPC &m);

NivelPC nivelDesdeNumero(uint8_t nivel);  // 0–34 monitoreo · 35–59 precaución · 60–79 alerta · 80+ crítico
const char *nivelTexto(NivelPC n);
const char *comandoId(Comando c);     // "estoy_bien"
const char *comandoFrase(Comando c);  // "estoy bien"
Comando comandoDesdeTexto(const char *s);

// Mensajes de salida (devuelven la longitud escrita)
int msgHola(char *buf, size_t n, bool sim);
int msgLatido(char *buf, size_t n, uint32_t upSeg, uint8_t vol, bool silencio, bool pausa);
int msgBoton(char *buf, size_t n, Gesto g);
int msgComando(char *buf, size_t n, Comando c, float conf);
int msgPausa(char *buf, size_t n, uint16_t seg);
int msgCalibrar(char *buf, size_t n, uint16_t seg);
