"""DESOFÍ · Diálogos: un agente conversacional basado en reglas (7 dic 2026).

Cómo funciona (para la exposición):
  1. Percibe: el texto que entendió el reconocedor (Google en línea o Vosk sin internet).
  2. Normaliza: minúsculas, sin acentos, y quita la palabra de activación («oye DESOFÍ», «hey de Sofi»…).
  3. Clasifica la INTENCIÓN comparando con varias frases de ejemplo por intención (RapidFuzz: parecido
     de palabras, aguanta errores del reconocedor y el orden). Si ninguna pasa del umbral, no contesta.
  4. Responde con una plantilla que usa el ESTADO que DESOFÍ está midiendo (nivel de fatiga, minutos
     frente a la pantalla, parpadeo, bostezos, predicción…). Por eso «¿cómo me ves?» no tiene una respuesta
     fija: depende de lo que la cámara ve en ese momento. Hay varias respuestas por intención para no repetir.
  5. Algunas intenciones disparan acciones (descanso, respiración guiada, Conóceme, entrenar).

Tus propios diálogos: 04_vision/mis_dialogos.json  ({"frases": [...], "respuestas": [...]} por intención)
Prueba sin la app:  python dialogos.py
"""
import datetime as dt
import json
import os
import random
import re
import unicodedata

# palabras de activación y cómo las suele escribir el reconocedor

