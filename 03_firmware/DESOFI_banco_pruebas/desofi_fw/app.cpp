// DESOFÍ · Lógica del dispositivo (ver app.h)
#include "app.h"

#include <stdio.h>
#include <string.h>

static inline bool yaPaso(uint32_t t, uint32_t limite) { return (int32_t)(t - limite) >= 0; }

static void copiar(char *dst, size_t n, const char *src) {
  if (!n) return;
  strncpy(dst, src ? src : "", n - 1);
  dst[n - 1] = 0;
}

static const uint8_t BRILLOS[3] = {38, 102, 178};  // 15 %, 40 %, 70 % de 255

const char *exprNombre(Expr e) {
  static const char *N[E_TOTAL] = {"arranque", "normal", "cansado", "alerta", "critico", "escuchando", "pensando",
                                   "pausa", "dormido", "buscando", "sin_conexion", "feliz", "confundido", "calibrando"};
  return e < E_TOTAL ? N[e] : "?";
}

const char *sonidoNombre(Sonido s) {
  static const char *N[S_TOTAL] = {"ninguno", "bip", "escucha", "entendi", "no_entendi", "aviso", "alerta",
                                   "critico", "pausa_inicio", "pausa_fin", "arranque", "dormir", "despertar"};
  return s < S_TOTAL ? N[s] : "?";
}

const char *fraseNombre(Frase f) {
  static const char *N[F_TOTAL] = {"ninguna", "hola", "cansado", "descansa", "entendido", "no_entendi", "pausa", "regreso"};
  return f < F_TOTAL ? N[f] : "?";
}

struct PasoDemo {
  Expr e;
  NivelPC n;
  uint8_t nivel;
  const char *txt;
  Sonido s;
  Frase f;  // 3 dic: la demo también habla (tono + frase caben en los 4 s de cada paso)
};
static const PasoDemo DEMO[] = {
    {E_NORMAL, N_MONITOREO, 12, "Monitoreo", S_NINGUNO, F_NINGUNA},
    {E_CANSADO, N_PRECAUCION, 45, "Precaución", S_AVISO, F_CANSADO},
    {E_ALERTA, N_ALERTA, 70, "Alerta", S_ALERTA, F_NINGUNA},
    {E_CRITICO, N_CRITICO, 92, "¡Descansa ya!", S_CRITICO, F_DESCANSA},
    {E_BUSCANDO, N_MONITOREO, 0, "¿Dónde estás?", S_NINGUNO, F_NINGUNA},
    {E_ESCUCHANDO, N_MONITOREO, 0, "Te escucho", S_ESCUCHA, F_NINGUNA},
    {E_PENSANDO, N_MONITOREO, 0, "Pensando", S_NINGUNO, F_NINGUNA},
    {E_PAUSA, N_MONITOREO, 0, "Pausa 4:59", S_PAUSA_INICIO, F_PAUSA},
    {E_FELIZ, N_MONITOREO, 0, "¡Bien hecho!", S_PAUSA_FIN, F_REGRESO},
    {E_CONFUNDIDO, N_MONITOREO, 0, "No te entendí", S_NO_ENTENDI, F_NO_ENTENDI},
    {E_CALIBRANDO, N_MONITOREO, 0, "Calibrando", S_BIP, F_NINGUNA},
    {E_SIN_CONEXION, N_MONITOREO, 0, "Esperando\na la PC", S_NINGUNO, F_NINGUNA},
};
static const uint8_t N_DEMO = sizeof(DEMO) / sizeof(DEMO[0]);

// ---------------------------------------------------------------------------
void App::begin(uint32_t ahora, const Ajustes &a, bool sim) {
  *this = App();
  aj_ = a;
  if (aj_.volumen > 10) aj_.volumen = 10;
  if (aj_.brilloIdx > 2) aj_.brilloIdx = 1;
  sim_ = sim;
  t_ = tInicio_ = ahora;
  char b[80];
  msgHola(b, sizeof(b), sim);
  linea(b);
  sonar(S_ARRANQUE);
  hablar(F_HOLA);
  componer();
}

