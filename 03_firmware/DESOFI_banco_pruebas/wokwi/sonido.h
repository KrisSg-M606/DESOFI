// DESOFÍ · Sonidos como secuencias de notas (no bloquea el programa).
// En la simulación suenan en el buzzer; en el hardware real, una tarea
// genera la onda y la manda por I2S al MAX98357A.
// Las frases habladas (WAV pregrabados) llegan en la v0.2 del firmware.
#pragma once
#include <stdint.h>

#include "app.h"

struct Nota {
  uint16_t f;   // Hz (0 = silencio)
  uint16_t ms;
};

class Reproductor {
 public:
  void tocar(Sonido s, uint32_t ahora);
  // Avanza la secuencia; devuelve true si cambió la frecuencia que debe sonar
  bool tick(uint32_t ahora, uint16_t &frecuencia);
  bool sonando() const { return seq_ != nullptr; }
  Sonido actual() const { return actual_; }

 private:
  const Nota *seq_ = nullptr;
  uint8_t n_ = 0, i_ = 0;
  uint32_t tNota_ = 0;
  uint16_t fAct_ = 0;
  Sonido actual_ = S_NINGUNO, pendiente_ = S_NINGUNO;
  bool iniciar_ = false;
  void cargar(Sonido s, uint32_t ahora);
};

uint8_t prioridadSonido(Sonido s);
