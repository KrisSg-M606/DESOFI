// DESOFÍ · Pruebas automáticas de la lógica del firmware (corren en la PC).
// Compilar y correr:  make pruebas   (o ver el Makefile)
#include <stdio.h>
#include <string.h>

#include <string>
#include <vector>

#include "../desofi_fw/app.h"
#include "../desofi_fw/cara.h"
#include "../desofi_fw/gestos.h"
#include "../desofi_fw/halo.h"
#include "../desofi_fw/protocolo.h"
#include "../desofi_fw/sonido.h"
#if __has_include("../desofi_fw/frases_voz.h")
#include "../desofi_fw/frases_voz.h"
#define HAY_FRASES 1
#else
#define HAY_FRASES 0
#endif

static int fallas = 0, chequeos = 0;
static const char *pruebaActual = "";
#define CHECK(c)                                                                  \
  do {                                                                            \
    chequeos++;                                                                   \
    if (!(c)) {                                                                   \
      fallas++;                                                                   \
      printf("  FALLA [%s] línea %d: %s\n", pruebaActual, __LINE__, #c);         \
    }                                                                             \
  } while (0)

// ---------------------------------------------------------------------------
// Simulador de botones para Gestos
struct SimBotones {
  Gestos g;
  uint32_t t = 1000;
  uint8_t m = 0;
  std::vector<Gesto> ev;
  void begin(uint8_t mascara = 0) {
    m = mascara;
    g.begin(t, m);
  }
  void paso(uint32_t ms) {
    for (uint32_t k = 0; k < ms; k += 5) {
      t += 5;
      g.actualizar(t, m);
      EventoGesto e;
      while (g.siguiente(e)) ev.push_back(e.g);
    }
  }
  void abajo(Boton b) { m |= (1 << b); }
  void arriba(Boton b) { m &= ~(1 << b); }
  void pulsar(Boton b, uint32_t ms) {
    abajo(b);
    paso(ms);
    arriba(b);
  }
  int contar(Gesto x) const {
    int n = 0;
    for (Gesto e : ev) n += e == x;
    return n;
  }
};

static void pruebasGestos() {
  {
    pruebaActual = "clic HABLAR";
    SimBotones s;
    s.begin();
    s.pulsar(B_HABLAR, 100);
    s.paso(400);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_HABLAR_CLIC);
  }
  {
    pruebaActual = "doble clic HABLAR";
    SimBotones s;
    s.begin();
    s.pulsar(B_HABLAR, 80);
    s.paso(100);
    s.pulsar(B_HABLAR, 80);
    s.paso(30);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_HABLAR_DOBLE);
    s.paso(500);
    CHECK(s.contar(G_HABLAR_CLIC) == 0);
  }
  {
    pruebaActual = "mantener HABLAR";
    SimBotones s;
    s.begin();
    s.pulsar(B_HABLAR, 1200);
    s.paso(400);
    CHECK(s.ev.size() == 2 && s.ev[0] == G_HABLAR_INICIO && s.ev[1] == G_HABLAR_FIN);
  }
  {
    pruebaActual = "antirrebote";
    SimBotones s;
    s.begin();
    for (int i = 0; i < 4; i++) {  // pulsos de 5 ms: ruido del contacto
      s.abajo(B_VOLMAS);
      s.paso(5);
      s.arriba(B_VOLMAS);
      s.paso(10);
    }
    s.paso(500);
    CHECK(s.ev.empty());
  }
  {
    pruebaActual = "SILENCIAR clic / dormir / reiniciar";
    SimBotones s;
    s.begin();
    s.pulsar(B_SILENCIAR, 120);
    s.paso(50);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_SILENCIAR_CLIC);
    s.ev.clear();
    s.pulsar(B_SILENCIAR, 2500);
    s.paso(50);
    CHECK(s.ev.size() == 2 && s.ev[0] == G_SILENCIAR_AVISO && s.ev[1] == G_SILENCIAR_DORMIR);
    s.ev.clear();
    s.pulsar(B_SILENCIAR, 10500);
    s.paso(50);
    CHECK(s.contar(G_REINICIAR) == 1 && s.contar(G_SILENCIAR_DORMIR) == 0 && s.contar(G_SILENCIAR_CLIC) == 0);
  }
  {
    pruebaActual = "volumen clic y repetición";
    SimBotones s;
    s.begin();
    s.pulsar(B_VOLMAS, 100);
    s.paso(50);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_VOLMAS);
    s.ev.clear();
    s.pulsar(B_VOLMENOS, 1500);
    s.paso(50);
    CHECK(s.contar(G_VOLMENOS) >= 4 && s.contar(G_VOLMENOS) == (int)s.ev.size());
  }
  {
    pruebaActual = "combinación VOL+ y VOL− (Wi-Fi)";
    SimBotones s;
    s.begin();
    s.abajo(B_VOLMAS);
    s.paso(60);
    s.abajo(B_VOLMENOS);
    s.paso(3200);
    s.arriba(B_VOLMAS);
    s.arriba(B_VOLMENOS);
    s.paso(100);
    CHECK(s.contar(G_COMBO_WIFI) == 1);
    CHECK(s.contar(G_VOLMAS) == 0 && s.contar(G_VOLMENOS) == 0);
  }
  {
    pruebaActual = "HABLAR mantenido + VOL+ (demo) cancela la escucha";
    SimBotones s;
    s.begin();
    s.abajo(B_HABLAR);
    s.paso(800);
    s.abajo(B_VOLMAS);
    s.paso(3200);
    s.arriba(B_HABLAR);
    s.arriba(B_VOLMAS);
    s.paso(500);
    CHECK(s.contar(G_HABLAR_INICIO) == 1 && s.contar(G_HABLAR_CANCELA) == 1);
    CHECK(s.contar(G_COMBO_DEMO) == 1 && s.contar(G_HABLAR_FIN) == 0 && s.contar(G_VOLMAS) == 0);
  }
  {
    pruebaActual = "combinación soltada antes de 3 s no hace nada";
    SimBotones s;
    s.begin();
    s.abajo(B_HABLAR);
    s.abajo(B_SILENCIAR);
    s.paso(1500);
    s.arriba(B_HABLAR);
    s.arriba(B_SILENCIAR);
    s.paso(600);
    CHECK(s.ev.empty());
    s.abajo(B_HABLAR);
    s.abajo(B_SILENCIAR);
    s.paso(3100);
    s.arriba(B_HABLAR);
    s.arriba(B_SILENCIAR);
    s.paso(600);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_COMBO_CALIBRAR);
  }
  {
    pruebaActual = "toque y toque largo";
    SimBotones s;
    s.begin();
    s.pulsar(B_TOQUE, 200);
    s.paso(50);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_TOQUE);
    s.ev.clear();
    s.pulsar(B_TOQUE, 2200);
    s.paso(50);
    CHECK(s.contar(G_TOQUE_LARGO) == 2 && s.contar(G_TOQUE) == 0);
  }
  {
    pruebaActual = "valores de fábrica (VOL− al encender)";
    SimBotones s;
    s.begin(1 << B_VOLMENOS);
    s.paso(3100);
    s.arriba(B_VOLMENOS);
    s.paso(200);
    CHECK(s.ev.size() == 1 && s.ev[0] == G_FABRICA);
    SimBotones s2;
    s2.begin(1 << B_VOLMENOS);
    s2.paso(1000);
    s2.arriba(B_VOLMENOS);
    s2.paso(500);
    CHECK(s2.ev.empty());
  }
}