uint8_t App::volumenEfectivo() const {
  uint8_t vmax = fuentePC_ ? VOL_MAX_PC : 10;
  return aj_.volumen > vmax ? vmax : aj_.volumen;
}

bool App::conectado(uint32_t ahora) const {
  if (!pcVisto_) return false;
  if (manual_) return true;  // atajos de texto: no se exige latido
  return !yaPaso(ahora, tUltRx_ + T_SIN_LATIDO + 1);
}

bool App::silenciadoPorSnooze() const { return !yaPaso(t_, snoozeHasta_); }

// ---------- Colas ----------
void App::sonar(Sonido s, bool forzar) {
  if (s == S_NINGUNO) return;
  if (!forzar && (silencio_ || dormido_)) return;
  if (nSon_ < 8) sonidos_[nSon_++] = s;
}

// Frases: mismas reglas que los tonos (nada en silencio ni dormido). Se recuerda la última para «repite».
void App::hablar(Frase f) {
  if (f == F_NINGUNA || f >= F_TOTAL) return;
  if (silencio_ || dormido_) return;
  ultVoz_ = f;
  if (nFra_ < 4) frases_[nFra_++] = f;
}

bool App::sacarFrase(Frase &f) {
  if (!nFra_) return false;
  f = frases_[0];
  memmove(frases_, frases_ + 1, (nFra_ - 1) * sizeof(Frase));
  nFra_--;
  return true;
}

bool App::sacarSonido(Sonido &s) {
  if (!nSon_) return false;
  s = sonidos_[0];
  memmove(sonidos_, sonidos_ + 1, (nSon_ - 1) * sizeof(Sonido));
  nSon_--;
  return true;
}

void App::linea(const char *s) {
  if (nLin_ >= 8) {  // cola llena: se pierde la más vieja
    iniLin_ = (iniLin_ + 1) % 8;
    nLin_--;
  }
  copiar(lineas_[(iniLin_ + nLin_) % 8], sizeof(lineas_[0]), s);
  nLin_++;
}

bool App::sacarLinea(char *buf, size_t n) {
  if (!nLin_) return false;
  copiar(buf, n, lineas_[iniLin_]);
  iniLin_ = (iniLin_ + 1) % 8;
  nLin_--;
  return true;
}

void App::accion(Accion a) {
  if (nAcc_ < 8) acciones_[nAcc_++] = a;
}

bool App::sacarAccion(Accion &a) {
  if (!nAcc_) return false;
  a = acciones_[0];
  memmove(acciones_, acciones_ + 1, (nAcc_ - 1) * sizeof(Accion));
  nAcc_--;
  return true;
}

void App::decir(const char *txt, Sonido s, Expr e, uint32_t dur) {
  copiar(msg_, sizeof(msg_), txt);
  copiar(frase_, sizeof(frase_), txt);
  msgExpr_ = e;
  msgHasta_ = t_ + dur;
  sonar(s);
}

