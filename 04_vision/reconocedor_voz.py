"""DESOFÍ · Reconocimiento de voz en la laptop: Google (en línea) + Vosk (sin internet) + coincidencia difusa.

Cómo funciona (4 dic):
  1. Mientras se mantiene HABLAR, la ESP32 graba con su micrófono INMP441. Al soltar, si la app de la PC
     está escuchando, manda el audio por el mismo USB:
         {"t":"audio","id":N,"sr":16000,"n":muestras,"rms":R,"b64":"<PCM 16 bits, base64>"}
  2. Aquí el audio se normaliza y pasa por DOS motores en paralelo:
       · Google Web Speech API, con la librería SpeechRecognition (Uberi, licencia BSD). Necesita internet.
         Entiende cualquier frase en español de México y devuelve varias alternativas de texto.
       · Vosk (Alpha Cephei, Apache 2.0; basado en Kaldi) con el modelo vosk-model-small-es-0.42 y una
         GRAMÁTICA limitada a las frases de los comandos. Funciona sin internet y tarda ~0.2 s.
  3. El texto se compara con las frases de cada comando usando RapidFuzz (MIT): «ponle pausa»,
     «pausa por favor» o «haz una pausa» → pausa.
  4. Se responde a la ESP32:  {"t":"voz","cmd":"pausa","conf":0.97,"pc":1,"id":N}
     Si la PC no responde en 4.5 s, la ESP32 usa su propio modelo (DS-CNN) como respaldo.

Decisión: si Google entendió texto, manda Google (Vosk solo confirma o desempata). Si Google no está
(sin internet, tarda demasiado o no lo dejamos), manda Vosk. Cada clip se guarda en logs/voz_pc/ con lo
que dijo cada motor: sirve para revisar errores y como datos nuevos para el modelo de la ESP32.

Uso por separado (la app de visión lo usa sola, no hace falta correr esto):
  python reconocedor_voz.py --revisar                       revisa paquetes, modelo de Vosk e internet
  python reconocedor_voz.py --texto "ponle pausa"           prueba solo la coincidencia de texto
  python reconocedor_voz.py --wav clip1.wav clip2.wav       reconoce archivos WAV
  python reconocedor_voz.py --probar D:/DESOFI_datos/dataset_voz --por-clase 3   exactitud de cada motor
  python reconocedor_voz.py --serial COM5                   solo voz con la ESP32 (sin cámara)

Requiere:  pip install SpeechRecognition vosk rapidfuzz  (y el modelo: 05_voz\\9_instalar_voz_pc.bat)
"""
import argparse
import base64
import csv
import json
import os
import re
import threading
import time
import unicodedata
import wave

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
SR = 16000
MODELO_VOSK = "vosk-model-small-es-0.42"
# Kaldi no se lleva bien con rutas que tienen acentos («Desofí»): el modelo vive en C:\DESOFI\modelos
RUTAS_MODELO = [
    os.environ.get("DESOFI_VOSK", ""),
    os.path.join("C:\\DESOFI", "modelos", MODELO_VOSK),
    os.path.join(AQUI, "modelos", MODELO_VOSK),
]

