// DESOFÍ · Detector de gestos (ver gestos.h)
#include "gestos.h"

#include <string.h>

static const uint8_t MASCARA_COMBO =
    (1 << B_HABLAR) | (1 << B_SILENCIAR) | (1 << B_VOLMENOS) | (1 << B_VOLMAS);

static uint8_t contarBits(uint8_t m) {
  uint8_t c = 0;
  while (m) {
    c += m & 1;
    m >>= 1;
  }
  return c;
}

const char *gestoBoton(Gesto g) {
  switch (g) {
    case G_HABLAR_INICIO: case G_HABLAR_FIN: case G_HABLAR_CANCELA: case G_HABLAR_CLIC: case G_HABLAR_DOBLE:
      return "hablar";
    case G_SILENCIAR_CLIC: case G_SILENCIAR_AVISO: case G_SILENCIAR_DORMIR: case G_REINICIAR:
      return "silenciar";
    case G_VOLMAS: return "vol+";
    case G_VOLMENOS: case G_FABRICA: return "vol-";
    case G_TOQUE: case G_TOQUE_LARGO: return "toque";
    case G_COMBO_WIFI: case G_COMBO_DEMO: case G_COMBO_CALIBRAR: return "combo";
    default: return "";
  }
}

const char *gestoNombre(Gesto g) {
  switch (g) {
    case G_HABLAR_INICIO: return "mantener";
    case G_HABLAR_FIN: return "soltar";
    case G_HABLAR_CANCELA: return "cancela";
    case G_HABLAR_CLIC: return "clic";
    case G_HABLAR_DOBLE: return "doble";
    case G_SILENCIAR_CLIC: return "clic";
    case G_SILENCIAR_AVISO: return "aviso_dormir";
    case G_SILENCIAR_DORMIR: return "dormir";
    case G_REINICIAR: return "reiniciar";
    case G_VOLMAS: case G_VOLMENOS: return "clic";
    case G_TOQUE: return "toque";
    case G_TOQUE_LARGO: return "mantener";
    case G_COMBO_WIFI: return "wifi";
    case G_COMBO_DEMO: return "demo";
    case G_COMBO_CALIBRAR: return "calibrar";
    case G_FABRICA: return "fabrica";
    default: return "";
  }
}

void Gestos::begin(uint32_t t, uint8_t m) {
  memset(b_, 0, sizeof(b_));
  ini_ = n_ = 0;
  comboActivo_ = comboDisparado_ = false;
  comboMascara_ = 0;
  for (uint8_t i = 0; i < B_N; i++) {
    bool p = (m >> i) & 1;
    b_[i].crudo = b_[i].estable = p;
    b_[i].tCambio = t;
    b_[i].tAbajo = t;
    // Un botón que ya estaba presionado al encender no genera clics al soltarse
    b_[i].suprimido = p;
  }
  fabricaPend_ = (m >> B_VOLMENOS) & 1;
  tFabrica_ = t;
}

uint8_t Gestos::presionados() const {
  uint8_t m = 0;
  for (uint8_t i = 0; i < B_N; i++)
    if (b_[i].estable) m |= (1 << i);
  return m;
}

void Gestos::push(Gesto g, uint32_t t) {
  if (n_ >= sizeof(cola_) / sizeof(cola_[0])) return;  // cola llena: se descarta
  cola_[(ini_ + n_) % (sizeof(cola_) / sizeof(cola_[0]))] = {g, t};
  n_++;
}

bool Gestos::siguiente(EventoGesto &e) {
  if (!n_) return false;
  e = cola_[ini_];
  ini_ = (ini_ + 1) % (sizeof(cola_) / sizeof(cola_[0]));
  n_--;
  return true;
}

void Gestos::actualizar(uint32_t t, uint8_t m) {
  // 1) Antirrebote: el cambio cuenta cuando se sostiene REBOTE ms
  for (uint8_t i = 0; i < B_N; i++) {
    Est &e = b_[i];
    bool p = (m >> i) & 1;
    if (p != e.crudo) {
      e.crudo = p;
      e.tCambio = t;
    }
    if (e.crudo != e.estable && (uint32_t)(t - e.tCambio) >= REBOTE) {
      e.estable = e.crudo;
      if (e.estable) alPresionar(i, t);
      else alSoltar(i, t);
    }
  }
  // 2) Combinaciones de dos botones (antes de los gestos individuales)
  revisarCombos(t);
  // 3) Gestos de mantener
  for (uint8_t i = 0; i < B_N; i++)
    if (b_[i].estable) mientrasPresionado(i, t);
  // 4) Un clic de HABLAR se confirma cuando pasa la ventana del doble clic
  Est &h = b_[B_HABLAR];
  if (h.clics == 1 && !h.estable && (uint32_t)(t - h.tArriba) >= DOBLE) {
    h.clics = 0;
    push(G_HABLAR_CLIC, t);
  }
  // 5) Valores de fábrica: VOL− presionado desde el encendido durante 3 s
  if (fabricaPend_) {
    if (!b_[B_VOLMENOS].estable) {
      fabricaPend_ = false;
    } else if ((uint32_t)(t - tFabrica_) >= FABRICA) {
      fabricaPend_ = false;
      push(G_FABRICA, t);
    }
  }
}

