// DESOFÍ · La cara (ver cara.h)
#include "cara.h"

#include <math.h>
#include <string.h>

static inline uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}
static const uint16_t NEGRO = 0x0000;
static const uint16_t FONDO = rgb(10, 14, 30);
static const uint16_t OJO = rgb(236, 242, 255);
static const uint16_t TEXTO = rgb(220, 228, 245);
static const uint16_t TEXTO2 = rgb(150, 160, 185);
static const uint16_t AZUL = rgb(70, 140, 255);
static const uint16_t VERDE = rgb(60, 220, 120);
static const uint16_t NARANJA = rgb(255, 110, 30);
static const uint16_t ROJO = rgb(255, 60, 60);
static const uint16_t ROSA = rgb(255, 120, 120);
static const uint16_t CIAN = rgb(40, 210, 255);
static const uint16_t AMARILLO = rgb(255, 214, 80);
static const uint16_t GRIS = rgb(70, 78, 98);
static const uint16_t GRIS2 = rgb(32, 38, 56);
static const int16_t C = 120;  // centro
static const int16_t R = 119;  // radio visible de la pantalla redonda

// ---------------------------------------------------------------------------
uint8_t utf8aCp437(const char *s, char *d, uint8_t max) {
  uint8_t j = 0;
  if (!max) return 0;
  for (size_t i = 0; s[i] && j + 1 < max; i++) {
    uint8_t c = (uint8_t)s[i];
    if (c < 0x80) {
      d[j++] = (char)c;
      continue;
    }
    if (c == 0xC3 && s[i + 1]) {
      uint8_t c2 = (uint8_t)s[++i];
      char m = '?';
      switch (c2) {
        case 0xA1: m = (char)0xA0; break;  // á
        case 0xA9: m = (char)0x82; break;  // é
        case 0xAD: m = (char)0xA1; break;  // í
        case 0xB3: m = (char)0xA2; break;  // ó
        case 0xBA: m = (char)0xA3; break;  // ú
        case 0xB1: m = (char)0xA4; break;  // ñ
        case 0x91: m = (char)0xA5; break;  // Ñ
        case 0xBC: m = (char)0x81; break;  // ü
        case 0x89: m = (char)0x90; break;  // É
        case 0x81: m = 'A'; break;         // Á (no existe en CP437)
        case 0x8D: m = 'I'; break;         // Í
        case 0x93: m = 'O'; break;         // Ó
        case 0x9A: m = 'U'; break;         // Ú
      }
      d[j++] = m;
      continue;
    }
    if (c == 0xC2 && s[i + 1]) {
      uint8_t c2 = (uint8_t)s[++i];
      char m = '?';
      switch (c2) {
        case 0xBF: m = (char)0xA8; break;  // ¿
        case 0xA1: m = (char)0xAD; break;  // ¡
        case 0xAB: m = (char)0xAE; break;  // «
        case 0xBB: m = (char)0xAF; break;  // »
        case 0xB7: m = (char)0xFA; break;  // ·
        case 0xB0: m = (char)0xF8; break;  // °
      }
      d[j++] = m;
      continue;
    }
    if (c == 0xE2 && (uint8_t)s[i + 1] == 0x80 && (uint8_t)s[i + 2] == 0xA6) {  // …
      i += 2;
      for (int k = 0; k < 3 && j + 1 < max; k++) d[j++] = '.';
      continue;
    }
    while (s[i + 1] && ((uint8_t)s[i + 1] & 0xC0) == 0x80) i++;  // otro símbolo: se omite
    d[j++] = '?';
  }
  d[j] = 0;
  return j;
}

static int16_t cuerda(int16_t y) {  // ancho visible del círculo a la altura y
  int32_t dy = y - C;
  int32_t v = (int32_t)R * R - dy * dy;
  return v > 0 ? (int16_t)(2.0f * sqrtf((float)v)) : 0;
}