# Comandos del firmware (protocolo.cpp) → frases que la gente dice. Se comparan sin acentos ni signos.
# Las frases de 4 letras o menos (sí, no, luz, sale, sube) solo cuentan si aparecen como palabra completa:
# con parecidos, «pásale» se confundía con «sale» (= sí).
COMANDOS = {
    # «está bien» va aquí a propósito: sin esta frase se parecía a «estoy bien» (84 %) y apagaba los avisos
    "si": ["sí", "si", "claro", "sale", "okey", "ok", "de acuerdo", "afirmativo", "sí por favor", "está bien"],
    "no": ["no", "no gracias", "todavía no", "ahorita no", "negativo", "nel"],
    "pausa": ["pausa", "pon pausa", "ponle pausa", "haz una pausa", "una pausa", "pausa por favor",
              "descanso", "quiero descansar", "tomar un descanso", "necesito un descanso"],
    # 4 dic (prueba en vivo): en la pausa salió natural decir «continúa»; terminar la pausa = cancela
    "cancela": ["cancela", "cancelar", "cancélalo", "cancela la pausa", "ya no", "detente", "alto",
                "continúa", "continuar", "sigue", "seguir", "reanuda", "ya regresé", "ya volví",
                "termina la pausa", "quita la pausa"],
    "estoy_bien": ["estoy bien", "me siento bien", "todo bien", "ando bien", "estoy despierto"],
    "cuanto": ["cuánto llevo", "cuánto tiempo llevo", "cuánto tiempo", "cuánto falta", "cuánto"],
    "repite": ["repite", "repítelo", "repetir", "otra vez", "de nuevo", "qué dijiste"],
    "sube": ["sube", "súbele", "sube el volumen", "más volumen", "más fuerte", "sube volumen"],
    "baja": ["baja", "bájale", "baja el volumen", "menos volumen", "más bajo", "más quedito", "baja volumen"],
    "ayuda": ["ayuda", "ayúdame", "necesito ayuda", "auxilio", "qué puedo decir"],
    "luz": ["luz", "la luz", "prende la luz", "apaga la luz", "enciende la luz", "luces"],
}
UMBRAL_DIFUSO = 80      # 0–100: qué tan parecido debe ser el texto a una frase
CONF_VOSK = 0.60        # sin Google, Vosk decide desde esta confianza (la ESP32 descarta < 0.6)
CONF_VOSK_ESTRICTA = 0.85  # si Google no oyó palabras, Vosk necesita estar muy seguro
RMS_SILENCIO = 100      # rms del micrófono (escala de la ESP32): por debajo es silencio


# ---------------------------------------------------------------- coincidencia de texto
def normalizar(texto):
    """minúsculas, sin acentos ni signos: «¿Cuánto llevo?» → «cuanto llevo»."""
    t = unicodedata.normalize("NFD", str(texto).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^a-z0-9ñ ]+", " ", t.replace("[unk]", " "))
    return re.sub(r"\s+", " ", t).strip()


try:  # RapidFuzz (rápido) → fuzzywuzzy (el del ejemplo del profe) → difflib (viene con Python)
    from rapidfuzz import fuzz as _fuzz
    MOTOR_DIFUSO = "rapidfuzz"
except ImportError:
    try:
        from fuzzywuzzy import fuzz as _fuzz
        MOTOR_DIFUSO = "fuzzywuzzy"
    except ImportError:
        _fuzz = None
        MOTOR_DIFUSO = "difflib"


def _ratio(a, b):
    if _fuzz:
        return float(_fuzz.ratio(a, b))
    import difflib
    return 100.0 * difflib.SequenceMatcher(None, a, b).ratio()


def _partial(a, b):
    """Qué tanto se parece la frase b al mejor pedazo de a (para «oye ponle pausa porfa»)."""
    if _fuzz:
        return float(_fuzz.partial_ratio(a, b))
    import difflib
    if len(a) < len(b):
        a, b = b, a
    n = len(b)
    return max((100.0 * difflib.SequenceMatcher(None, a[i:i + n], b).ratio() for i in range(len(a) - n + 1)), default=0.0)


FRASES = [(cmd, normalizar(f)) for cmd, lista in COMANDOS.items() for f in lista]