// ---------------------------------------------------------------------------
struct SimApp {
  App a;
  uint32_t t = 0;
  std::vector<std::string> lineas;
  std::vector<Sonido> sonidos;
  std::vector<Frase> frases;
  std::vector<Accion> acciones;
  void begin(Ajustes aj = Ajustes(), bool sim = false) {
    a.begin(t, aj, sim);
    vaciar();
  }
  void vaciar() {
    char b[160];
    while (a.sacarLinea(b, sizeof(b))) lineas.push_back(b);
    Sonido s;
    while (a.sacarSonido(s)) sonidos.push_back(s);
    Frase f;
    while (a.sacarFrase(f)) frases.push_back(f);
    Accion ac;
    while (a.sacarAccion(ac)) acciones.push_back(ac);
  }
  void limpiar() {
    lineas.clear();
    sonidos.clear();
    frases.clear();
    acciones.clear();
  }
  // Avanza el tiempo; si latido=true, la PC manda un latido cada 2 s
  void paso(uint32_t ms, bool latido = true) {
    for (uint32_t k = 0; k < ms; k += 100) {
      t += 100;
      if (latido && t % 2000 == 0) pc("{\"t\":\"latido\"}");
      a.tick(t);
      vaciar();
    }
  }
  void pc(const char *json) {
    MsgPC m;
    parsearLinea(json, m);
    a.mensaje(m, t);
    vaciar();
  }
  void gesto(Gesto g) {
    a.gesto({g, t});
    vaciar();
  }
  void voz(Comando c, float conf = 0.95f) {
    a.voz(c, conf, t);
    vaciar();
  }
  bool hayLinea(const char *sub) const {
    for (auto &l : lineas)
      if (l.find(sub) != std::string::npos) return true;
    return false;
  }
  bool haySonido(Sonido s) const {
    for (auto x : sonidos)
      if (x == s) return true;
    return false;
  }
  bool hayFrase(Frase f) const {
    for (auto x : frases)
      if (x == f) return true;
    return false;
  }
  bool hayAccion(Accion x) const {
    for (auto y : acciones)
      if (y == x) return true;
    return false;
  }
  Expr expr() const { return a.vista().expr; }
};