static void lineaTexto(GFXcanvas16 &c, const char *cp, uint8_t len, int16_t yc, uint8_t tam, uint16_t col) {
  int16_t w = (int16_t)(len * 6 * tam - tam);
  c.setTextSize(tam);
  c.setTextColor(col);
  c.setCursor(C - w / 2, yc - (7 * tam) / 2);
  for (uint8_t k = 0; k < len; k++) c.write((uint8_t)cp[k]);
}

// Texto UTF-8 centrado (admite un «\n» para dos líneas). Si no cabe en el
// círculo, baja el tamaño de la letra.
static void texto(GFXcanvas16 &c, const char *utf8, int16_t yc, uint8_t tamMax, uint16_t col) {
  char buf[64];
  utf8aCp437(utf8, buf, sizeof(buf));
  const char *ini[2] = {buf, nullptr};
  uint8_t lon[2] = {0, 0};
  uint8_t nl = 1;
  char *salto = strchr(buf, '\n');
  if (salto) {
    lon[0] = (uint8_t)(salto - buf);
    ini[1] = salto + 1;
    lon[1] = (uint8_t)strlen(ini[1]);
    nl = 2;
  } else {
    lon[0] = (uint8_t)strlen(buf);
  }
  for (uint8_t tam = tamMax; tam >= 1; tam--) {
    int16_t alto = (int16_t)(8 * tam + 3);
    bool cabe = true;
    for (uint8_t k = 0; k < nl; k++) {
      int16_t y = (int16_t)(yc + (2 * k - (nl - 1)) * alto / 2);
      int16_t borde = (int16_t)(y < C ? y - 4 * tam : y + 4 * tam);
      if ((int16_t)(lon[k] * 6 * tam) > cuerda(borde) - 16) cabe = false;
    }
    if (cabe || tam == 1) {
      for (uint8_t k = 0; k < nl; k++)
        lineaTexto(c, ini[k], lon[k], (int16_t)(yc + (2 * k - (nl - 1)) * alto / 2), tam, col);
      return;
    }
  }
}

static void arco(GFXcanvas16 &c, int16_t cx, int16_t cy, int16_t rx, int16_t ry, int16_t a0, int16_t a1,
                 uint8_t grosor, uint16_t col) {
  for (int16_t a = a0; a <= a1; a += 3) {
    float r = a * 0.0174533f;
    c.fillCircle((int16_t)(cx + rx * cosf(r)), (int16_t)(cy + ry * sinf(r)), grosor / 2, col);
  }
}

static void dibujarOjo(GFXcanvas16 &c, const Cara::Ojo &o, bool izquierdo) {
  if (o.forma == 1) {  // cerrado, relajado ◡
    arco(c, o.cx, o.cy, o.w / 2, 12, 15, 165, 7, OJO);
    return;
  }
  if (o.forma == 2) {  // feliz ^
    arco(c, o.cx, o.cy + 10, o.w / 2, 20, 195, 345, 8, OJO);
    return;
  }
  if (o.forma == 3) {  // corazón (o.h = tamaño)
    int16_t s = o.h / 4;
    c.fillCircle(o.cx - s, o.cy - s / 2, s + 1, ROSA);
    c.fillCircle(o.cx + s, o.cy - s / 2, s + 1, ROSA);
    c.fillTriangle(o.cx - 2 * s - 1, o.cy - s / 4, o.cx + 2 * s + 1, o.cy - s / 4, o.cx, o.cy + 2 * s + 2, ROSA);
    return;
  }
  int16_t h = o.h < 6 ? 6 : o.h;
  int16_t w = o.w;
  int16_t r = (w < h ? w : h) / 2;
  int16_t x = o.cx - w / 2, y = o.cy - h / 2;
  c.fillRoundRect(x, y, w, h, r, OJO);
  if (o.parpado > 0) {  // párpado caído con la esquina exterior más baja
    c.fillRect(x - 2, y - 2, w + 4, o.parpado + 2, FONDO);
    int16_t yl = y + o.parpado;
    if (izquierdo) c.fillTriangle(x - 2, yl - 1, x - 2, yl + 14, x + w * 6 / 10, yl - 1, FONDO);
    else c.fillTriangle(x + w + 2, yl - 1, x + w + 2, yl + 14, x + w - w * 6 / 10, yl - 1, FONDO);
  }
}