// ---------- Entradas ----------
void App::gesto(const EventoGesto &e) {
  t_ = e.t;
  char b[96];
  msgBoton(b, sizeof(b), e.g);
  linea(b);

  if (dormido_) {  // cualquier botón despierta; el gesto no hace nada más
    if (e.g == G_REINICIAR) {
      accion(A_REINICIAR);
      return;
    }
    if (e.g == G_SILENCIAR_DORMIR && !yaPaso(t_, tDespierto_ + 4000)) return;
    dormido_ = false;
    tDespierto_ = t_;
    sonar(S_DESPERTAR);
    decir("Hola de nuevo", S_NINGUNO, E_FELIZ, 1500);
    componer();
    return;
  }

  switch (e.g) {
    case G_HABLAR_INICIO:
      if (demo_) break;
      escuchando_ = true;
      pensando_ = false;
      sonar(S_ESCUCHA);
      accion(A_ESCUCHAR_INICIO);
      break;
    case G_HABLAR_FIN:
      if (!escuchando_) break;
      escuchando_ = false;
      pensando_ = true;
      tPensarFin_ = t_ + tPensarMs_;
      accion(A_ESCUCHAR_FIN);
      break;
    case G_HABLAR_CANCELA:
      escuchando_ = pensando_ = false;
      accion(A_ESCUCHAR_CANCELA);
      break;
    case G_HABLAR_CLIC:
      if (demo_) {
        demo_ = false;
        decir("Fin de la demo", S_BIP);
      } else if (propuesta_) {
        iniciarPausa();
      } else {
        decirEstado();
      }
      break;
    case G_HABLAR_DOBLE:
      if (pausa_) cancelarPausa();
      else iniciarPausa();
      break;
    case G_SILENCIAR_CLIC:
      silencio_ = !silencio_;
      if (silencio_) decir("Silencio", S_NINGUNO);
      else {
        decir("Sonido activado", S_NINGUNO);
        sonar(S_BIP, true);
      }
      break;
    case G_SILENCIAR_AVISO:
      avisoDormir_ = true;
      break;
    case G_SILENCIAR_DORMIR:
      avisoDormir_ = false;
      dormir();
      break;
    case G_REINICIAR:
      avisoDormir_ = false;
      decir("Reiniciando…", S_BIP);
      accion(A_REINICIAR);
      break;
    case G_VOLMAS: cambiarVolumen(+1); break;
    case G_VOLMENOS: cambiarVolumen(-1); break;
    case G_TOQUE:
      aj_.haloOn = !aj_.haloOn;
      programarGuardado();
      break;
    case G_TOQUE_LARGO:
      if (!aj_.haloOn) aj_.haloOn = true;
      else aj_.brilloIdx = (aj_.brilloIdx + 1) % 3;
      {
        static const char *T[3] = {"Brillo 15 %", "Brillo 40 %", "Brillo 70 %"};
        decir(fuentePC_ ? "Brillo limitado\n(USB de la PC)" : T[aj_.brilloIdx], S_NINGUNO);
      }
      programarGuardado();
      break;
    case G_COMBO_WIFI:
      wifi_ = true;
      tWifiFin_ = t_ + T_WIFI;
      decir("Red Wi-Fi\nDESOFI", S_BIP, E_TOTAL, 4000);
      accion(A_WIFI);
      break;
    case G_COMBO_DEMO:
      demo_ = !demo_;
      tDemo_ = t_;
      demoIdx_ = 0;
      escuchando_ = pensando_ = false;
      if (demo_) {
        sonar(DEMO[0].s);
        hablar(DEMO[0].f);
      }
      else decir("Fin de la demo", S_BIP);
      break;
    case G_COMBO_CALIBRAR:
      iniciarCalibracion();
      break;
    case G_FABRICA:
      aj_ = Ajustes();
      silencio_ = false;
      decir("Valores\nde fábrica", S_BIP, E_FELIZ, 3000);
      accion(A_GUARDAR);
      guardarPend_ = false;
      break;
    default:
      break;
  }
  componer();
}

void App::mensaje(const MsgPC &m, uint32_t ahora) {
  t_ = ahora;
  if (m.tipo == M_NINGUNO || m.tipo == M_INVALIDO || m.tipo == M_AYUDA) return;
  pcVisto_ = true;
  manual_ = m.manual;
  tUltRx_ = ahora;
  switch (m.tipo) {
    case M_ESTADO:
      nivel_ = m.nivel;
      if (m.sesionSeg >= 0) {
        sesionSeg_ = m.sesionSeg;
        tSesionRx_ = ahora;
      }
      rostro_ = true;
      procesarNivel(m.estado);
      break;
    case M_ROSTRO:
      rostro_ = m.rostro;
      break;
    case M_CONFIG:
      if (m.calibrado && calibrando_) {
        calRecibida_ = true;
        terminarCalibracion();
      }
      break;
    case M_VOZ:
      voz(m.cmd, m.conf, ahora);
      break;
    case M_FUENTE:
      fuente(m.fuentePC);
      break;
    default:
      break;
  }
  componer();
}

void App::fuente(bool desdePC) { fuentePC_ = desdePC; }