def texto_a_comando(texto):
    """Devuelve (comando, puntaje 0–100, frase) o (None, 0, "") si el texto no se parece a ningún comando."""
    t = normalizar(texto)
    if not t:
        return None, 0.0, ""
    mejor = (None, 0.0, "")
    palabras = f" {t} "
    for cmd, f in FRASES:
        if t == f:
            p = 100.0
        elif f" {f} " in palabras:  # la frase completa dentro de algo más largo
            p = 92.0 + min(len(f), 7)  # entre más larga la frase encontrada, más confiable
        elif len(f) <= 4:  # «sí», «no», «luz», «sale», «sube»: nada de parecidos, solo la palabra exacta
            p = 0.0
        else:
            p = _ratio(t, f)
            if len(t) > len(f) + 2 and len(f) >= 5:
                p = max(p, _partial(t, f) - 5)  # un poco menos que la frase exacta
        if p > mejor[1] or (p == mejor[1] and p > 0 and len(f) > len(mejor[2])):
            mejor = (cmd, p, f)
    return mejor if mejor[1] >= UMBRAL_DIFUSO else (None, mejor[1], mejor[2])


# ---------------------------------------------------------------- audio
def pcm_desde_b64(b64):
    """Tolera pedazos perdidos en el USB (4 dic: llegaron 23528 de 23552 muestras): quita caracteres raros,
    completa el relleno «=» y deja un número par de bytes en vez de fallar."""
    t = re.sub(r"[^A-Za-z0-9+/]", "", str(b64))
    if len(t) % 4 == 1:  # un carácter suelto no forma ningún byte
        t = t[:-1]
    t += "=" * (-len(t) % 4)
    datos = base64.b64decode(t) if t else b""
    datos = datos[: len(datos) - len(datos) % 2]
    return np.frombuffer(datos, dtype="<i2").astype(np.int16)


def rms_de(pcm):
    return float(np.sqrt(np.mean(pcm.astype(np.float64) ** 2))) if len(pcm) else 0.0


def preparar_audio(pcm, sr=SR):
    """Quita la componente de DC, normaliza el volumen (máx. ×20) y agrega 0.25 s de silencio a cada lado:
    a Google y a Vosk les cuesta una palabra que empieza o termina pegada al borde del audio."""
    x = pcm.astype(np.float32)
    if not len(x):
        return pcm
    x -= x.mean()
    pico = float(np.max(np.abs(x))) or 1.0
    x *= min(20.0, 0.7 * 32767 / pico)
    borde = np.zeros(int(0.25 * sr), np.float32)
    return np.clip(np.concatenate([borde, x, borde]), -32768, 32767).astype(np.int16)


def leer_wav(ruta):
    with wave.open(ruta, "rb") as w:
        sr, canales, ancho, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        datos = w.readframes(n)
    if ancho != 2:
        raise ValueError(f"{ruta}: solo WAV de 16 bits")
    x = np.frombuffer(datos, dtype="<i2").astype(np.float32)
    if canales > 1:
        x = x.reshape(-1, canales).mean(axis=1)
    if sr != SR:  # remuestreo simple (lineal); los clips de DESOFÍ ya vienen a 16 kHz
        t_nuevo = np.arange(int(len(x) * SR / sr)) * (sr / SR)
        x = np.interp(t_nuevo, np.arange(len(x)), x)
    return x.astype(np.int16)


def guardar_wav(ruta, pcm, sr=SR):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.astype("<i2").tobytes())