static void anilloProgreso(GFXcanvas16 &c, uint16_t prog, uint16_t col) {
  for (int16_t a = 0; a < 360; a += 4) {
    float r = (a - 90) * 0.0174533f;
    c.fillCircle((int16_t)(C + 111 * cosf(r)), (int16_t)(C + 111 * sinf(r)), 1, GRIS2);
  }
  int16_t fin = (int16_t)((uint32_t)prog * 360 / 1000);
  for (int16_t a = 0; a <= fin; a += 2) {
    float r = (a - 90) * 0.0174533f;
    c.fillCircle((int16_t)(C + 111 * cosf(r)), (int16_t)(C + 111 * sinf(r)), 3, col);
  }
}

static void iconoSilencio(GFXcanvas16 &c, int16_t y) {
  c.fillRect(C - 16, y + 4, 7, 10, ROSA);
  c.fillTriangle(C - 10, y + 4, C - 2, y - 2, C - 2, y + 20, ROSA);
  c.fillTriangle(C - 10, y + 4, C - 10, y + 13, C - 2, y + 20, ROSA);
  for (int8_t k = 0; k < 2; k++) {
    c.drawLine(C + 4 + k, y + 3, C + 14 + k, y + 15, ROSA);
    c.drawLine(C + 4 + k, y + 15, C + 14 + k, y + 3, ROSA);
  }
}

// --------------------------------------------------------------------------- animaciones (7 dic)
static const char *const ANIM_NOMBRES[AN_TOTAL] = {
    "ninguna", "hola", "mirar", "oreja", "reloj", "escanear", "engrane", "dormir", "despertar", "feliz",
    "rebote", "arriba", "pensar", "pregunta", "guino", "confeti", "flash", "cargando", "asiente", "corazon",
    "respirar", "bostezo", "preocupada"};
static const uint16_t ANIM_MS[AN_TOTAL] = {0,    2200, 2400, 2600, 2600, 2600, 2400, 2600, 2000, 2200,
                                           1600, 2200, 2400, 2400, 1600, 2600, 900,  3000, 1500, 2400,
                                           8000, 3200, 2600};  // respirar: 4 s inhala + 4 s exhala

Anim animDesdeTexto(const char *s) {
  if (!s) return AN_NINGUNA;
  for (uint8_t i = 1; i < AN_TOTAL; i++)
    if (!strcmp(s, ANIM_NOMBRES[i])) return (Anim)i;
  return AN_NINGUNA;
}
const char *animNombre(Anim a) { return a < AN_TOTAL ? ANIM_NOMBRES[a] : "?"; }

void Cara::animar(Anim a, uint32_t ahora, uint16_t ms) {
  if (a == AN_NINGUNA || a >= AN_TOTAL) return;
  anim_ = a;
  tAnim_ = ahora;
  durAnim_ = ms ? ms : ANIM_MS[a];
}

static bool exprAnimable(uint8_t e) {
  return e == E_NORMAL || e == E_CANSADO || e == E_FELIZ || e == E_SIN_CONEXION || e == E_BUSCANDO ||
         e == E_CONFUNDIDO || e == E_PAUSA;
}