void App::procesarNivel(NivelPC nuevo) {
  NivelPC previo = est_;
  est_ = nuevo;
  if (pausa_ || dormido_ || demo_ || calibrando_) return;
  if (nuevo == N_MONITOREO) {
    propuesta_ = false;
    return;
  }
  if (nuevo > previo && !silenciadoPorSnooze()) {
    propuesta_ = true;
    tProp_ = t_;
    sonar(nuevo == N_PRECAUCION ? S_AVISO : (nuevo == N_ALERTA ? S_ALERTA : S_CRITICO));
    hablar(nuevo == N_CRITICO ? F_DESCANSA : F_CANSADO);
    if (nuevo == N_CRITICO) tUltCritico_ = t_;
  }
}

void App::vozAtendidaPC(uint32_t ahora) {
  t_ = ahora;
  if (dormido_) return;
  escuchando_ = pensando_ = false;
  linea("# voz: la contesta la PC");
  decir("", S_NINGUNO, E_FELIZ, 1200);
}

void App::voz(Comando c, float conf, uint32_t ahora) {
  t_ = ahora;
  if (dormido_) return;
  if (conf < 0.6f && c != C_SILENCIO) c = C_DESCONOCIDO;
  escuchando_ = pensando_ = false;
  char b[96];
  msgComando(b, sizeof(b), c, conf);
  linea(b);
  switch (c) {
    case C_SI:
      if (propuesta_) iniciarPausa();
      else {
        decir("Entendí: «sí»", S_ENTENDI, E_FELIZ);
        hablar(F_ENTENDIDO);
      }
      break;
    case C_NO:
      if (propuesta_) {
        propuesta_ = false;
        decir("Está bien,\nsigo atento", S_ENTENDI);
      } else {
        decir("Entendí: «no»", S_ENTENDI);
      }
      hablar(F_ENTENDIDO);
      break;
    case C_PAUSA: iniciarPausa(); break;
    case C_CANCELA:
      if (pausa_) cancelarPausa();
      else if (propuesta_) {
        propuesta_ = false;
        decir("Está bien,\nsigo atento", S_ENTENDI);
      } else {
        decir("Nada que\ncancelar", S_ENTENDI);
      }
      hablar(F_ENTENDIDO);
      break;
    case C_ESTOY_BIEN:
      snoozeHasta_ = t_ + T_SNOOZE;
      propuesta_ = false;
      decir("Avisos en pausa\n10 min", S_ENTENDI, E_FELIZ);
      hablar(F_ENTENDIDO);
      break;
    case C_CUANTO:
      decirEstado();
      hablar(F_ENTENDIDO);
      break;
    case C_REPITE:
      if (frase_[0]) {
        char tmp[48];
        copiar(tmp, sizeof(tmp), frase_);
        decir(tmp, S_ENTENDI);
      } else {
        decir("Nada que\nrepetir", S_ENTENDI);
      }
      hablar(ultVoz_ != F_NINGUNA ? ultVoz_ : F_ENTENDIDO);
      break;
    case C_SUBE:
      cambiarVolumen(+1);
      if (aj_.haloOn) cambiarBrillo(+1);
      break;
    case C_BAJA:
      cambiarVolumen(-1);
      if (aj_.haloOn) cambiarBrillo(-1);
      break;
    case C_AYUDA:
      decir("Di: pausa, luz,\nsube o baja", S_ENTENDI, E_TOTAL, 4000);
      hablar(F_ENTENDIDO);
      break;
    case C_LUZ:
      aj_.haloOn = !aj_.haloOn;
      programarGuardado();
      decir(aj_.haloOn ? "Luz encendida" : "Luz apagada", S_ENTENDI, E_FELIZ);
      hablar(F_ENTENDIDO);
      break;
    case C_SILENCIO:
      decir("No escuché nada", S_NO_ENTENDI, E_CONFUNDIDO);
      hablar(F_NO_ENTENDI);
      break;
    default:
      decir("No te entendí", S_NO_ENTENDI, E_CONFUNDIDO);
      hablar(F_NO_ENTENDI);
      break;
  }
  componer();
}

