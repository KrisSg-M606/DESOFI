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