# ---------------------------------------------------------------- reconocedor
class Reconocedor:
    """modo: auto (Google + Vosk, lo que haya) · google · vosk · off."""

    def __init__(self, modo="auto", modelo_vosk=None, idioma="es-MX", espera_google=3.2,
                 carpeta_clips=os.path.join(AQUI, "logs", "voz_pc"), log=print):
        self.modo, self.idioma, self.espera_google, self.log = modo, idioma, espera_google, log
        self.carpeta_clips = carpeta_clips
        self.vosk_modelo, self.gramatica, self.sr_mod, self.google = None, None, None, None
        self.ruta_modelo, self.faltan_en_vosk = None, []
        self._google_pausa_hasta = 0.0
        self._lentos = 0
        self._candado_csv = threading.Lock()
        self.avisos = []
        if modo in ("auto", "vosk"):
            self._cargar_vosk(modelo_vosk)
        if modo in ("auto", "google"):
            try:
                import speech_recognition as sr_mod
                self.sr_mod = sr_mod
                self.google = sr_mod.Recognizer()
                self.google.operation_timeout = espera_google + 0.5
            except ImportError:
                self.avisos.append("Google: falta la librería SpeechRecognition (05_voz\\9_instalar_voz_pc.bat)")

    def _cargar_vosk(self, ruta):
        try:
            import vosk
        except ImportError:
            self.avisos.append("Vosk: falta la librería vosk (05_voz\\9_instalar_voz_pc.bat)")
            return
        ruta = next((r for r in [ruta] + RUTAS_MODELO if r and os.path.isdir(r)), None)
        if not ruta:
            self.avisos.append(f"Vosk: no encuentro el modelo {MODELO_VOSK} en C:\\DESOFI\\modelos (05_voz\\9_instalar_voz_pc.bat)")
            return
        try:
            vosk.SetLogLevel(-1)
            self.vosk_modelo = vosk.Model(ruta)
        except Exception as e:  # noqa: BLE001
            self.avisos.append(f"Vosk: no pude abrir el modelo en {ruta}: {e}")
            return
        self.ruta_modelo = ruta
        buscar = getattr(self.vosk_modelo, "vosk_model_find_word", None) or getattr(self.vosk_modelo, "find_word", None)
        # 4 dic: «si» y «sí» suenan igual. Con las dos en la gramática, Vosk repartía la confianza 50/50 y TODOS
        # los «sí» salían con 0.50 (se descartaban por < 0.6). Se deja una sola forma por frase: la que lleva acento.
        unicas = {}
        for lista in COMANDOS.values():
            for f in lista:
                f = f.lower()
                faltan = [p for p in f.split() if buscar and buscar(p) < 0]
                if faltan:
                    self.faltan_en_vosk += faltan
                    continue
                clave = normalizar(f)
                if clave not in unicas or f != clave:
                    unicas[clave] = f
        frases = list(unicas.values())
        # «[unk]» absorbe lo que no es comando: sin él, Vosk forzaría cualquier ruido a la frase más parecida
        self.gramatica = json.dumps(sorted(set(frases)) + ["[unk]"], ensure_ascii=False)

    # ---------- estado
    @property
    def hay_vosk(self):
        return self.vosk_modelo is not None

    @property
    def hay_google(self):
        return self.google is not None

    @property
    def disponible(self):
        return self.hay_vosk or self.hay_google

    def describir(self):
        m = []
        if self.hay_google:
            m.append(f"Google ({self.idioma}, en línea)")
        if self.hay_vosk:
            m.append(f"Vosk ({os.path.basename(self.ruta_modelo)}, sin internet)")
        return " + ".join(m) + f" · coincidencia: {MOTOR_DIFUSO}" if m else "ninguno"

    # ---------- motores
    def _vosk(self, pcm):
        """→ (texto, confianza 0–1)."""
        import vosk
        rec = vosk.KaldiRecognizer(self.vosk_modelo, SR, self.gramatica)
        rec.SetWords(True)
        rec.AcceptWaveform(pcm.tobytes())
        res = json.loads(rec.FinalResult())
        palabras = [w for w in res.get("result", []) if w.get("word") != "[unk]"]
        texto = " ".join(w["word"] for w in palabras)
        conf = float(np.mean([w.get("conf", 0.0) for w in palabras])) if palabras else 0.0
        return texto, conf

    def _google(self, pcm, salida):
        """Llena salida["alts"] (lista de textos) o salida["error"] ("nada" | "sin_internet: …")."""
        try:
            audio = self.sr_mod.AudioData(pcm.tobytes(), SR, 2)
            res = self.google.recognize_google(audio, language=self.idioma, show_all=True)
            alts = [a.get("transcript", "") for a in res.get("alternative", [])] if isinstance(res, dict) else []
            if alts:
                salida["alts"] = alts
            else:
                salida["error"] = "nada"
        except self.sr_mod.UnknownValueError:
            salida["error"] = "nada"  # Google contestó, pero no oyó palabras
        except self.sr_mod.RequestError as e:
            salida["error"] = f"sin_internet: {e}"
        except Exception as e:  # noqa: BLE001  (tiempo agotado leyendo la respuesta, etc.)
            salida["error"] = f"sin_internet: {type(e).__name__} {e}"

    def google_activo(self):
        return self.hay_google and time.time() >= self._google_pausa_hasta

    # ---------- decisión
    def reconocer(self, pcm, rms=None, guardar=True, etiqueta=""):
        """pcm: int16 a 16 kHz tal como llega de la ESP32. Devuelve un dict con cmd, conf, motor y los detalles."""
        t0 = time.time()
        rms = rms_de(pcm) if rms is None else float(rms)
        r = {"cmd": "desconocido", "conf": 0.0, "motor": "-", "google": None, "google_cmd": None, "google_error": None,
             "vosk": None, "vosk_conf": 0.0, "vosk_cmd": None, "rms": round(rms), "seg": round(len(pcm) / SR, 2)}
        if len(pcm) < SR * 0.15 or rms < RMS_SILENCIO:
            r.update(cmd="silencio", conf=0.9, motor="rms")
            return self._terminar(r, pcm, t0, guardar, etiqueta)
        x = preparar_audio(pcm)

        salida_g, hilo = {}, None
        if self.google_activo():
            hilo = threading.Thread(target=self._google, args=(x, salida_g), daemon=True)
            hilo.start()
        if self.hay_vosk:
            try:
                r["vosk"], r["vosk_conf"] = self._vosk(x)
                r["vosk_conf"] = round(r["vosk_conf"], 3)
                r["vosk_cmd"] = texto_a_comando(r["vosk"])[0]
            except Exception as e:  # noqa: BLE001
                r["vosk"] = f"(error: {e})"
        if hilo:
            hilo.join(max(0.1, self.espera_google - (time.time() - t0)))
            if hilo.is_alive():
                salida_g["error"] = "lento"
                self._lentos += 1
                if self._lentos >= 2:  # dos veces seguidas: la red está lenta, 30 s solo con Vosk
                    self._google_pausa_hasta = time.time() + 30
                    self.log("  (Google está tardando: 30 s solo con Vosk)")
            else:
                self._lentos = 0
            err = salida_g.get("error")
            if err and err.startswith("sin_internet"):
                self._google_pausa_hasta = time.time() + 30
                self.log("  (Google sin conexión: 30 s solo con Vosk) " + err[len("sin_internet: "):][:80])
            r["google_error"] = err
            alts = salida_g.get("alts") or []
            if alts:
                r["google"] = alts[0]
                for a in alts:  # la primera alternativa que sea un comando
                    c = texto_a_comando(a)[0]
                    if c:
                        r["google"], r["google_cmd"] = a, c
                        break
        r.update(self._decidir(r))
        return self._terminar(r, pcm, t0, guardar, etiqueta)

    def _decidir(self, r):
        g, gc, vc, vconf = r["google"], r["google_cmd"], r["vosk_cmd"], r["vosk_conf"]
        if g is not None:  # Google sí entendió palabras: es el que manda
            if gc:
                return {"cmd": gc, "conf": 0.97 if gc == vc else 0.9, "motor": "google+vosk" if gc == vc else "google"}
            # Google oyó otra cosa. Solo si Vosk está muy seguro y lo que oyó Google se le parece, gana Vosk.
            if vc and vconf >= 0.9 and _ratio(normalizar(g), normalizar(r["vosk"])) >= 60:
                return {"cmd": vc, "conf": 0.75, "motor": "vosk (google dudoso)"}
            return {"cmd": "desconocido", "conf": 0.9, "motor": "google"}
        minimo = CONF_VOSK_ESTRICTA if r["google_error"] == "nada" else CONF_VOSK
        if vc and vconf >= minimo:
            return {"cmd": vc, "conf": round(max(0.6, vconf), 2), "motor": "vosk"}
        if not r["vosk"] and r["google_error"] == "nada" and r["rms"] < 400:
            return {"cmd": "silencio", "conf": 0.9, "motor": "nadie oyó palabras"}
        return {"cmd": "desconocido", "conf": 0.9, "motor": "vosk" if self.hay_vosk else "-"}

    def _terminar(self, r, pcm, t0, guardar, etiqueta):
        r["ms"] = int((time.time() - t0) * 1000)
        if guardar and self.carpeta_clips:
            try:
                os.makedirs(self.carpeta_clips, exist_ok=True)
                base = time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}_{r['cmd']}"
                guardar_wav(os.path.join(self.carpeta_clips, base + ".wav"), pcm)
                ruta_csv = os.path.join(self.carpeta_clips, "voz_pc.csv")
                with self._candado_csv:
                    nuevo = not os.path.exists(ruta_csv)
                    with open(ruta_csv, "a", newline="", encoding="utf-8") as f:
                        w = csv.writer(f)
                        if nuevo:
                            w.writerow(["archivo", "etiqueta", "seg", "rms", "google", "google_cmd", "google_error",
                                        "vosk", "vosk_conf", "vosk_cmd", "cmd", "conf", "motor", "ms"])
                        w.writerow([base + ".wav", etiqueta, r["seg"], r["rms"], r["google"], r["google_cmd"],
                                    r["google_error"], r["vosk"], r["vosk_conf"], r["vosk_cmd"], r["cmd"], r["conf"],
                                    r["motor"], r["ms"]])
            except OSError as e:
                self.log(f"  (no pude guardar el clip: {e})")
        return r

    def reconocer_async(self, pcm, al_terminar, rms=None, etiqueta=""):
        def trabajo():
            try:
                r = self.reconocer(pcm, rms=rms, etiqueta=etiqueta)
            except Exception as e:  # noqa: BLE001  — nunca tumbar la app de visión por la voz
                r = {"cmd": "desconocido", "conf": 0.0, "motor": f"error: {e}", "ms": 0, "google": None,
                     "vosk": None, "vosk_conf": 0.0, "google_error": None, "seg": round(len(pcm) / SR, 2)}
            al_terminar(r)
        threading.Thread(target=trabajo, daemon=True).start()

    # ---------- protocolo con la ESP32
    def atender_audio(self, msg, enviar, log=None):
        """msg = {"t":"audio",...} de la ESP32 · enviar(**json) manda la respuesta · log(str) recibe el avance."""
        log = log or self.log
        try:
            pcm = pcm_desde_b64(msg.get("b64", ""))
        except (ValueError, TypeError) as e:
            log(f"VOZ PC: audio dañado ({e})")
            return "audio dañado"
        if msg.get("n") and int(msg["n"]) != len(pcm):
            log(f"VOZ PC: llegaron {len(pcm)} de {msg['n']} muestras (se usa lo que llegó)")
        ident = msg.get("id")

        def responder(r):
            extra = {"pc": 1}
            if ident is not None:
                extra["id"] = ident
            try:
                enviar(t="voz", cmd=r["cmd"], conf=round(float(r["conf"]), 2), **extra)
            except Exception as e:  # noqa: BLE001
                log(f"VOZ PC: no pude responder a la ESP32: {e}")
            log(resumen(r, ident))

        inicio = f"VOZ PC: audio de {len(pcm) / SR:.1f} s (rms {msg.get('rms', '?')}) → reconociendo con {self.describir()}"
        log(inicio)  # antes de arrancar el hilo, para que salga antes que el resultado
        self.reconocer_async(pcm, responder, rms=msg.get("rms"))
        return inicio


