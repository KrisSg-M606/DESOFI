// DESOFÍ · La cara: ojos animados en un lienzo de 240 x 240.
// Usa Adafruit GFX, así que el mismo código dibuja en la GC9A01A real
// y en la ILI9341 del simulador (y en la computadora, para las pruebas).
#pragma once
#include <Adafruit_GFX.h>
#include <stdint.h>

#include "app.h"

class Cara {
 public:
  void begin(uint32_t semilla, uint32_t ahora);
  // Dibuja la vista en el lienzo. Devuelve true si el cuadro cambió
  // (si no cambió, no hace falta mandarlo a la pantalla).
  bool dibujar(GFXcanvas16 &c, const Vista &v, uint32_t ahora);
  void forzar() { firma_ = 0; }

  struct Ojo {
    int16_t cx, cy, w, h;
    int16_t parpado;  // píxeles cubiertos desde arriba (cansado)
    uint8_t forma;    // 0 = abierto · 1 = cerrado ◡ · 2 = feliz ^
  };
  struct Cuadro {
    uint8_t expr;
    Ojo ojo[2];
    uint8_t barras[5];
    uint8_t punto;
    uint8_t anillo;   // 0 = sin anillo · 1 = naranja · 2 = rojo
    uint8_t grosorAnillo;
    uint16_t progreso;  // 0–1000 (múltiplos de 5)
    uint8_t colorProg;  // 0 = verde (pausa) · 1 = cian (calibrar) · 2 = amarillo (demo)
    bool signo;         // «?» de confundido
    bool apagado;
    bool vol, silencio;
    uint8_t volumen, volMax;
    char sup[32], inf[48];
  };

 private:
  uint32_t semilla_ = 1, firma_ = 0;
  uint32_t tParpadeo_ = 0, tMirada_ = 0, tExpr_ = 0;
  uint8_t exprPrev_ = 255;
  float mx_ = 0, my_ = 0;
  int8_t objX_ = 0, objY_ = 0;
  uint32_t aleatorio();
  void calcular(Cuadro &q, const Vista &v, uint32_t t);
  void render(GFXcanvas16 &c, const Cuadro &q);
};

// Convierte texto UTF-8 a la tabla CP437 de la fuente de Adafruit GFX
// (á é í ó ú ñ ¿ ¡ « » ·). Devuelve la longitud.
uint8_t utf8aCp437(const char *src, char *dst, uint8_t max);
