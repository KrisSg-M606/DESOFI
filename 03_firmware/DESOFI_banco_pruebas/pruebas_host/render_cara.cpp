// DESOFÍ · Dibuja la cara y el halo en la computadora usando la MISMA lógica
// y el MISMO código de dibujo del firmware (app.cpp + cara.cpp + Adafruit GFX).
// Recorre un guion de ~55 s y guarda:
//   salida/cuadros.bin + cuadros.txt   animación (10 cuadros por segundo)
//   salida/fijas.bin   + fijas.txt     una imagen fija por estado
// Luego: python3 vista_previa.py salida   → PNG con todos los estados y GIF animado
#include <stdio.h>
#include <string.h>

#include <string>
#include <vector>

#include "../desofi_fw/app.h"
#include "../desofi_fw/cara.h"
#include "../desofi_fw/halo.h"
#include "../desofi_fw/protocolo.h"

struct Evento {
  uint32_t t;
  const char *tipo;  // "pc", "g", "voz"
  const char *dato;
  int gesto;
  const char *rotulo;  // texto que aparece debajo en la vista previa
};

static const Evento GUION[] = {
    {2500, "pc", "{\"t\":\"estado\",\"nivel\":10,\"estado\":\"monitoreo\"}", 0, "Monitoreo: fatiga 10 %"},
    {5000, "pc", "{\"t\":\"rostro\",\"presente\":false}", 0, "No ve tu rostro"},
    {7500, "pc", "{\"t\":\"estado\",\"nivel\":45,\"estado\":\"precaucion\"}", 0, "Precaución: propone una pausa"},
    {11000, "pc", "{\"t\":\"estado\",\"nivel\":70,\"estado\":\"alerta\"}", 0, "Alerta"},
    {14000, "pc", "{\"t\":\"estado\",\"nivel\":92,\"estado\":\"critico\"}", 0, "Crítico"},
    {17000, "g", nullptr, G_HABLAR_INICIO, "HABLAR mantenido: escucha"},
    {19000, "g", nullptr, G_HABLAR_FIN, "Soltó HABLAR: reconoce"},
    {19800, "voz", "pausa", 0, "«Pausa»: 5 minutos"},
    {24000, "g", nullptr, G_VOLMAS, "VOL+ durante la pausa"},
    {27000, "g", nullptr, G_HABLAR_DOBLE, "Doble clic: cancela la pausa"},
    {29500, "pc", "{\"t\":\"estado\",\"nivel\":10,\"estado\":\"monitoreo\"}", 0, "Monitoreo"},
    {30000, "g", nullptr, G_SILENCIAR_CLIC, "SILENCIAR: sin sonidos"},
    {32500, "g", nullptr, G_TOQUE_LARGO, "Toque largo: brillo del halo"},
    {34500, "voz", "luz", 0, "«Luz»: apaga el halo"},
    {37000, "voz", "luz", 0, "«Luz»: lo enciende"},
    {39500, "voz", "abracadabra", 0, "Comando desconocido"},
    {42000, "g", nullptr, G_COMBO_CALIBRAR, "HABLAR + SILENCIAR 3 s: calibrar"},
    {48000, "pc", "{\"t\":\"config\",\"calibrado\":true}", 0, "La PC terminó de calibrar"},
    {51000, "g", nullptr, G_SILENCIAR_DORMIR, "SILENCIAR 2 s: dormir"},
    {53500, "g", nullptr, G_TOQUE, "Cualquier botón despierta"},
    {56000, nullptr, nullptr, 0, nullptr},
};

// Momentos para las imágenes fijas (uno por estado)
struct Fija {
  uint32_t t;
  const char *titulo;
};
static const Fija FIJAS[] = {
    {1500, "Arranque"},          {2300, "Sin conexión"},     {4000, "Monitoreo"},
    {6500, "Buscando rostro"},  {9000, "Precaución"},       {12500, "Alerta"},
    {15500, "Crítico"},         {18000, "Escuchando"},      {19400, "Pensando"},
    {23000, "Pausa"},           {24500, "Volumen"},         {31500, "Silencio"},
    {35500, "Halo apagado"},    {40000, "No entendió"},     {45000, "Calibrando"},
    {52000, "Dormido"},
};