// ---------- Acciones internas ----------
void App::decirEstado() {
  uint32_t seg;
  if (sesionSeg_ >= 0) seg = (uint32_t)sesionSeg_ + (t_ - tSesionRx_) / 1000;
  else seg = (t_ - tInicio_) / 1000;
  char b[48];
  if (pcVisto_) snprintf(b, sizeof(b), "Llevas %lu min\nFatiga %u %%", (unsigned long)(seg / 60), (unsigned)nivel_);
  else snprintf(b, sizeof(b), "Llevas %lu min\nsin PC", (unsigned long)(seg / 60));
  decir(b, S_ENTENDI, E_TOTAL, 3500);
}

void App::iniciarPausa() {
  if (pausa_) return;
  pausa_ = true;
  propuesta_ = false;
  escuchando_ = pensando_ = false;
  tPausaFin_ = t_ + T_PAUSA;
  copiar(frase_, sizeof(frase_), "Pausa de 5 minutos");
  msgHasta_ = t_;  // borra el mensaje anterior
  sonar(S_PAUSA_INICIO);
  hablar(F_PAUSA);
  char b[48];
  msgPausa(b, sizeof(b), T_PAUSA / 1000);
  linea(b);
}

void App::cancelarPausa() {
  if (!pausa_) return;
  pausa_ = false;
  char b[48];
  msgPausa(b, sizeof(b), 0);
  linea(b);
  decir("Pausa cancelada", S_BIP);
}

void App::terminarPausa() {
  pausa_ = false;
  char b[48];
  msgPausa(b, sizeof(b), 0);
  linea(b);
  snoozeHasta_ = t_ + T_GRACIA;  // la PC necesita unos segundos para recalcular la fatiga
  propuesta_ = false;
  decir("¡Bien!\nDe vuelta", S_PAUSA_FIN, E_FELIZ, 3000);
  hablar(F_REGRESO);
}

void App::dormir() {
  sonar(S_DORMIR);
  dormido_ = true;
  pausa_ = propuesta_ = demo_ = calibrando_ = escuchando_ = pensando_ = false;
  msgHasta_ = t_;
}

void App::cambiarVolumen(int d) {
  int vmax = fuentePC_ ? VOL_MAX_PC : 10;
  int v = (int)volumenEfectivo() + d;
  if (v < 0) v = 0;
  if (v > vmax) v = vmax;
  aj_.volumen = (uint8_t)v;
  if (silencio_ && d > 0) silencio_ = false;  // subir el volumen quita el silencio
  volHasta_ = t_ + T_VOL;
  sonar(S_BIP);
  programarGuardado();
}

void App::cambiarBrillo(int d) {
  int b = (int)aj_.brilloIdx + d;
  if (b < 0) b = 0;
  if (b > 2) b = 2;
  aj_.brilloIdx = (uint8_t)b;
  programarGuardado();
}

void App::programarGuardado() {
  guardarPend_ = true;
  guardarEn_ = t_ + T_GUARDAR;  // se guarda 3 s después del último cambio (cuida la flash)
}

void App::iniciarCalibracion() {
  if (calibrando_) return;
  calibrando_ = true;
  calRecibida_ = false;
  demo_ = false;
  tCalFin_ = t_ + T_CALIBRA;
  char b[48];
  msgCalibrar(b, sizeof(b), T_CALIBRA / 1000);
  linea(b);
  sonar(S_BIP);
}

void App::terminarCalibracion() {
  calibrando_ = false;
  if (calRecibida_) decir("Calibración\nlista", S_PAUSA_FIN, E_FELIZ, 3000);
  else if (conectado(t_)) decir("Calibración\nterminada", S_BIP, E_FELIZ, 3000);
  else decir("Sin PC:\nno se calibró", S_NO_ENTENDI, E_CONFUNDIDO, 3000);
}