void Cara::aplicarAnim(Cuadro &q, uint32_t t) {
  if (anim_ == AN_NINGUNA) return;
  uint32_t dt = t - tAnim_;
  if (dt >= durAnim_) {
    anim_ = AN_NINGUNA;
    return;
  }
  if (!exprAnimable(q.expr) || q.apagado) return;
  float p = (float)dt / durAnim_;               // 0 → 1
  float env = sinf(3.14159f * p);               // sube y baja
  q.anim = anim_;
  q.animFase = (uint8_t)(p * 255);
  q.animTic = (uint8_t)(t / 40);
  int16_t dx = 0, dy = 0;
  float esc = 1.0f;
  switch (anim_) {
    case AN_HOLA:
      if (p < 0.35f) esc = 0.1f + 2.5f * p;
      else for (uint8_t k = 0; k < 2; k++) q.ojo[k].forma = 2;
      dy = (int16_t)(-6 * fabsf(sinf(p * 12.0f)));
      break;
    case AN_MIRAR:  // mira hacia la pantalla de la computadora (abajo a la izquierda)
      dx = (int16_t)(-16 * env); dy = (int16_t)(12 * env);
      if (p > 0.45f && p < 0.55f) esc = 0.15f;
      break;
    case AN_OREJA: esc = 1.12f; dy = -6; break;
    case AN_RELOJ:
      for (uint8_t k = 0; k < 2; k++) q.ojo[k].w = 52;
      esc = 0.72f;
      break;
    case AN_ESCANEAR: esc = 1.05f; break;
    case AN_ENGRANE: esc = 0.55f; dx = (int16_t)(6 * sinf(p * 18.0f)); break;
    case AN_DORMIR:
      if (p < 0.55f) esc = 1.0f - p * 1.6f;
      else for (uint8_t k = 0; k < 2; k++) q.ojo[k].forma = 1;
      dy = 6;
      break;
    case AN_DESPERTAR:
      if (p < 0.3f) for (uint8_t k = 0; k < 2; k++) q.ojo[k].forma = 1;
      else esc = 1.18f;
      dx = p > 0.3f && p < 0.6f ? (int16_t)(((t / 60) % 3) - 1) * 2 : 0;
      break;
    case AN_FELIZ:
    case AN_CONFETI:
      for (uint8_t k = 0; k < 2; k++) q.ojo[k].forma = 2;
      dy = (int16_t)(-8 * fabsf(sinf(p * 9.4f)));
      break;
    case AN_REBOTE: dy = (int16_t)(-14 * fabsf(sinf(p * 9.42f))); break;
    case AN_ARRIBA: dy = (int16_t)(-22 * env); esc = 1.05f; break;
    case AN_PENSAR: dx = (int16_t)(14 * env); dy = (int16_t)(-14 * env); break;
    case AN_PREGUNTA:
      q.signo = true;
      q.ojo[1].h = (int16_t)(q.ojo[1].h * 0.6f);
      q.ojo[1].cy -= 6;
      dx = (int16_t)(6 * sinf(p * 6.28f));
      break;
    case AN_GUINO:
      if (p > 0.25f && p < 0.75f) q.ojo[0].forma = 1;
      q.ojo[1].forma = 2;
      break;
    case AN_FLASH: esc = p < 0.3f ? 0.2f : 1.1f; break;
    case AN_CARGANDO: esc = 0.85f; dx = (int16_t)(10 * sinf(p * 12.0f)); break;
    case AN_ASIENTE: dy = (int16_t)(12 * sinf(p * 12.57f)); break;
    case AN_RESPIRAR: {  // los ojos crecen al inhalar y se encogen al exhalar, la cara sube y baja
      float r = sinf(3.14159f * p);  // 0 → 1 → 0 en 8 s
      esc = 0.75f + 0.35f * r;
      dy = (int16_t)(-8 * r);
      break;
    }
    case AN_BOSTEZO:  // DESOFÍ bosteza contigo: ojos que se entrecierran y se estiran hacia arriba
      for (uint8_t k = 0; k < 2; k++) {
        if (p > 0.2f && p < 0.8f) q.ojo[k].h = (int16_t)(q.ojo[k].h * (0.25f + 0.4f * (1 - env)));
        q.ojo[k].w = (int16_t)(q.ojo[k].w * (1.0f + 0.15f * env));
      }
      dy = (int16_t)(-6 * env);
      break;
    case AN_PREOCUPADA:  // cejas de preocupación (ojos inclinados hacia adentro) y un leve temblor
      q.ojo[0].cy += 4;
      q.ojo[1].cy += 4;
      q.ojo[0].h = (int16_t)(q.ojo[0].h * 0.8f);
      q.ojo[1].h = (int16_t)(q.ojo[1].h * 0.8f);
      dx = (int16_t)(2 * sinf(p * 40.0f));
      break;
    case AN_CORAZON:
      for (uint8_t k = 0; k < 2; k++) {
        q.ojo[k].forma = 3;
        q.ojo[k].h = (int16_t)(44 + 10 * fabsf(sinf(p * 12.57f)));
      }
      break;
    default: break;
  }
  for (uint8_t k = 0; k < 2; k++) {
    Ojo &o = q.ojo[k];
    o.cx += dx;
    o.cy += dy;
    if (o.forma == 0 && esc != 1.0f) {
      int16_t h = (int16_t)(o.h * esc);
      o.h = h < 6 ? 6 : h;
      if (o.parpado > o.h - 6) o.parpado = o.h > 6 ? o.h - 6 : 0;
    }
  }
}