int main(int argc, char **argv) {
  std::string dir = argc > 1 ? argv[1] : "salida";
  FILE *fb = fopen((dir + "/cuadros.bin").c_str(), "wb");
  FILE *ft = fopen((dir + "/cuadros.txt").c_str(), "w");
  FILE *sb = fopen((dir + "/fijas.bin").c_str(), "wb");
  FILE *st = fopen((dir + "/fijas.txt").c_str(), "w");
  if (!fb || !ft || !sb || !st) {
    fprintf(stderr, "no pude escribir en %s\n", dir.c_str());
    return 1;
  }
  App app;
  Cara cara;
  HaloRender halo;
  GFXcanvas16 lienzo(240, 240);
  Ajustes aj;
  app.begin(0, aj, false);
  cara.begin(7, 0);
  size_t sig = 0, sigFija = 0;
  const char *rotulo = "Arranque";
  uint8_t cols[16][3];
  int nCuadros = 0;
  for (uint32_t t = 0; t <= 56000; t += 20) {
    // latido de la PC cada 2 s (después de conectarse)
    if (t >= 2500 && t % 2000 == 0) {
      MsgPC m;
      parsearLinea("{\"t\":\"latido\"}", m);
      app.mensaje(m, t);
    }
    while (GUION[sig].tipo && GUION[sig].t <= t) {
      const Evento &e = GUION[sig++];
      if (!strcmp(e.tipo, "pc")) {
        MsgPC m;
        parsearLinea(e.dato, m);
        app.mensaje(m, t);
      } else if (!strcmp(e.tipo, "g")) {
        app.gesto({(Gesto)e.gesto, t});
      } else {
        app.voz(comandoDesdeTexto(e.dato), 0.93f, t);
      }
      rotulo = e.rotulo;
    }
    app.tick(t);
    char ln[160];
    while (app.sacarLinea(ln, sizeof(ln))) {}
    Sonido s;
    while (app.sacarSonido(s)) {}
    Accion a;
    while (app.sacarAccion(a)) {}
    const Vista &v = app.vista();
    halo.calcular(v.halo, t, cols, 16);
    if (t % 100 == 0) {  // 10 cuadros por segundo
      cara.dibujar(lienzo, v, t);
      fwrite(lienzo.getBuffer(), 2, 240 * 240, fb);
      fwrite(cols, 3, 16, fb);
      fprintf(ft, "%u\t%s\t%s\n", t, exprNombre(v.expr), rotulo);
      nCuadros++;
    }
    if (sigFija < sizeof(FIJAS) / sizeof(FIJAS[0]) && t == FIJAS[sigFija].t) {
      Cara limpia;  // cara nueva: ojos abiertos, sin parpadeo y mirando al frente
      limpia.begin(3, t - 1000);
      GFXcanvas16 l2(240, 240);
      limpia.dibujar(l2, v, t - 900);
      limpia.forzar();
      limpia.dibujar(l2, v, t);
      fwrite(l2.getBuffer(), 2, 240 * 240, sb);
      fwrite(cols, 3, 16, sb);
      std::string inf = v.inf;
      for (auto &ch : inf)
        if (ch == '\n') ch = ' ';
      fprintf(st, "%s\t%s\t%s\n", FIJAS[sigFija].titulo, exprNombre(v.expr), inf.c_str());
      sigFija++;
    }
  }
  fclose(fb);
  fclose(ft);
  fclose(sb);
  fclose(st);
  printf("%d cuadros y %zu imágenes fijas en %s\n", nCuadros, sigFija, dir.c_str());
  return 0;
}