INTENCIONES = {
    "saludo": {
        "frases": ["hola", "buenos dias", "buenas tardes", "buenas noches", "que tal", "hola como te va", "que onda", "holi"],
        "respuestas": ["¡Hola {nombre}! Aquí estoy, cuidándote.", "¡Hola! Qué gusto escucharte, {nombre}.",
                       "{saludo_hora}, {nombre}. ¿En qué te ayudo?"],
        "anim": "hola"},
    "como_estas": {
        "frases": ["como estas", "como te sientes", "como te va", "todo bien", "como andas", "como estas tu"],
        "respuestas": ["Muy bien, gracias. Llevo {minutos} minutos cuidándote. Tú vas en {nivel}.",
                       "¡Contenta de acompañarte! {estado_corto}", "Bien. Más importante: tú {estado_corto_tu}"],
        "anim": "feliz"},
    "como_me_ves": {
        "frases": ["como me ves", "estoy cansado", "me veo cansado", "que tan cansado estoy", "como estoy",
                   "tengo sueño", "estoy bien", "como me encuentras", "nivel de fatiga"],
        "respuestas": ["{reporte}"],
        "anim": "escanear"},
    "cuanto_llevo": {
        "frases": ["cuanto llevo", "cuanto tiempo llevo", "cuanto tiempo he estado", "desde cuando estoy", "cuantos minutos llevo"],
        "respuestas": ["Llevas {minutos} minutos frente a la pantalla y {sin_descanso} minutos sin descanso.",
                       "{minutos} minutos de sesión. {consejo_descanso}"],
        "anim": "reloj"},
    "hora": {
        "frases": ["que hora es", "que horas son", "dime la hora", "me dices la hora", "tienes la hora", "hora"],
        "respuestas": ["Son las {hora}.", "Ahorita son las {hora}."],
        "anim": "reloj"},
    "fecha": {
        "frases": ["que dia es hoy", "que fecha es", "a cuantos estamos", "que dia es"],
        "respuestas": ["Hoy es {fecha}."],
        "anim": "pensar"},
    "quien_eres": {
        "frases": ["quien eres", "que eres", "como te llamas", "cual es tu nombre", "presentate"],
        "respuestas": ["Soy DESOFÍ, un detector de somnolencia y fatiga. Veo tus ojos, tu boca y tu cabeza, y te aviso antes de que el cansancio te gane.",
                       "Me llamo DESOFÍ. Uso visión por computadora, redes neuronales y lógica difusa para cuidar que no te duermas frente a la pantalla."],
        "anim": "hola"},
    "quien_te_hizo": {
        "frases": ["quien te hizo", "quien te creo", "quien te programo", "quienes son tus creadores", "de donde eres"],
        "respuestas": ["Me hicieron Cristian y Diego, para Sistemas Inteligentes en la UNITEC.",
                       "Mis creadores son Cristian y Diego, estudiantes de Ingeniería en Sistemas de la UNITEC."],
        "anim": "corazon"},
    "que_puedes": {
        "frases": ["que puedes hacer", "que sabes hacer", "ayudame", "para que sirves", "que haces", "que comandos hay"],
        "respuestas": ["Mido tu cansancio con la cámara, te aviso y te propongo descansos. También puedes pedirme la hora, cuánto llevas, una respiración guiada, un chiste, o que aprenda tu cara con «conóceme»."],
        "anim": "pensar"},
    "como_funcionas": {
        "frases": ["como funcionas", "como me detectas", "como sabes que estoy cansado", "como trabajas", "explicame como funcionas"],
        "respuestas": ["Encuentro tu cara con una red neuronal, mido 68 puntos de tu rostro, una red convolucional decide si tus ojos están abiertos y un motor de lógica difusa junta todo: ojos cerrados, parpadeo, bostezos y cabeceos. Ahorita la regla más fuerte es: {regla}."],
        "anim": "engrane"},
    "chiste": {
        "frases": ["cuentame un chiste", "dime un chiste", "hazme reir", "un chiste", "algo gracioso"],
        "respuestas": ["¿Por qué la computadora fue al médico? Porque tenía un virus. Pero tú tranquilo, lo tuyo es solo sueño.",
                       "¿Qué le dijo un ojo al otro? Entre tú y yo hay algo que huele. Por cierto, parpadea más.",
                       "Le pregunté a mi procesador si estaba cansado y me dijo: no, solo estoy en modo ahorro.",
                       "¿Sabes por qué los programadores confunden Halloween con Navidad? Porque 31 en octal es 25 en decimal."],
        "anim": "feliz"},
    "gracias": {
        "frases": ["gracias", "muchas gracias", "te lo agradezco", "eres la mejor", "buen trabajo"],
        "respuestas": ["¡De nada! Para eso estoy.", "Con gusto, {nombre}.", "¡Gracias a ti por cuidarte!"],
        "anim": "corazon"},
    "despedida": {
        "frases": ["adios", "hasta luego", "nos vemos", "bye", "me voy", "buenas noches me voy"],
        "respuestas": ["¡Hasta luego, {nombre}! Descansa bien.", "Nos vemos. Hoy estuviste {minutos} minutos conmigo."],
        "anim": "dormir"},
    "animo": {
        "frases": ["estoy estresado", "estoy triste", "no puedo mas", "estoy aburrido", "dame animos", "motivame"],
        "respuestas": ["Vas muy bien. Un respiro de dos minutos y regresas con todo. ¿Hacemos una respiración guiada?",
                       "Respira. Un paso a la vez. Si quieres, te guío en una respiración de un minuto."],
        "anim": "corazon", "pregunta": True, "si": "respirar"},
    "respirar": {
        "frases": ["vamos a respirar", "respiracion guiada", "ayudame a relajarme", "quiero relajarme", "respiremos", "guia mi respiracion"],
        "respuestas": ["Vamos a respirar juntos. Sigue el círculo de mi pantalla."],
        "accion": "respirar"},
    "descanso": {
        "frases": ["quiero descansar", "necesito un descanso", "dame un descanso", "vamos a descansar", "tomemos un descanso"],
        "respuestas": ["Va. Empieza tu descanso de cinco minutos. Estírate y mira lejos."],
        "accion": "descanso"},
    "consejo": {
        "frases": ["dame un consejo", "que me recomiendas", "como descanso mejor", "tip", "consejo"],
        "respuestas": ["Regla 20-20-20: cada 20 minutos, mira algo a 6 metros durante 20 segundos.",
                       "Toma agua. La deshidratación también cansa.", "Pon la pantalla a la altura de tus ojos y a un brazo de distancia.",
                       "Cada hora, levántate y camina dos minutos."],
        "anim": "pensar"},
    "entrenar": {
        "frases": ["entrenemos", "vamos a entrenar", "entrena", "aprende", "conoceme", "aprende mi cara", "reconoceme"],
        "respuestas": ["¡Va! Abro la sesión guiada para aprender tu cara."],
        "accion": "conoceme"},
    "entrenar_todo": {
        "frases": ["entrena todo", "entrena todos los modelos", "aprende de todo", "entrenamiento completo", "usa todos mis datos"],
        "respuestas": ["¡Va! Entreno todos mis modelos con todo lo que he aprendido de ti."],
        "accion": "todo"},
    "afinar": {
        "frases": ["afina el modelo", "entrena el modelo", "mejora el modelo", "actualiza tu modelo"],
        "respuestas": ["Voy a afinar mi modelo con tus fotos. Tardo uno o dos minutos."],
        "accion": "afinar"},
    "prediccion": {
        "frases": ["cuando me voy a cansar", "cuanto me falta", "voy a cansarme", "prediccion", "cuanto aguanto"],
        "respuestas": ["{prediccion}"],
        "anim": "pensar"},
    "jugar": {
        "frases": ["juguemos", "vamos a jugar", "quiero jugar", "juega conmigo", "duelo de miradas", "un juego"],
        "respuestas": ["¡Va!"],
        "accion": "jugar"},
    "que_haces": {
        "frases": ["que estas haciendo", "que haces ahorita", "estas despierta", "me estas viendo"],
        "respuestas": ["Te estoy cuidando: mido tus ojos, tu boca y tu cabeza. Ahorita vas en {nivel}.", "Aquí, vigilando que no te gane el sueño."],
        "anim": "escanear"},
    "te_quiero": {
        "frases": ["te quiero", "te amo", "eres linda", "me caes bien"],
        "respuestas": ["¡Ay, gracias! Yo te cuido mucho.", "Tú también me caes muy bien, {nombre}."],
        "anim": "corazon"},
}
UMBRAL = 78