// Lo que se dibuja encima de los ojos en cada animación
static void dibujarAnim(GFXcanvas16 &c, const Cara::Cuadro &q) {
  float p = q.animFase / 255.0f;
  uint8_t tic = q.animTic;
  switch (q.anim) {
    case AN_OREJA:  // ondas de sonido a los lados
      for (uint8_t k = 0; k < 3; k++) {
        int16_t r = (int16_t)(14 + ((tic * 3 + k * 12) % 36));
        uint16_t col = r < 38 ? AZUL : GRIS;
        arco(c, C - 92, 110, r / 2, r, 120, 240, 3, col);
        arco(c, C + 92, 110, r / 2, r, -60, 60, 3, col);
      }
      break;
    case AN_RELOJ: {  // manecilla que da una vuelta + marcas de las horas
      for (int16_t a = 0; a < 360; a += 30) {
        float r = a * 0.0174533f;
        c.fillCircle((int16_t)(C + 104 * cosf(r)), (int16_t)(C + 104 * sinf(r)), 2, TEXTO2);
      }
      float r = (p * 360 - 90) * 0.0174533f;
      for (int16_t k = 70; k <= 100; k += 3) c.fillCircle((int16_t)(C + k * cosf(r)), (int16_t)(C + k * sinf(r)), 2, AMARILLO);
      anilloProgreso(c, (uint16_t)(p * 1000), AMARILLO);
      break;
    }
    case AN_ESCANEAR: {  // línea cian que barre la cara dos veces
      float f = p < 0.5f ? p * 2 : (p - 0.5f) * 2;
      int16_t y = (int16_t)(40 + f * 140);
      int16_t w = cuerda(y);
      c.fillRect(C - w / 2 + 8, y, w - 16, 3, CIAN);
      c.drawFastHLine(C - w / 2 + 14, y - 4, w - 28, GRIS);
      c.drawFastHLine(C - w / 2 + 14, y + 7, w - 28, GRIS);
      break;
    }
    case AN_ENGRANE:  // puntos que giran como un engrane
    case AN_RESPIRAR: {  // círculo guía: crece al inhalar, se encoge al exhalar
      float r = sinf(3.14159f * p);
      int16_t rad = (int16_t)(62 + 44 * r);
      for (int16_t g = 0; g < 3; g++) c.drawCircle(C, C, rad + g, p < 0.5f ? CIAN : AZUL);
      texto(c, p < 0.5f ? "Inhala" : "Exhala", 214, 2, p < 0.5f ? CIAN : AZUL);
      break;
    }
    case AN_BOSTEZO:
      if (p > 0.25f && p < 0.8f) texto(c, "Aaah...", 186, 2, TEXTO2);
      break;
    case AN_PREOCUPADA:
      c.fillCircle(C + 70, 70 + (int16_t)(p * 20), 4, AZUL);  // gotita de sudor
      c.fillTriangle(C + 66, 70 + (int16_t)(p * 20), C + 74, 70 + (int16_t)(p * 20), C + 70, 60 + (int16_t)(p * 20), AZUL);
      break;
    case AN_CARGANDO:
      for (uint8_t k = 0; k < 8; k++) {
        float r = (k * 45 + tic * (q.anim == AN_ENGRANE ? 6 : 12)) * 0.0174533f;
        uint16_t col = q.anim == AN_ENGRANE ? (k % 2 ? TEXTO2 : CIAN) : (k == (tic / 2) % 8 ? AMARILLO : GRIS);
        c.fillCircle((int16_t)(C + 96 * cosf(r)), (int16_t)(C + 96 * sinf(r)), 5, col);
      }
      if (q.anim == AN_CARGANDO) texto(c, "Aprendiendo…", 186, 2, AMARILLO);
      break;
    case AN_DORMIR:
      if (p > 0.4f) {
        int16_t y = (int16_t)(70 - (p - 0.4f) * 60);
        texto(c, "z", y + 16, 2, TEXTO2);
        texto(c, "Z", y - 6, 3, TEXTO);
      }
      break;
    case AN_ARRIBA:  // destellos hacia el halo
      for (uint8_t k = 0; k < 5; k++) {
        int16_t x = (int16_t)(C - 60 + k * 30), y = (int16_t)(46 - ((tic * 2 + k * 9) % 18));
        c.drawFastHLine(x - 4, y, 9, AMARILLO);
        c.drawFastVLine(x, y - 4, 9, AMARILLO);
      }
      break;
    case AN_PENSAR:
      for (uint8_t k = 0; k < 3; k++) c.fillCircle(C + 52 + k * 12, 50 - k * 10, 3 + k, k == (tic / 6) % 3 ? AZUL : GRIS);
      break;
    case AN_CONFETI:
      for (uint8_t k = 0; k < 18; k++) {
        static const uint16_t cols[4] = {AMARILLO, CIAN, ROSA, VERDE};
        int16_t x = (int16_t)(40 + (k * 37) % 160);
        int16_t y = (int16_t)(20 + ((k * 23 + (int16_t)(p * 220)) % 200));
        if (cuerda(y) / 2 > abs(x - C) + 4) c.fillRect(x, y, 5, 5, cols[k % 4]);
      }
      break;
    case AN_FLASH:
      if (p < 0.5f) {
        int16_t r = (int16_t)(30 + p * 170);
        for (uint8_t k = 0; k < 4; k++) c.drawCircle(C, C, r - k * 6, k ? GRIS : OJO);
      }
      break;
    default: break;
  }
}