void Gestos::alPresionar(uint8_t i, uint32_t t) {
  Est &e = b_[i];
  e.tAbajo = t;
  e.tRep = t;
  e.pasos = 0;
  e.largo = e.aviso = e.reinicio = false;
  e.suprimido = false;
  if (i == B_HABLAR) e.segundo = (e.clics == 1 && (uint32_t)(t - e.tArriba) < DOBLE);
}

void Gestos::alSoltar(uint8_t i, uint32_t t) {
  Est &e = b_[i];
  uint32_t dur = t - e.tAbajo;
  if (e.suprimido) {  // fue parte de una combinación o ya estaba presionado al encender
    e.suprimido = false;
    e.clics = 0;
    e.segundo = false;
    return;
  }
  switch (i) {
    case B_HABLAR:
      if (e.largo) {
        push(G_HABLAR_FIN, t);
      } else if (e.segundo) {
        e.clics = 0;
        e.segundo = false;
        push(G_HABLAR_DOBLE, t);
      } else {
        e.clics = 1;
        e.tArriba = t;
      }
      break;
    case B_SILENCIAR:
      if (e.reinicio) break;
      push(dur >= DORMIR ? G_SILENCIAR_DORMIR : G_SILENCIAR_CLIC, t);
      break;
    case B_VOLMAS:
    case B_VOLMENOS:
      if (e.pasos == 0) push(i == B_VOLMAS ? G_VOLMAS : G_VOLMENOS, t);
      break;
    case B_TOQUE:
      if (e.pasos == 0) push(G_TOQUE, t);
      break;
  }
}

void Gestos::mientrasPresionado(uint8_t i, uint32_t t) {
  Est &e = b_[i];
  if (e.suprimido) return;
  uint32_t dur = t - e.tAbajo;
  switch (i) {
    case B_HABLAR:
      if (!e.largo && dur >= LARGO) {
        if (e.segundo) {  // clic + mantener: el primer clic cuenta solo
          push(G_HABLAR_CLIC, t);
          e.segundo = false;
        }
        e.clics = 0;
        e.largo = true;
        push(G_HABLAR_INICIO, t);
      }
      break;
    case B_SILENCIAR:
      if (!e.aviso && dur >= DORMIR) {
        e.aviso = true;
        push(G_SILENCIAR_AVISO, t);
      }
      if (!e.reinicio && dur >= REINICIO) {
        e.reinicio = true;
        push(G_REINICIAR, t);
      }
      break;
    case B_VOLMAS:
    case B_VOLMENOS:
      if (dur >= LARGO && (uint32_t)(t - e.tRep) >= REPITE) {
        e.tRep = t;
        if (e.pasos < 255) e.pasos++;
        push(i == B_VOLMAS ? G_VOLMAS : G_VOLMENOS, t);
      }
      break;
    case B_TOQUE:
      if (dur >= (uint32_t)TOQUE_LARGO * (e.pasos + 1)) {
        if (e.pasos < 255) e.pasos++;
        push(G_TOQUE_LARGO, t);
      }
      break;
  }
}

void Gestos::revisarCombos(uint32_t t) {
  uint8_t m = presionados() & MASCARA_COMBO;
  if (contarBits(m) < 2) {
    comboActivo_ = comboDisparado_ = false;
    comboMascara_ = 0;
    return;
  }
  if (!comboActivo_ || m != comboMascara_) {
    comboActivo_ = true;
    comboDisparado_ = false;
    comboMascara_ = m;
    tCombo_ = t;
    for (uint8_t i = 0; i < B_N; i++) {
      if (!((m >> i) & 1)) continue;
      Est &e = b_[i];
      if (!e.suprimido) {
        if (i == B_HABLAR && e.largo) push(G_HABLAR_CANCELA, t);
        e.suprimido = true;
      }
      if (i == B_HABLAR) {
        e.clics = 0;
        e.segundo = false;
      }
    }
  }
  if (!comboDisparado_ && (uint32_t)(t - tCombo_) >= COMBO) {
    comboDisparado_ = true;
    Gesto g = G_NINGUNO;
    if (m == ((1 << B_VOLMAS) | (1 << B_VOLMENOS))) g = G_COMBO_WIFI;
    else if (m == ((1 << B_HABLAR) | (1 << B_VOLMAS))) g = G_COMBO_DEMO;
    else if (m == ((1 << B_HABLAR) | (1 << B_SILENCIAR))) g = G_COMBO_CALIBRAR;
    if (g != G_NINGUNO) push(g, t);
  }
}