def resumen(r, ident=None):
    def q(s):
        return f"«{s}»" if s else "—"
    g = q(r.get("google")) if r.get("google") is not None else f"({r.get('google_error') or 'no se usó'})"
    v = f"{q(r.get('vosk'))} {r.get('vosk_conf', 0):.2f}" if r.get("vosk") is not None else "(no se usó)"
    num = f" #{ident}" if ident is not None else ""
    return (f"VOZ PC{num} ({r.get('seg', 0):.1f} s): Google {g} · Vosk {v} → {r['cmd'].upper()} "
            f"({r['motor']}, conf {r['conf']:.2f}, {r.get('ms', 0) / 1000:.1f} s)")


# ---------------------------------------------------------------- programa
def _probar_dataset(reco, carpeta, por_clase, semilla=0):
    import random
    esperado = {"cuanto_llevo": "cuanto", "_ruido": "silencio", "_otras": "desconocido"}
    clases = sorted(d for d in os.listdir(carpeta) if os.path.isdir(os.path.join(carpeta, d))
                    and (d in COMANDOS or d in esperado))  # solo las 13 clases del dataset
    rnd = random.Random(semilla)
    filas, tot = [], {"google": [0, 0], "vosk": [0, 0], "final": [0, 0]}
    print(f"Probando {por_clase} clips por clase de {carpeta} con {reco.describir()}\n")
    print(f"{'clase':<13}{'clip':<34}{'Google':<22}{'Vosk':<22}{'final':<12}")
    for c in clases:
        wavs = sorted(f for f in os.listdir(os.path.join(carpeta, c)) if f.lower().endswith(".wav"))
        for f in rnd.sample(wavs, min(por_clase, len(wavs))):
            pcm = leer_wav(os.path.join(carpeta, c, f))
            r = reco.reconocer(pcm, guardar=False)
            esp = esperado.get(c, c)
            gc = r["google_cmd"] or ("desconocido" if r["google"] is not None else ("silencio" if r["google_error"] == "nada" else None))
            vc = r["vosk_cmd"] or ("desconocido" if r["vosk"] is not None else None)
            for k, val in (("google", gc), ("vosk", vc), ("final", r["cmd"])):
                if val is not None:
                    tot[k][1] += 1
                    ok = val == esp or (esp in ("silencio", "desconocido") and val in ("silencio", "desconocido"))
                    tot[k][0] += ok
            filas.append([c, f, r["google"], gc, r["vosk"], r["vosk_conf"], vc, r["cmd"], r["motor"], r["ms"]])
            print(f"{c:<13}{f[:33]:<34}{str(gc):<22}{str(vc):<22}{r['cmd']:<12}"
                  f"  {('✓' if r['cmd'] == esp or (esp in ('silencio', 'desconocido') and r['cmd'] in ('silencio', 'desconocido')) else '✗')}"
                  f"  G«{(r['google'] or '')[:20]}» V«{(r['vosk'] or '')[:20]}»")
    print("\nExactitud (silencio y desconocido cuentan igual para _ruido/_otras):")
    for k, (bien, n) in tot.items():
        print(f"  {k:<7} {bien}/{n} = {100 * bien / n:.0f} %" if n else f"  {k:<7} (no se usó)")
    os.makedirs(os.path.join(AQUI, "logs"), exist_ok=True)
    ruta = os.path.join(AQUI, "logs", time.strftime("prueba_voz_pc_%Y%m%d_%H%M%S.csv"))
    with open(ruta, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["clase", "clip", "google", "google_cmd", "vosk", "vosk_conf", "vosk_cmd", "final", "motor", "ms"])
        w.writerows(filas)
    print(f"Detalle: {ruta}")
    return tot