// ---------------------------------------------------------------------------
void Cara::begin(uint32_t semilla, uint32_t ahora) {
  semilla_ = semilla ? semilla : 1;
  firma_ = 0;
  tParpadeo_ = ahora + 2500;
  tMirada_ = ahora + 1500;
  tExpr_ = ahora;
  exprPrev_ = 255;
  mx_ = my_ = 0;
  objX_ = objY_ = 0;
}

uint32_t Cara::aleatorio() {  // xorshift32: rápido y repetible
  uint32_t x = semilla_;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  return semilla_ = x;
}

void Cara::calcular(Cuadro &q, const Vista &v, uint32_t t) {
  memset(&q, 0, sizeof(q));
  q.expr = v.expr;
  strncpy(q.sup, v.sup, sizeof(q.sup) - 1);
  strncpy(q.inf, v.inf, sizeof(q.inf) - 1);
  q.vol = v.mostrarVol;
  q.volumen = v.volumen;
  q.volMax = v.volMax;
  q.silencio = v.silencio;
  if (v.expr != exprPrev_) {
    exprPrev_ = v.expr;
    tExpr_ = t;
  }
  uint32_t dt = t - tExpr_;
  if (v.expr == E_DORMIDO || !v.pantalla) {
    q.apagado = true;
    return;
  }
  // Mirada: cambia de objetivo cada 1.5–4 s y se mueve suave hacia él
  if ((int32_t)(t - tMirada_) >= 0) {
    objX_ = (int8_t)((int32_t)(aleatorio() % 21) - 10);
    objY_ = (int8_t)((int32_t)(aleatorio() % 11) - 5);
    tMirada_ = t + 1500 + aleatorio() % 2500;
  }
  mx_ += (objX_ - mx_) * 0.35f;
  my_ += (objY_ - my_) * 0.35f;
  // Parpadeo
  float pf = 1.0f;
  uint16_t durP = v.expr == E_CANSADO ? 320 : 160;
  if ((int32_t)(t - tParpadeo_) >= 0) {
    uint32_t f = t - tParpadeo_;
    if (f < durP) {
      pf = fabsf(1.0f - 2.0f * (float)f / durP);
      if (pf < 0.08f) pf = 0.08f;
    } else {
      tParpadeo_ = t + (v.expr == E_CANSADO ? 1500 + aleatorio() % 2000 : 2500 + aleatorio() % 3500);
    }
  }
  int16_t w = 46, h = 74, cy = 105, sep = 44;
  int16_t lx = (int16_t)mx_, ly = (int16_t)my_, lid = 0;
  uint8_t forma = 0;
  switch (v.expr) {
    case E_ARRANQUE: {
      float k = dt / 800.0f;
      if (k > 1) k = 1;
      pf = 0.08f + 0.92f * k;
      lx = ly = 0;
      break;
    }
    case E_CANSADO: lid = 30; ly += 4; break;
    case E_ALERTA:
      w = 50; h = 82; ly -= 2;
      q.anillo = 1; q.grosorAnillo = 4;
      break;
    case E_CRITICO:
      w = 54; h = 86; ly = 0;
      q.anillo = 2;
      q.grosorAnillo = (uint8_t)(3 + 6 * (0.5f - 0.5f * cosf(6.2832f * (t % 600) / 600.0f)));
      lx = (int16_t)((t / 100) % 3) - 1;  // tiembla un poco
      break;
    case E_ESCUCHANDO:
      h = 80; ly = -10; lx /= 3;
      for (uint8_t i = 0; i < 5; i++) q.barras[i] = (uint8_t)(6 + 24 * (0.5f + 0.5f * sinf(t * 0.012f + i * 1.3f)));
      break;
    case E_PENSANDO:
      lx = 10; ly = -10; pf = 1;
      q.punto = (uint8_t)((t / 300) % 3);
      break;
    case E_PAUSA:
      forma = 1;
      q.progreso = (uint16_t)(v.progreso / 5 * 5);
      q.colorProg = 0;
      break;
    case E_BUSCANDO:
      w = 40; h = 64; ly = 0;
      lx = (int16_t)(18 * sinf(6.2832f * (t % 2400) / 2400.0f));
      break;
    case E_SIN_CONEXION: w = 36; h = 56; ly = 6; lx = (int16_t)(mx_ / 2); break;
    case E_FELIZ: forma = 2; ly = -(int16_t)(3 * fabsf(sinf(t * 0.006f))); lx = 0; break;
    case E_CONFUNDIDO: q.signo = true; break;
    case E_CALIBRANDO:
      lx = ly = 0;
      q.progreso = (uint16_t)(v.progreso / 5 * 5);
      q.colorProg = 1;
      break;
    default: break;
  }
  for (uint8_t k = 0; k < 2; k++) {
    Ojo &o = q.ojo[k];
    o.cx = (int16_t)(C + (k ? sep : -sep) + lx);
    o.cy = (int16_t)(cy + ly);
    o.w = w;
    o.forma = forma;
    o.h = forma ? h : (int16_t)(h * pf < 6 ? 6 : h * pf);
    o.parpado = lid ? (int16_t)(lid * pf) : 0;
    if (o.parpado > o.h - 6) o.parpado = o.h > 6 ? o.h - 6 : 0;
  }
  if (v.expr == E_CONFUNDIDO) {
    q.ojo[1].h = (int16_t)(q.ojo[1].h * 0.6f);
    q.ojo[1].cy -= 6;
  }
  aplicarAnim(q, t);
}