static void pruebasApp() {
  {
    pruebaActual = "arranque y espera de la PC";
    SimApp s;
    s.a.begin(0, Ajustes(), false);
    s.vaciar();
    CHECK(s.hayLinea("\"t\":\"hola\""));
    CHECK(s.haySonido(S_ARRANQUE));
    CHECK(s.expr() == E_ARRANQUE);
    s.paso(2200, false);
    CHECK(s.expr() == E_SIN_CONEXION);
  }
  {
    pruebaActual = "fatiga sube, propuesta y pausa de 5 min";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":20,\"estado\":\"monitoreo\"}");
    CHECK(s.expr() == E_NORMAL);
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":45,\"estado\":\"precaución\"}");
    CHECK(s.expr() == E_CANSADO && s.a.propuesta() && s.haySonido(S_AVISO));
    s.pc("{\"t\":\"estado\",\"nivel\":70,\"estado\":\"alerta\"}");
    CHECK(s.expr() == E_ALERTA && s.haySonido(S_ALERTA));
    CHECK(s.a.vista().halo.modo == H_PULSO);
    s.limpiar();
    s.gesto(G_HABLAR_CLIC);  // acepta la propuesta
    CHECK(s.a.enPausa() && s.expr() == E_PAUSA);
    CHECK(s.hayLinea("{\"t\":\"pausa\",\"seg\":300}"));
    CHECK(!strcmp(s.a.vista().inf, "5:00"));
    CHECK(s.a.vista().halo.modo == H_RESPIRA && s.a.vista().halo.g == 255);
    s.pc("{\"t\":\"estado\",\"nivel\":90,\"estado\":\"critico\"}");  // durante la pausa no se avisa
    CHECK(s.expr() == E_PAUSA && !s.haySonido(S_CRITICO));
    s.limpiar();
    s.paso(300000);
    CHECK(!s.a.enPausa() && s.haySonido(S_PAUSA_FIN));
    CHECK(s.hayLinea("{\"t\":\"pausa\",\"seg\":0}"));
    CHECK(s.expr() == E_FELIZ);
  }
  {
    pruebaActual = "doble clic inicia y cancela la pausa";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.gesto(G_HABLAR_DOBLE);
    CHECK(s.a.enPausa());
    s.paso(10000);
    s.gesto(G_HABLAR_DOBLE);
    CHECK(!s.a.enPausa());
  }
  {
    pruebaActual = "silencio: sin sonidos pero la cara sí avisa";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.gesto(G_SILENCIAR_CLIC);
    CHECK(s.a.silencio() && s.a.vista().silencio);
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":90}");
    CHECK(s.expr() == E_CRITICO && s.sonidos.empty());
    s.gesto(G_SILENCIAR_CLIC);
    CHECK(!s.a.silencio() && s.haySonido(S_BIP));
  }
  {
    pruebaActual = "modo dormir y despertar";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.gesto(G_SILENCIAR_DORMIR);
    CHECK(s.a.dormido() && s.expr() == E_DORMIDO && !s.a.vista().pantalla);
    CHECK(s.a.vista().halo.modo == H_APAGADO && s.a.vista().halo.brillo == 0);
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":75}");
    CHECK(s.sonidos.empty() && s.expr() == E_DORMIDO);
    uint8_t vol = s.a.volumenEfectivo();
    s.paso(5000);
    s.gesto(G_VOLMAS);  // cualquier botón despierta, sin cambiar el volumen
    CHECK(!s.a.dormido() && s.a.volumenEfectivo() == vol);
  }
  {
    pruebaActual = "volumen y límites con la PC";
    SimApp s;
    s.begin();
    s.paso(2500);
    for (int i = 0; i < 6; i++) s.gesto(G_VOLMAS);
    CHECK(s.a.volumenEfectivo() == 10);
    s.pc("{\"t\":\"fuente\",\"pc\":true}");
    CHECK(s.a.volumenEfectivo() == App::VOL_MAX_PC);
    CHECK(s.a.vista().halo.brillo <= App::BRILLO_MAX_PC);
    for (int i = 0; i < 3; i++) s.gesto(G_VOLMAS);
    CHECK(s.a.volumenEfectivo() == App::VOL_MAX_PC);
    s.limpiar();
    s.paso(3200);
    CHECK(s.hayAccion(A_GUARDAR));
    for (int i = 0; i < 12; i++) s.gesto(G_VOLMENOS);
    CHECK(s.a.volumenEfectivo() == 0);
  }
  {
    pruebaActual = "comandos de voz";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    bool halo = s.a.ajustes().haloOn;
    s.voz(C_LUZ);
    CHECK(s.a.ajustes().haloOn != halo);
    CHECK(s.hayLinea("{\"t\":\"comando\",\"cmd\":\"luz\",\"conf\":0.95}"));
    s.voz(C_ESTOY_BIEN);
    s.paso(3000);  // deja pasar el mensaje «Avisos en pausa»
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":70}");
    CHECK(!s.a.propuesta() && !s.haySonido(S_ALERTA) && s.expr() == E_ALERTA);
    s.voz(C_PAUSA, 0.4f);  // poca confianza: no se obedece
    CHECK(!s.a.enPausa() && s.expr() == E_CONFUNDIDO);
    CHECK(s.hayLinea("\"cmd\":\"desconocido\""));
    s.voz(C_PAUSA);
    CHECK(s.a.enPausa());
    s.voz(C_CANCELA);
    CHECK(!s.a.enPausa());
    s.voz(C_CUANTO);
    CHECK(strstr(s.a.vista().inf, "Llevas") != nullptr);
    std::string ultima = s.a.ultimaFrase();
    s.voz(C_REPITE);
    CHECK(ultima == s.a.vista().inf);
  }
  {
    pruebaActual = "hablar: escuchar, pensar y no entender";
    SimApp s;
    s.begin(Ajustes(), true);
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.gesto(G_HABLAR_INICIO);
    CHECK(s.expr() == E_ESCUCHANDO && s.hayAccion(A_ESCUCHAR_INICIO) && s.haySonido(S_ESCUCHA));
    s.gesto(G_HABLAR_FIN);
    CHECK(s.expr() == E_PENSANDO && s.hayAccion(A_ESCUCHAR_FIN));
    s.paso(1600);
    CHECK(s.expr() == E_CONFUNDIDO);
    s.gesto(G_HABLAR_INICIO);
    s.gesto(G_HABLAR_FIN);
    s.pc("{\"t\":\"voz\",\"cmd\":\"pausa\",\"conf\":0.9}");
    CHECK(s.a.enPausa());
  }
  {
    pruebaActual = "hablar con la PC reconociendo: «pensando» espera más y la respuesta llega";
    SimApp s;
    s.begin(Ajustes(), true);
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.a.esperaPensar(6500);
    s.gesto(G_HABLAR_INICIO);
    s.gesto(G_HABLAR_FIN);
    s.paso(1600);
    CHECK(s.expr() == E_PENSANDO);  // con 1.5 s ya diría «No te entendí»
    s.pc("{\"t\":\"voz\",\"cmd\":\"pausa\",\"conf\":0.97,\"pc\":1,\"id\":1}");
    CHECK(s.a.enPausa());
    s.a.esperaPensar(0);  // sin PC: vuelve a 1.5 s
    s.pc("{\"t\":\"voz\",\"cmd\":\"cancela\"}");
    s.gesto(G_HABLAR_INICIO);
    s.gesto(G_HABLAR_FIN);
    s.paso(1600);
    CHECK(s.expr() == E_CONFUNDIDO);
  }
  {
    pruebaActual = "hablar con la PC: sin respuesta, a los 6.5 s «No te entendí»";
    SimApp s;
    s.begin(Ajustes(), true);
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.a.esperaPensar(6500);
    s.gesto(G_HABLAR_INICIO);
    s.gesto(G_HABLAR_FIN);
    s.paso(6000);
    CHECK(s.expr() == E_PENSANDO);
    s.paso(700);
    CHECK(s.expr() == E_CONFUNDIDO);
  }
  {
    pruebaActual = "latido: sin conexión a los 6 s; atajos de texto no lo exigen";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    CHECK(s.a.conectado(s.t));
    s.paso(7000, false);
    CHECK(s.expr() == E_SIN_CONEXION);
    s.pc("n 50");
    s.paso(20000, false);
    CHECK(s.expr() == E_CANSADO);
  }
  {
    pruebaActual = "latidos hacia la PC";
    SimApp s;
    s.begin();
    s.paso(5000, false);
    CHECK(!s.hayLinea("\"t\":\"latido\""));
    s.pc("{\"t\":\"latido\"}");
    s.paso(4100, false);
    CHECK(s.hayLinea("\"t\":\"latido\",\"up\""));
  }
  {
    pruebaActual = "crítico repite el aviso cada 20 s";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":95}");
    s.limpiar();
    s.paso(41000);
    int n = 0;
    for (auto x : s.sonidos) n += x == S_CRITICO;
    CHECK(n == 2);
  }
  {
    pruebaActual = "demo recorre los estados";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.gesto(G_COMBO_DEMO);
    CHECK(s.a.demo() && !strcmp(s.a.vista().sup, "DEMO") && s.expr() == E_NORMAL);
    s.paso(4100);
    CHECK(s.expr() == E_CANSADO);
    s.paso(4000);
    CHECK(s.expr() == E_ALERTA);
    s.gesto(G_COMBO_DEMO);
    CHECK(!s.a.demo());
  }
  {
    pruebaActual = "calibración";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.gesto(G_COMBO_CALIBRAR);
    CHECK(s.a.calibrando() && s.expr() == E_CALIBRANDO && s.hayLinea("{\"t\":\"calibrar\",\"seg\":30}"));
    s.paso(10000);
    CHECK(s.a.vista().restanteSeg == 20);
    s.pc("{\"t\":\"config\",\"calibrado\":true}");
    CHECK(!s.a.calibrando() && s.expr() == E_FELIZ);
  }
  {
    pruebaActual = "toque: halo y brillo";
    SimApp s;
    Ajustes aj;
    aj.haloOn = true;
    aj.brilloIdx = 0;
    s.begin(aj);
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    CHECK(s.a.vista().halo.modo == H_FIJO && s.a.vista().halo.brillo == 38);
    s.gesto(G_TOQUE_LARGO);
    CHECK(s.a.vista().halo.brillo == 102);
    s.gesto(G_TOQUE);
    CHECK(s.a.vista().halo.modo == H_APAGADO);
    s.pc("{\"t\":\"estado\",\"nivel\":90}");  // con la luz apagada, las alertas sí se ven
    CHECK(s.a.vista().halo.modo == H_PULSO && s.a.vista().halo.brillo == 38);
  }
  {
    pruebaActual = "valores de fábrica";
    SimApp s;
    Ajustes aj;
    aj.volumen = 2;
    aj.haloOn = false;
    s.begin(aj);
    s.gesto(G_FABRICA);
    CHECK(s.a.ajustes().volumen == 6 && s.a.ajustes().haloOn && s.hayAccion(A_GUARDAR));
  }
  {
    pruebaActual = "rostro ausente";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.pc("{\"t\":\"rostro\",\"presente\":false}");
    CHECK(s.expr() == E_BUSCANDO);
    s.pc("rostro 1");
    CHECK(s.expr() == E_NORMAL);
  }
}