def _revisar(reco):
    ok = True
    print("DESOFÍ · revisión del reconocimiento de voz en la PC")
    for nombre, mod in (("SpeechRecognition (Google)", "speech_recognition"), ("vosk", "vosk"), ("rapidfuzz", "rapidfuzz")):
        try:
            m = __import__(mod)
            print(f"  ✓ {nombre} {getattr(m, '__version__', '')}")
        except ImportError:
            print(f"  ✗ falta {nombre}")
            ok = False
    if reco.hay_vosk:
        print(f"  ✓ modelo de Vosk: {reco.ruta_modelo}")
        if reco.faltan_en_vosk:
            print(f"    (palabras que el modelo no conoce, se quitaron de la gramática: {', '.join(sorted(set(reco.faltan_en_vosk)))})")
        t0 = time.time()
        texto, _ = reco._vosk(np.zeros(SR, np.int16))
        print(f"  ✓ Vosk responde en {time.time() - t0:.2f} s (con silencio dice «{texto}»)")
    for a in reco.avisos:
        print("  ✗ " + a)
        ok = False
    if reco.hay_google:
        salida = {}
        t0 = time.time()
        reco._google(np.zeros(SR, np.int16), salida)  # con silencio Google contesta «nada» si hay internet
        if salida.get("error", "").startswith("sin_internet"):
            print(f"  ✗ Google: sin conexión ({salida['error'][14:][:90]}) → se usará solo Vosk")
        else:
            print(f"  ✓ Google responde en {time.time() - t0:.1f} s")
    print("Listo: " + ("todo bien" if ok else "hay pendientes (arriba)") + f" · motores: {reco.describir()}")
    return ok