void Cara::render(GFXcanvas16 &c, const Cuadro &q) {
  c.fillScreen(NEGRO);
  if (q.apagado) return;
  c.cp437(true);
  c.setTextWrap(false);
  c.fillCircle(C, C, R, FONDO);
  if (q.anillo) {
    uint16_t col = q.anillo == 2 ? ROJO : NARANJA;
    for (uint8_t k = 0; k < q.grosorAnillo; k++) c.drawCircle(C, C, R - k, col);
  }
  if (q.expr == E_PAUSA || q.expr == E_CALIBRANDO) anilloProgreso(c, q.progreso, q.colorProg == 1 ? CIAN : VERDE);
  dibujarOjo(c, q.ojo[0], true);
  dibujarOjo(c, q.ojo[1], false);

  if (q.expr == E_ESCUCHANDO) {
    for (uint8_t i = 0; i < 5; i++) {
      int16_t hb = q.barras[i];
      c.fillRoundRect(C + (i - 2) * 14 - 4, 168 - hb / 2, 8, hb, 3, AZUL);
    }
  }
  if (q.expr == E_PENSANDO) {
    for (uint8_t i = 0; i < 3; i++) c.fillCircle(C + (i - 1) * 18, 168, 5, i == q.punto ? AZUL : GRIS);
  }
  if (q.anim) dibujarAnim(c, q);
  if (q.signo) {  // «?» arriba a la derecha
    c.setTextSize(3);
    c.setTextColor(AMARILLO);
    c.setCursor(C + 52, 36);
    c.write('?');
  }

  // Arriba: etiqueta o ícono de silencio
  if (q.sup[0]) {
    uint16_t col = TEXTO2;
    if (!strcmp(q.sup, "DEMO")) col = AMARILLO;
    else if (!strncmp(q.sup, "Pausa", 5)) col = VERDE;
    else if (!strncmp(q.sup, "Wi-Fi", 5)) col = CIAN;
    texto(c, q.sup, 42, 2, col);
  } else if (q.silencio) {
    iconoSilencio(c, 26);
  }

  // Abajo: volumen o texto
  if (q.vol) {
    char b[16];
    b[0] = 'V'; b[1] = 'o'; b[2] = 'l'; b[3] = ' ';
    uint8_t n = 4;
    if (q.volumen >= 10) b[n++] = '1', b[n++] = '0';
    else b[n++] = (char)('0' + q.volumen);
    b[n] = 0;
    texto(c, b, 168, 2, TEXTO);
    for (uint8_t i = 0; i < 10; i++) {
      uint16_t col = i < q.volumen ? OJO : (i < q.volMax ? GRIS : GRIS2);
      c.fillRoundRect(C - 68 + i * 14, 186, 10, 16, 2, col);
    }
  } else if (q.inf[0]) {
    if (q.expr == E_PAUSA && !strchr(q.inf, '\n') && strlen(q.inf) <= 5) texto(c, q.inf, 182, 3, VERDE);
    else if (q.expr == E_ESCUCHANDO || q.expr == E_PENSANDO) texto(c, q.inf, 202, 2, TEXTO);
    else texto(c, q.inf, 186, 2, TEXTO);
  }
}

static uint32_t fnv(const void *p, size_t n) {
  const uint8_t *b = (const uint8_t *)p;
  uint32_t h = 2166136261u;
  for (size_t i = 0; i < n; i++) h = (h ^ b[i]) * 16777619u;
  return h ? h : 1;
}

bool Cara::dibujar(GFXcanvas16 &c, const Vista &v, uint32_t t) {
  Cuadro q;
  calcular(q, v, t);
  uint32_t f = fnv(&q, sizeof(q));
  if (f == firma_) return false;
  firma_ = f;
  render(c, q);
  return true;
}