// ---------- Tiempo ----------
void App::tick(uint32_t ahora) {
  t_ = ahora;
  if (pausa_ && yaPaso(t_, tPausaFin_)) terminarPausa();
  if (propuesta_ && yaPaso(t_, tProp_ + T_PROPUESTA)) propuesta_ = false;
  if (pensando_ && yaPaso(t_, tPensarFin_)) {
    pensando_ = false;
    decir(sim_ ? "En serie escribe\nvoz pausa" : "No te entendí", S_NO_ENTENDI, E_CONFUNDIDO, sim_ ? 4000 : T_MSG);
    hablar(F_NO_ENTENDI);
  }
  if (calibrando_ && yaPaso(t_, tCalFin_)) terminarCalibracion();
  if (wifi_ && yaPaso(t_, tWifiFin_)) wifi_ = false;
  if (guardarPend_ && yaPaso(t_, guardarEn_)) {
    guardarPend_ = false;
    accion(A_GUARDAR);
  }
  // Crítico: repetir el aviso cada 20 s mientras no haya pausa
  if (!pausa_ && !dormido_ && !demo_ && est_ == N_CRITICO && conectado(t_) && !silenciadoPorSnooze() &&
      yaPaso(t_, tUltCritico_ + T_REPITE_CRITICO)) {
    tUltCritico_ = t_;
    propuesta_ = true;
    tProp_ = t_;
    sonar(S_CRITICO);
    hablar(F_DESCANSA);
  }
  // Demo: cambia de estado cada 4 s
  if (demo_) {
    uint8_t idx = (uint8_t)(((t_ - tDemo_) / T_DEMO_PASO) % N_DEMO);
    if (idx != demoIdx_) {
      demoIdx_ = idx;
      sonar(DEMO[idx].s);
      hablar(DEMO[idx].f);
    }
  }
  // Latido hacia la PC
  if (pcVisto_ && !manual_ && yaPaso(t_, tLatidoOut_ + T_LATIDO_OUT)) {
    tLatidoOut_ = t_;
    char b[96];
    msgLatido(b, sizeof(b), (t_ - tInicio_) / 1000, volumenEfectivo(), silencio_, pausa_);
    linea(b);
  }
  componer();
}

// ---------- Vista ----------
void App::haloPara(Expr e, HaloVista &h) const {
  h = HaloVista();
  switch (e) {
    case E_ARRANQUE: h.modo = H_GIRA; h.r = 255; h.g = 147; h.b = 41; h.periodo = 1200; break;
    case E_CANSADO: h.modo = H_RESPIRA; h.r = 255; h.g = 110; h.b = 0; h.periodo = 4000; break;
    case E_ALERTA: h.modo = H_PULSO; h.r = 255; h.g = 50; h.b = 0; h.periodo = 1200; break;
    case E_CRITICO: h.modo = H_PULSO; h.r = 255; h.g = 0; h.b = 0; h.periodo = 600; break;
    case E_ESCUCHANDO: h.modo = H_GIRA; h.r = 40; h.g = 110; h.b = 255; h.periodo = 900; break;
    case E_PENSANDO: h.modo = H_RESPIRA; h.r = 40; h.g = 110; h.b = 255; h.periodo = 1200; break;
    case E_PAUSA: h.modo = H_RESPIRA; h.r = 30; h.g = 255; h.b = 80; h.periodo = 4000; break;
    case E_CALIBRANDO: h.modo = H_GIRA; h.r = 0; h.g = 200; h.b = 255; h.periodo = 1500; break;
    case E_DORMIDO: h.modo = H_APAGADO; break;
    default: h.modo = H_FIJO; h.r = 255; h.g = 147; h.b = 41; h.periodo = 0; break;  // blanco cálido
  }
  uint8_t br = BRILLOS[aj_.brilloIdx > 2 ? 1 : aj_.brilloIdx];
  if (fuentePC_ && br > BRILLO_MAX_PC) br = BRILLO_MAX_PC;
  h.brillo = br;
  if (!aj_.haloOn) {
    // Luz apagada: solo se ve en alertas y mientras escucha, al mínimo
    if (e == E_ALERTA || e == E_CRITICO || e == E_ESCUCHANDO || e == E_PENSANDO) h.brillo = BRILLOS[0];
    else h.modo = H_APAGADO;
  }
  if (h.modo == H_APAGADO) h.brillo = 0;
}

static Expr exprDeNivel(NivelPC n) {
  switch (n) {
    case N_PRECAUCION: return E_CANSADO;
    case N_ALERTA: return E_ALERTA;
    case N_CRITICO: return E_CRITICO;
    default: return E_NORMAL;
  }
}

