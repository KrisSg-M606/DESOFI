// DESOFÍ · Sonidos (ver sonido.h)
#include "sonido.h"

#define SEQ(nombre, ...) static const Nota nombre[] = {__VA_ARGS__}
SEQ(SEQ_BIP, {1800, 60});
SEQ(SEQ_ESCUCHA, {1200, 60}, {0, 30}, {1800, 80});
SEQ(SEQ_ENTENDI, {1500, 70}, {0, 30}, {2000, 90});
SEQ(SEQ_NO_ENTENDI, {700, 120}, {0, 40}, {500, 180});
SEQ(SEQ_AVISO, {880, 150}, {0, 100}, {880, 150});
SEQ(SEQ_ALERTA, {1000, 180}, {0, 80}, {1300, 180}, {0, 80}, {1000, 180});
SEQ(SEQ_CRITICO, {1600, 200}, {0, 60}, {1600, 200}, {0, 60}, {1600, 200}, {0, 60}, {2000, 400});
SEQ(SEQ_PAUSA_INICIO, {784, 150}, {659, 150}, {523, 300});
SEQ(SEQ_PAUSA_FIN, {523, 120}, {659, 120}, {784, 120}, {1047, 250});
SEQ(SEQ_ARRANQUE, {523, 100}, {784, 100}, {1047, 160});
SEQ(SEQ_DORMIR, {660, 200}, {440, 300});
SEQ(SEQ_DESPERTAR, {440, 120}, {660, 160});
#define LARGO(x) (uint8_t)(sizeof(x) / sizeof(x[0]))

uint8_t prioridadSonido(Sonido s) {
  switch (s) {
    case S_CRITICO: return 4;
    case S_ALERTA: return 3;
    case S_AVISO: return 2;
    case S_NINGUNO: return 0;
    default: return 1;
  }
}

void Reproductor::cargar(Sonido s, uint32_t ahora) {
  switch (s) {
    case S_BIP: seq_ = SEQ_BIP; n_ = LARGO(SEQ_BIP); break;
    case S_ESCUCHA: seq_ = SEQ_ESCUCHA; n_ = LARGO(SEQ_ESCUCHA); break;
    case S_ENTENDI: seq_ = SEQ_ENTENDI; n_ = LARGO(SEQ_ENTENDI); break;
    case S_NO_ENTENDI: seq_ = SEQ_NO_ENTENDI; n_ = LARGO(SEQ_NO_ENTENDI); break;
    case S_AVISO: seq_ = SEQ_AVISO; n_ = LARGO(SEQ_AVISO); break;
    case S_ALERTA: seq_ = SEQ_ALERTA; n_ = LARGO(SEQ_ALERTA); break;
    case S_CRITICO: seq_ = SEQ_CRITICO; n_ = LARGO(SEQ_CRITICO); break;
    case S_PAUSA_INICIO: seq_ = SEQ_PAUSA_INICIO; n_ = LARGO(SEQ_PAUSA_INICIO); break;
    case S_PAUSA_FIN: seq_ = SEQ_PAUSA_FIN; n_ = LARGO(SEQ_PAUSA_FIN); break;
    case S_ARRANQUE: seq_ = SEQ_ARRANQUE; n_ = LARGO(SEQ_ARRANQUE); break;
    case S_DORMIR: seq_ = SEQ_DORMIR; n_ = LARGO(SEQ_DORMIR); break;
    case S_DESPERTAR: seq_ = SEQ_DESPERTAR; n_ = LARGO(SEQ_DESPERTAR); break;
    default: seq_ = nullptr; n_ = 0; break;
  }
  actual_ = seq_ ? s : S_NINGUNO;
  i_ = 0;
  tNota_ = ahora;
  iniciar_ = seq_ != nullptr;
}

void Reproductor::tocar(Sonido s, uint32_t ahora) {
  if (s == S_NINGUNO) return;
  if (!seq_ || prioridadSonido(s) >= prioridadSonido(actual_)) {
    // Si se interrumpe algo menos importante, se descarta; uno igual o mayor lo reemplaza
    cargar(s, ahora);
  } else if (prioridadSonido(s) >= prioridadSonido(pendiente_)) {
    pendiente_ = s;  // suena al terminar el actual
  }
}

bool Reproductor::tick(uint32_t ahora, uint16_t &f) {
  uint16_t nueva = 0;
  if (seq_) {
    if (iniciar_) {
      iniciar_ = false;
      tNota_ = ahora;
    }
    while (seq_ && (uint32_t)(ahora - tNota_) >= seq_[i_].ms) {
      tNota_ += seq_[i_].ms;
      i_++;
      if (i_ >= n_) {
        seq_ = nullptr;
        actual_ = S_NINGUNO;
        if (pendiente_ != S_NINGUNO) {
          Sonido p = pendiente_;
          pendiente_ = S_NINGUNO;
          cargar(p, ahora);
          iniciar_ = false;
        }
      }
    }
    if (seq_) nueva = seq_[i_].f;
  }
  f = nueva;
  if (nueva != fAct_) {
    fAct_ = nueva;
    return true;
  }
  return false;
}
