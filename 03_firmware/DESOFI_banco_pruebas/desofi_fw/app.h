// DESOFÍ · Lógica del dispositivo (máquina de estados).
// Recibe gestos, mensajes de la PC y comandos de voz; produce una «vista»
// (qué mostrar en la cara y el halo), sonidos, líneas para la PC y acciones
// para el hardware. No depende de Arduino: se prueba en la computadora.
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "gestos.h"
#include "protocolo.h"

enum Expr : uint8_t {
  E_ARRANQUE = 0, E_NORMAL, E_CANSADO, E_ALERTA, E_CRITICO, E_ESCUCHANDO, E_PENSANDO, E_PAUSA,
  E_DORMIDO, E_BUSCANDO, E_SIN_CONEXION, E_FELIZ, E_CONFUNDIDO, E_CALIBRANDO, E_TOTAL
};

enum Sonido : uint8_t {
  S_NINGUNO = 0, S_BIP, S_ESCUCHA, S_ENTENDI, S_NO_ENTENDI, S_AVISO, S_ALERTA, S_CRITICO,
  S_PAUSA_INICIO, S_PAUSA_FIN, S_ARRANQUE, S_DORMIR, S_DESPERTAR, S_TOTAL
};

// Frases habladas (frases_voz.h: voz femenina MBROLA, 16 kHz). En el hardware suenan después del
// tono del mismo evento; sin frases_voz.h (o en Wokwi) solo se anuncian en el monitor serie.
enum Frase : uint8_t { F_NINGUNA = 0, F_HOLA, F_CANSADO, F_DESCANSA, F_ENTENDIDO, F_NO_ENTENDI, F_PAUSA, F_REGRESO, F_TOTAL };

enum HaloModo : uint8_t { H_APAGADO = 0, H_FIJO, H_RESPIRA, H_PULSO, H_GIRA };

enum Accion : uint8_t {
  A_NINGUNA = 0, A_REINICIAR, A_GUARDAR, A_WIFI, A_ESCUCHAR_INICIO, A_ESCUCHAR_FIN, A_ESCUCHAR_CANCELA
};

struct Ajustes {
  uint8_t volumen = 6;    // 0–10
  bool haloOn = true;
  uint8_t brilloIdx = 1;  // 0 = 15 %, 1 = 40 %, 2 = 70 %
};

struct HaloVista {
  HaloModo modo = H_APAGADO;
  uint8_t r = 0, g = 0, b = 0;
  uint16_t periodo = 0;  // ms
  uint8_t brillo = 0;    // 0–255, ya con el límite de la fuente
};

struct Vista {
  Expr expr = E_ARRANQUE;
  NivelPC estadoPC = N_MONITOREO;
  uint8_t nivel = 0;
  char sup[32] = {0};   // texto pequeño arriba (UTF-8)
  char inf[48] = {0};   // texto abajo (UTF-8)
  bool mostrarVol = false;
  uint8_t volumen = 0, volMax = 10;
  bool silencio = false, demo = false, wifi = false;
  bool pantalla = true;
  uint8_t brilloPantalla = 255;
  uint16_t progreso = 0;     // 0–1000 para el arco de pausa o calibración
  uint16_t restanteSeg = 0;
  HaloVista halo;
};

const char *exprNombre(Expr e);
const char *sonidoNombre(Sonido s);
const char *fraseNombre(Frase f);  // "hola", "cansado"… = nombre en FRASES[] de frases_voz.h

class App {
 public:
  static const uint32_t T_LATIDO_OUT = 2000;
  static const uint32_t T_SIN_LATIDO = 6000;
  static const uint32_t T_PAUSA = 300000;      // 5 min
  static const uint32_t T_PROPUESTA = 30000;
  static const uint32_t T_SNOOZE = 600000;     // «estoy bien»: 10 min
  static const uint32_t T_GRACIA = 60000;      // después de una pausa, 1 min sin avisos
  static const uint32_t T_REPITE_CRITICO = 20000;
  static const uint32_t T_MSG = 2500;
  static const uint32_t T_VOL = 1500;
  static const uint32_t T_PENSAR = 1500;
  static const uint32_t T_CALIBRA = 30000;
  static const uint32_t T_DEMO_PASO = 4000;
  static const uint32_t T_ARRANQUE = 2000;
  static const uint32_t T_GUARDAR = 3000;
  static const uint32_t T_WIFI = 60000;
  static const uint8_t VOL_MAX_PC = 7;
  static const uint8_t BRILLO_MAX_PC = 38;     // 15 %