def _servidor(reco, puerto, baudios):
    from desofi_enlace import EnlaceDESOFI
    enlace = None

    def al_recibir(msg):
        if isinstance(msg, dict) and msg.get("t") == "audio":
            reco.atender_audio(msg, enlace.enviar, log=lambda s: print(s, flush=True))
        elif not (isinstance(msg, dict) and msg.get("t") == "latido"):
            print("ESP32:", msg, flush=True)

    enlace = EnlaceDESOFI(puerto, baudios, al_recibir=al_recibir, al_texto=lambda s: print("ESP32:", s, flush=True),
                          extra_latido={"voz_pc": 1})
    print(f"Escuchando a la ESP32 en {puerto} con {reco.describir()}. Mantén HABLAR, di el comando y suelta. Ctrl+C sale.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        enlace.cerrar()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modo", choices=["auto", "google", "vosk"], default="auto")
    ap.add_argument("--modelo-vosk", help="carpeta del modelo (por omisión C:\\DESOFI\\modelos\\" + MODELO_VOSK + ")")
    ap.add_argument("--idioma", default="es-MX")
    ap.add_argument("--revisar", action="store_true")
    ap.add_argument("--texto", nargs="+")
    ap.add_argument("--wav", nargs="+")
    ap.add_argument("--probar", help="carpeta dataset_voz (una subcarpeta por clase)")
    ap.add_argument("--por-clase", type=int, default=3)
    ap.add_argument("--serial", help="puerto de la ESP32, p. ej. COM5")
    ap.add_argument("--baudios", type=int, default=115200)
    a = ap.parse_args()

    if a.texto:
        for t in a.texto:
            c, p, f = texto_a_comando(t)
            print(f"«{t}» → {c or 'desconocido'}  (parecido {p:.0f} con «{f}», {MOTOR_DIFUSO})")
        return
    reco = Reconocedor(a.modo, a.modelo_vosk, a.idioma)
    if a.revisar:
        raise SystemExit(0 if _revisar(reco) else 1)
    if not reco.disponible:
        for av in reco.avisos:
            print(av)
        raise SystemExit("No hay ningún motor de voz listo. Corre 05_voz\\9_instalar_voz_pc.bat")
    if a.wav:
        for ruta in a.wav:
            print(os.path.basename(ruta) + ": " + resumen(reco.reconocer(leer_wav(ruta), guardar=False)))
    elif a.probar:
        _probar_dataset(reco, a.probar, a.por_clase)
    elif a.serial:
        _servidor(reco, a.serial, a.baudios)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
