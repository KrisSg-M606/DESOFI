// DESOFÍ · Detector de gestos de los 4 botones y el toque.
// No depende de Arduino: recibe el tiempo y el estado de los botones,
// así se puede probar en la computadora (pruebas_host).
#pragma once
#include <stdint.h>

enum Boton : uint8_t { B_HABLAR = 0, B_SILENCIAR, B_VOLMENOS, B_VOLMAS, B_TOQUE, B_N };

enum Gesto : uint8_t {
  G_NINGUNO = 0,
  G_HABLAR_INICIO,    // se mantuvo HABLAR: empieza a escuchar
  G_HABLAR_FIN,       // se soltó HABLAR después de mantener
  G_HABLAR_CANCELA,   // se mantenía HABLAR y se presionó otro botón (combinación)
  G_HABLAR_CLIC,
  G_HABLAR_DOBLE,
  G_SILENCIAR_CLIC,
  G_SILENCIAR_AVISO,  // se cumplieron 2 s: la pantalla dice «suelta para dormir»
  G_SILENCIAR_DORMIR, // se soltó entre 2 y 10 s
  G_REINICIAR,        // 10 s manteniendo SILENCIAR
  G_VOLMAS,           // un paso (clic o repetición al mantener)
  G_VOLMENOS,
  G_TOQUE,
  G_TOQUE_LARGO,      // cada segundo que se mantiene el toque
  G_COMBO_WIFI,       // VOL+ y VOL− 3 s
  G_COMBO_DEMO,       // HABLAR y VOL+ 3 s
  G_COMBO_CALIBRAR,   // HABLAR y SILENCIAR 3 s
  G_FABRICA,          // VOL− presionado al encender, 3 s
  G_TOTAL
};

struct EventoGesto {
  Gesto g;
  uint32_t t;
};

// Nombre del botón y del gesto para el protocolo: {"t":"boton","id":"hablar","gesto":"doble"}
const char *gestoBoton(Gesto g);
const char *gestoNombre(Gesto g);

class Gestos {
 public:
  // Tiempos en milisegundos
  static const uint16_t REBOTE = 25;
  static const uint16_t DOBLE = 320;        // ventana para el segundo clic
  static const uint16_t LARGO = 450;        // a partir de aquí es «mantener»
  static const uint16_t REPITE = 220;       // repetición de volumen al mantener
  static const uint16_t COMBO = 3000;
  static const uint16_t DORMIR = 2000;
  static const uint16_t REINICIO = 10000;
  static const uint16_t TOQUE_LARGO = 1000;
  static const uint16_t FABRICA = 3000;

  // mascara: bit i = botón i presionado (lectura cruda, sin filtrar)
  void begin(uint32_t ahora, uint8_t mascara);
  void actualizar(uint32_t ahora, uint8_t mascara);
  bool siguiente(EventoGesto &e);
  uint8_t presionados() const;  // máscara filtrada
  bool hayEventos() const { return n_ > 0; }

 private:
  struct Est {
    bool crudo, estable;
    uint32_t tCambio, tAbajo, tArriba, tRep;
    uint8_t clics, pasos;
    bool largo, suprimido, aviso, reinicio, segundo;
  };
  Est b_[B_N];
  EventoGesto cola_[24];
  uint8_t ini_ = 0, n_ = 0;
  bool comboActivo_ = false, comboDisparado_ = false;
  uint8_t comboMascara_ = 0;
  uint32_t tCombo_ = 0;
  bool fabricaPend_ = false;
  uint32_t tFabrica_ = 0;

  void push(Gesto g, uint32_t t);
  void alPresionar(uint8_t i, uint32_t t);
  void alSoltar(uint8_t i, uint32_t t);
  void mientrasPresionado(uint8_t i, uint32_t t);
  void revisarCombos(uint32_t t);
};