// ---------------------------------------------------------------------------
static void pruebasProtocolo() {
  pruebaActual = "protocolo";
  MsgPC m;
  CHECK(parsearLinea("{\"t\":\"estado\",\"nivel\":150,\"estado\":\"precaución\",\"perclos\":0.31,\"bostezos\":2,\"sesion\":600}", m));
  CHECK(m.tipo == M_ESTADO && m.nivel == 100 && m.estado == N_PRECAUCION && m.bostezos == 2 && m.sesionSeg == 600);
  CHECK(m.perclos > 0.30f && m.perclos < 0.32f);
  CHECK(parsearLinea("{\"t\":\"estado\",\"nivel\":82}", m) && m.estado == N_CRITICO);
  CHECK(!parsearLinea("{\"t\":\"estado\",\"nivel\":", m) && m.tipo == M_INVALIDO);
  CHECK(!parsearLinea("hola mundo", m));
  CHECK(parsearLinea("n 63", m) && m.tipo == M_ESTADO && m.estado == N_ALERTA && m.manual);
  CHECK(parsearLinea("voz estoy bien", m) && m.cmd == C_ESTOY_BIEN);
  CHECK(parsearLinea("voz ¿Cuánto llevo?", m) && m.cmd == C_CUANTO);
  CHECK(parsearLinea("voz Sí", m) && m.cmd == C_SI);
  CHECK(parsearLinea("voz abracadabra", m) && m.cmd == C_DESCONOCIDO);
  CHECK(parsearLinea("{\"t\":\"voz\",\"cmd\":\"luz\",\"conf\":0.7}", m) && m.cmd == C_LUZ && m.conf > 0.69f);
  CHECK(parsearLinea("fuente pc", m) && m.tipo == M_FUENTE && m.fuentePC);
  CHECK(parsearLinea("ayuda", m) && m.tipo == M_AYUDA);
  char b[128];
  msgComando(b, sizeof(b), C_ESTOY_BIEN, 0.937f);
  CHECK(!strcmp(b, "{\"t\":\"comando\",\"cmd\":\"estoy_bien\",\"conf\":0.94}"));
  msgBoton(b, sizeof(b), G_HABLAR_DOBLE);
  CHECK(!strcmp(b, "{\"t\":\"boton\",\"id\":\"hablar\",\"gesto\":\"doble\"}"));
  msgBoton(b, sizeof(b), G_COMBO_WIFI);
  CHECK(!strcmp(b, "{\"t\":\"boton\",\"id\":\"combo\",\"gesto\":\"wifi\"}"));
  CHECK(nivelDesdeNumero(34) == N_MONITOREO && nivelDesdeNumero(35) == N_PRECAUCION);
  CHECK(nivelDesdeNumero(60) == N_ALERTA && nivelDesdeNumero(80) == N_CRITICO);
}