def normalizar(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^a-z0-9ñ ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_RE_ACT = re.compile(r"\b(?:(?:oye|hey|ey|hola|ok|okay)\s+)?(?:desofi|de sofi|desofia|de sofia|the sofi|d sofi|sofi|sofia)\b")
_RE_SALUDO = re.compile(r"^(?:hola|buenos dias|buenas tardes|buenas noches|que tal|que onda|hey|oye)\b\s*")


def quitar_activacion(n):
    """Quita «oye/hey/hola DESOFÍ» (como lo escriba el reconocedor: «de Sofi», «Sofía»…) en cualquier parte.
    Devuelve (resto, ¿traía activación?, ¿traía saludo?)."""
    saludo = bool(_RE_SALUDO.match(n))
    m = _RE_ACT.search(n)
    activada = bool(m)
    if m:
        n = (n[:m.start()] + " " + n[m.end():]).strip()
    resto = _RE_SALUDO.sub("", n).strip()
    if resto:  # «hola, ¿cómo estás?» → se contesta lo de «cómo estás» (y se saluda)
        n = resto
    return re.sub(r"\s+", " ", n), activada, saludo


def _parecido(a, b):
    try:
        from rapidfuzz import fuzz
        return max(fuzz.token_set_ratio(a, b) if len(a.split()) > 1 and len(b.split()) > 1 else 0, fuzz.ratio(a, b),
                   100.0 if f" {b} " in f" {a} " else 0.0)
    except ImportError:
        import difflib
        return 100.0 * difflib.SequenceMatcher(None, a, b).ratio()


class Dialogos:
    def __init__(self, ruta_propios="mis_dialogos.json"):
        self.intenciones = json.loads(json.dumps(INTENCIONES))
        self.ruta = ruta_propios
        self.ultima = {}
        self.pendiente = None  # intención que hizo una pregunta (para el «sí» de la respuesta)
        if os.path.exists(ruta_propios):
            try:
                with open(ruta_propios, encoding="utf-8") as f:
                    for k, v in json.load(f).items():
                        base = self.intenciones.setdefault(k, {"frases": [], "respuestas": []})
                        base["frases"] = list(dict.fromkeys(base.get("frases", []) + v.get("frases", [])))
                        base["respuestas"] = v.get("respuestas") or base["respuestas"]
            except Exception as e:  # noqa: BLE001
                print(f"Diálogos: no pude leer {ruta_propios}: {e}")

    def clasificar(self, texto):
        n = normalizar(texto)
        n, activada, self.con_saludo = quitar_activacion(n)
        if not n:
            return ("saludo", 100.0, activada) if activada else (None, 0.0, False)
        mejor, puntos, largo = None, 0.0, 0
        for k, it in self.intenciones.items():
            for f in it["frases"]:
                fn = normalizar(f)
                p = _parecido(n, fn)
                if p > puntos or (p == puntos and len(fn) > largo):  # empate: gana la frase más específica
                    mejor, puntos, largo = k, p, len(fn)
        if puntos < (UMBRAL - 8 if activada else UMBRAL):
            return None, puntos, activada
        return mejor, puntos, activada

    def responder(self, intencion, ctx):
        it = self.intenciones[intencion]
        opciones = it["respuestas"]
        i = random.randrange(len(opciones))
        if len(opciones) > 1 and i == self.ultima.get(intencion):
            i = (i + 1) % len(opciones)
        self.ultima[intencion] = i
        try:
            texto = opciones[i].format(**ctx)
        except (KeyError, IndexError, ValueError):
            texto = opciones[i]
        if getattr(self, "con_saludo", False) and intencion not in ("saludo", "despedida"):
            texto = f"¡Hola{', ' + ctx.get('nombre') if ctx.get('nombre') else ''}! " + texto
        return {"texto": texto, "anim": it.get("anim"), "accion": it.get("accion"), "pregunta": bool(it.get("pregunta")),
                "si": it.get("si")}


def contexto(app):
    """Lo que DESOFÍ sabe en este momento, para rellenar las respuestas."""
    ahora = dt.datetime.now()
    v = dict(getattr(app, "vision", {}) or {})
    nivel = getattr(app, "nivel_actual", lambda: "monitoreo")()
    nombres = {"monitoreo": "nivel normal", "precaucion": "precaución", "alerta": "alerta", "critico": "nivel crítico"}
    minutos = int((time_now() - app.t_inicio) / 60) if getattr(app, "t_inicio", None) else 0
    sin_desc = int((time_now() - app.t_ultimo_descanso) / 60) if getattr(app, "t_ultimo_descanso", None) else minutos
    f = float(v.get("fatiga") or 0)
    señales = []
    if v.get("perclos", 0) > 15:
        señales.append(f"tus ojos pasan cerrados el {v['perclos']:.0f} % del tiempo")
    if v.get("dur_parpadeo", 0) > 0.3:
        señales.append("parpadeas más lento que al inicio")
    if v.get("bostezos", 0) >= 1:
        señales.append(f"llevas {v['bostezos']} bostezo{'s' if v['bostezos'] != 1 else ''} en cinco minutos")
    if v.get("ojos_cansados", 0) > 30:
        señales.append("tus párpados están más caídos que tu normal")
    if v.get("cabeceos", 0):
        señales.append("vi un cabeceo")
    if not v.get("rostro"):
        reporte = "Ahorita no veo tu cara. Acércate a la cámara para que pueda revisarte."
    elif f < 35:
        reporte = f"Te veo bien: fatiga de {f:.0f} sobre 100. " + ("Tus ojos se ven despiertos." if not señales else "Ojo: " + señales[0] + ".")
    elif f < 60:
        reporte = f"Te veo un poco cansado, {f:.0f} de 100: " + (", ".join(señales[:2]) or "empiezas a cansarte") + ". Un vaso de agua ayuda."
    elif f < 80:
        reporte = f"Te veo cansado, {f:.0f} de 100: " + (", ".join(señales[:2]) or "hay varias señales") + ". Te recomiendo un descanso ya."
    else:
        reporte = f"Estás en nivel crítico, {f:.0f} de 100. Por favor descansa ahora."
    pred = v.get("prediccion") or {}
    hora = ahora.hour
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    reglas = v.get("reglas") or []
    return {
        "nombre": (app.cfg.get("persona") or "").capitalize(),
        "saludo_hora": "Buenos días" if hora < 12 else "Buenas tardes" if hora < 19 else "Buenas noches",
        "minutos": minutos, "sin_descanso": sin_desc, "nivel": nombres.get(nivel, nivel),
        "estado_corto": "Tú vas muy bien." if f < 35 else "Te noto algo cansado." if f < 60 else "Te noto cansado, ¿descansamos?",
        "estado_corto_tu": "vas muy bien." if f < 35 else "te ves un poco cansado." if f < 60 else "necesitas un descanso.",
        "reporte": reporte,
        "consejo_descanso": "Vas bien." if sin_desc < 40 else "Ya te toca un descanso.",
        "hora": ahora.strftime("%I:%M").lstrip("0") + (" de la mañana" if hora < 12 else " de la tarde" if hora < 19 else " de la noche"),
        "fecha": f"{dias[ahora.weekday()]} {ahora.day} de {meses[ahora.month - 1]}",
        "prediccion": pred.get("texto") or "Todavía no tengo suficientes datos para predecir. Dame un par de minutos.",
        "regla": reglas[0]["texto"] if reglas else "todo en orden, la regla de nivel bajo",
    }


def time_now():
    import time
    return time.time()


if __name__ == "__main__":
    d = Dialogos()
    for t in ["Hola de Sofi cómo estás", "oye desofi qué hora es", "hey de sofi cuéntame un chiste", "entrenemos",
              "vamos a entrenar", "cómo me ves", "quién te hizo", "gracias", "pon música de rock", "desofi"]:
        print(f"{t!r:42s} → {d.clasificar(t)}")