  void begin(uint32_t ahora, const Ajustes &a, bool sim);
  void gesto(const EventoGesto &e);
  void mensaje(const MsgPC &m, uint32_t ahora);
  void voz(Comando c, float conf, uint32_t ahora);
  // 7 dic (2): la PC ya atendió lo que dijiste (diálogo, comando propio, asistente): sin «no te entendí»
  void vozAtendidaPC(uint32_t ahora);
  void fuente(bool desdePC);
  // 4 dic: cuánto dura «pensando» tras soltar HABLAR. Con la PC reconociendo (Google + Vosk) se
  // espera más, porque el audio viaja por USB y Google responde en 1–3 s.
  void esperaPensar(uint32_t ms) { tPensarMs_ = ms ? ms : T_PENSAR; }
  void tick(uint32_t ahora);

  const Vista &vista() const { return v_; }
  const Ajustes &ajustes() const { return aj_; }
  bool sacarSonido(Sonido &s);
  bool sacarFrase(Frase &f);
  bool sacarLinea(char *buf, size_t n);
  bool sacarAccion(Accion &a);

  // Para pruebas y depuración
  bool enPausa() const { return pausa_; }
  bool dormido() const { return dormido_; }
  bool silencio() const { return silencio_; }
  bool propuesta() const { return propuesta_; }
  bool demo() const { return demo_; }
  bool calibrando() const { return calibrando_; }
  bool escuchando() const { return escuchando_; }
  bool conectado(uint32_t ahora) const;
  uint8_t volumenEfectivo() const;
  const char *ultimaFrase() const { return frase_; }
  Frase ultimaVoz() const { return ultVoz_; }

 private:
  Vista v_;
  Ajustes aj_;
  bool sim_ = false;
  uint32_t t_ = 0, tInicio_ = 0;
  // Enlace con la PC
  bool pcVisto_ = false, manual_ = false;
  uint32_t tUltRx_ = 0, tLatidoOut_ = 0;
  uint8_t nivel_ = 0;
  NivelPC est_ = N_MONITOREO;
  bool rostro_ = true;
  int32_t sesionSeg_ = -1;
  uint32_t tSesionRx_ = 0;
  bool fuentePC_ = false;
  // Estados
  bool propuesta_ = false, pausa_ = false, silencio_ = false, dormido_ = false;
  bool demo_ = false, calibrando_ = false, calRecibida_ = false, wifi_ = false;
  bool escuchando_ = false, pensando_ = false, avisoDormir_ = false;
  uint32_t tProp_ = 0, tPausaFin_ = 0, snoozeHasta_ = 0, tUltCritico_ = 0;
  uint32_t tDemo_ = 0, tCalFin_ = 0, tWifiFin_ = 0, tPensarFin_ = 0, tDespierto_ = 0;
  uint32_t volHasta_ = 0, guardarEn_ = 0;
  uint32_t tPensarMs_ = T_PENSAR;
  uint8_t demoIdx_ = 0;
  bool guardarPend_ = false;
  // Mensaje temporal
  char msg_[48] = {0};
  Expr msgExpr_ = E_TOTAL;
  uint32_t msgHasta_ = 0;
  char frase_[48] = {0};
  // Colas
  Sonido sonidos_[8];
  uint8_t nSon_ = 0;
  Frase frases_[4];
  uint8_t nFra_ = 0;
  Frase ultVoz_ = F_NINGUNA;
  char lineas_[8][112];
  uint8_t iniLin_ = 0, nLin_ = 0;
  Accion acciones_[8];
  uint8_t nAcc_ = 0;

  void sonar(Sonido s, bool forzar = false);
  void hablar(Frase f);
  void linea(const char *s);
  void accion(Accion a);
  void decir(const char *txt, Sonido s, Expr e = E_TOTAL, uint32_t dur = T_MSG);
  void decirEstado();
  void procesarNivel(NivelPC nuevo);
  void iniciarPausa();
  void cancelarPausa();
  void terminarPausa();
  void dormir();
  void cambiarVolumen(int d);
  void cambiarBrillo(int d);
  void programarGuardado();
  void iniciarCalibracion();
  void terminarCalibracion();
  bool silenciadoPorSnooze() const;
  void componer();
  void haloPara(Expr e, HaloVista &h) const;
};