static void pruebasSonidoHalo() {
  {
    pruebaActual = "sonidos";
    Reproductor r;
    uint16_t f;
    r.tocar(S_BIP, 0);
    CHECK(r.tick(0, f) && f == 1800);
    CHECK(!r.tick(30, f) && f == 1800);
    CHECK(r.tick(61, f) && f == 0 && !r.sonando());
    r.tocar(S_ENTENDI, 100);
    r.tick(100, f);
    r.tocar(S_CRITICO, 120);  // más importante: reemplaza
    r.tick(120, f);
    CHECK(f == 1600 && r.actual() == S_CRITICO);
    r.tocar(S_BIP, 130);  // menos importante: espera su turno
    CHECK(r.actual() == S_CRITICO);
    uint32_t t = 130;
    bool oyoBip = false;
    for (; t < 3000; t += 10) {
      r.tick(t, f);
      if (f == 1800 && r.actual() == S_BIP) oyoBip = true;
    }
    CHECK(oyoBip && !r.sonando());
  }
  {
    pruebaActual = "halo";
    HaloRender h;
    HaloVista v;
    v.modo = H_FIJO;
    v.r = 255; v.g = 147; v.b = 41;
    v.brillo = 102;
    uint8_t out[16][3];
    for (uint32_t t = 0; t <= 2000; t += 20) h.calcular(v, t, out, 16);
    CHECK(out[0][0] > 20 && out[0][0] < 40);  // gamma(102) ≈ 34
    CHECK(out[5][0] == out[0][0]);
    v.modo = H_APAGADO;
    v.brillo = 0;
    for (uint32_t t = 2000; t <= 4000; t += 20) h.calcular(v, t, out, 16);
    CHECK(out[0][0] == 0 && out[15][1] == 0);
    v.modo = H_GIRA;
    v.r = 40; v.g = 110; v.b = 255;
    v.brillo = 178;
    v.periodo = 1600;
    for (uint32_t t = 4000; t <= 4400; t += 20) h.calcular(v, t, out, 16);
    int encendidos = 0;
    for (int i = 0; i < 16; i++) encendidos += out[i][2] > 40;
    CHECK(encendidos >= 2 && encendidos <= 6);  // una «cola de cometa»
  }
  {
    pruebaActual = "texto con acentos";
    char b[32];
    uint8_t n = utf8aCp437("¿Dónde estás?", b, sizeof(b));
    CHECK(n == 13 && (uint8_t)b[0] == 0xA8 && (uint8_t)b[2] == 0xA2 && (uint8_t)b[10] == 0xA0);
    n = utf8aCp437("Te escucho…", b, sizeof(b));
    CHECK(n == 13 && !strcmp(b + 10, "..."));
  }
}