void App::componer() {
  Vista v;
  v.estadoPC = est_;
  v.nivel = nivel_;
  v.volumen = volumenEfectivo();
  v.volMax = fuentePC_ ? VOL_MAX_PC : 10;
  v.mostrarVol = !yaPaso(t_, volHasta_);
  v.silencio = silencio_;
  v.wifi = wifi_;
  v.demo = demo_;
  v.brilloPantalla = fuentePC_ ? 160 : 255;
  bool hayMsg = !yaPaso(t_, msgHasta_) && msg_[0];

  if (dormido_) {
    v.expr = E_DORMIDO;
    v.pantalla = false;
    v.brilloPantalla = 0;
    haloPara(E_DORMIDO, v.halo);
    v_ = v;
    return;
  }

  if (!yaPaso(t_, tInicio_ + T_ARRANQUE)) {
    v.expr = E_ARRANQUE;
    copiar(v.inf, sizeof(v.inf), "DESOFÍ");
  } else if (demo_) {
    uint32_t dt = t_ - tDemo_;
    uint8_t idx = (uint8_t)((dt / T_DEMO_PASO) % N_DEMO);
    const PasoDemo &p = DEMO[idx];
    v.expr = p.e;
    v.estadoPC = p.n;
    v.nivel = p.nivel;
    copiar(v.inf, sizeof(v.inf), p.txt);
    copiar(v.sup, sizeof(v.sup), "DEMO");
    v.progreso = (uint16_t)((dt % T_DEMO_PASO) * 1000 / T_DEMO_PASO);
    if (p.e == E_PAUSA) v.restanteSeg = 299;
  } else if (calibrando_) {
    v.expr = E_CALIBRANDO;
    uint32_t falta = yaPaso(t_, tCalFin_) ? 0 : (tCalFin_ - t_);
    v.restanteSeg = (uint16_t)((falta + 999) / 1000);
    v.progreso = (uint16_t)(1000 - falta * 1000 / T_CALIBRA);
    snprintf(v.inf, sizeof(v.inf), "Mira al frente\n%u s", (unsigned)v.restanteSeg);
  } else if (escuchando_) {
    v.expr = E_ESCUCHANDO;
    copiar(v.inf, sizeof(v.inf), "Te escucho");
  } else if (pensando_) {
    v.expr = E_PENSANDO;
  } else if (hayMsg && msgExpr_ != E_TOTAL) {
    v.expr = msgExpr_;
  } else if (pausa_) {
    v.expr = E_PAUSA;
    uint32_t falta = yaPaso(t_, tPausaFin_) ? 0 : (tPausaFin_ - t_);
    v.restanteSeg = (uint16_t)((falta + 999) / 1000);
    v.progreso = (uint16_t)(1000 - falta * 1000 / T_PAUSA);
    snprintf(v.inf, sizeof(v.inf), "%u:%02u", (unsigned)(v.restanteSeg / 60), (unsigned)(v.restanteSeg % 60));
    copiar(v.sup, sizeof(v.sup), "Pausa activa");
  } else if (!conectado(t_)) {
    v.expr = E_SIN_CONEXION;
    copiar(v.inf, sizeof(v.inf), "Esperando\na la PC");
  } else if (!rostro_) {
    v.expr = E_BUSCANDO;
    copiar(v.inf, sizeof(v.inf), "¿Dónde estás?");
  } else {
    v.expr = exprDeNivel(est_);
    if (propuesta_) copiar(v.inf, sizeof(v.inf), "¿Pausa?\nPulsa HABLAR");
  }

  // Textos que se superponen
  if (hayMsg && !escuchando_ && !pensando_) copiar(v.inf, sizeof(v.inf), msg_);
  if (avisoDormir_) copiar(v.inf, sizeof(v.inf), "Suelta para\ndormir");
  if (wifi_ && !demo_) copiar(v.sup, sizeof(v.sup), sim_ ? "Wi-Fi: DESOFI-SIM" : "Wi-Fi: DESOFI");
  haloPara(v.expr, v.halo);
  v_ = v;
}