// 3 dic: frases habladas (voz femenina MBROLA) en los eventos principales
static void pruebasFrases() {
  {
    pruebaActual = "frases: arranque, precaución, crítico, pausa y regreso";
    SimApp s;
    s.a.begin(0, Ajustes(), false);
    s.vaciar();
    CHECK(s.hayFrase(F_HOLA) && s.frases.size() == 1);
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":20}");
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":45}");
    CHECK(s.hayFrase(F_CANSADO) && s.haySonido(S_AVISO));
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":45}");  // el mismo nivel no se repite
    CHECK(s.frases.empty());
    s.pc("{\"t\":\"estado\",\"nivel\":92}");
    CHECK(s.hayFrase(F_DESCANSA) && s.haySonido(S_CRITICO));
    s.limpiar();
    s.paso(21000);  // el crítico se repite con su frase
    CHECK(s.hayFrase(F_DESCANSA));
    s.limpiar();
    s.gesto(G_HABLAR_CLIC);  // acepta la propuesta
    CHECK(s.a.enPausa() && s.hayFrase(F_PAUSA));
    s.limpiar();
    s.paso(300000);
    CHECK(!s.a.enPausa() && s.hayFrase(F_REGRESO));
  }
  {
    pruebaActual = "frases: comandos de voz y «repite»";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.limpiar();
    s.voz(C_LUZ);
    CHECK(s.hayFrase(F_ENTENDIDO));
    s.limpiar();
    s.voz(C_DESCONOCIDO);
    CHECK(s.hayFrase(F_NO_ENTENDI));
    s.limpiar();
    s.voz(C_PAUSA, 0.4f);  // confianza baja = no entendí
    CHECK(s.hayFrase(F_NO_ENTENDI) && !s.a.enPausa());
    s.limpiar();
    s.voz(C_REPITE);
    CHECK(s.hayFrase(F_NO_ENTENDI));
    s.limpiar();
    s.voz(C_PAUSA);
    CHECK(s.a.enPausa() && s.hayFrase(F_PAUSA));
    s.limpiar();
    s.voz(C_SUBE);  // volumen: solo el bip
    CHECK(s.frases.empty() && s.haySonido(S_BIP));
  }
  {
    pruebaActual = "frases: silencio y dormido no hablan";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.pc("{\"t\":\"estado\",\"nivel\":10}");
    s.gesto(G_SILENCIAR_CLIC);
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":70}");
    s.voz(C_LUZ);
    CHECK(s.frases.empty());
    s.gesto(G_SILENCIAR_CLIC);
    s.gesto(G_SILENCIAR_DORMIR);
    s.limpiar();
    s.pc("{\"t\":\"estado\",\"nivel\":95}");
    CHECK(s.frases.empty());
  }
  {
    pruebaActual = "frases: la demo habla";
    SimApp s;
    s.begin();
    s.paso(2500);
    s.limpiar();
    s.gesto(G_COMBO_DEMO);
    s.paso(4100);
    CHECK(s.expr() == E_CANSADO && s.hayFrase(F_CANSADO));
    s.limpiar();
    s.paso(8000);
    CHECK(s.expr() == E_CRITICO && s.hayFrase(F_DESCANSA));
  }
  {
    pruebaActual = "frases: nombres iguales a frases_voz.h";
    CHECK(!strcmp(fraseNombre(F_HOLA), "hola") && !strcmp(fraseNombre(F_REGRESO), "regreso"));
#if HAY_FRASES
    for (int f = 1; f < F_TOTAL; f++) {
      bool hay = false;
      for (int i = 0; i < NFRASES; i++) hay = hay || !strcmp(FRASES[i].nombre, fraseNombre((Frase)f));
      CHECK(hay);
    }
#else
    printf("  (aviso: falta desofi_fw/frases_voz.h; no se revisan los nombres)\n");
#endif
  }
}

int main() {
  printf("DESOFÍ · pruebas de la lógica del firmware\n");
  pruebasGestos();
  pruebasApp();
  pruebasFrases();
  pruebasProtocolo();
  pruebasSonidoHalo();
  printf("%d chequeos, %d fallas\n", chequeos, fallas);
  return fallas ? 1 : 0;
}
