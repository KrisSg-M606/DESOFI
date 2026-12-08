"""DESOFÍ · Aplicación de escritorio (6 dic 2026; mejoras 7 dic).

7 dic: animaciones en el display por vista y por acción · cámara en hilo propio + detector YuNet (más FPS)
       · fatiga v2 (gradual: ojos cansados, parpadeo lento, voz arrastrada) · afinar la CNN con tus fotos
       · botón «Cerrar DESOFÍ» y cierre automático al cerrar la ventana (para el ejecutable).

Junta todo lo que ya funcionaba por separado en una sola app con interfaz:
  · Visión:  cámara → rostro (HOG + SVM propio) → CNN de ojos y de boca → indicadores → motor difuso
             (las mismas funciones de desofi_vision.py, no se duplicó nada de la lógica).
  · ESP32:   enlace USB con el protocolo JSON de desofi_enlace.py (fatiga, rostro, latido y comandos).
  · Voz:     Google + Vosk de reconocedor_voz.py, más tus comandos propios («Mis comandos»), «conóceme»
             y «agrega un comando».
  · Entrenar: sesión guiada «Conóceme» (cara y voz), aprendizaje en segundo plano con recortes pequeños,
             revisión de muestras dudosas y reentrenamiento con los scripts de siempre.
  · Sesión:  gráfica de fatiga, eventos y sesiones anteriores (un CSV por sesión en logs/app/).

La interfaz es una página local (app_web/index.html) que se abre en una ventana propia de Edge o Chrome.
Nada sale de la computadora salvo el audio que va a Google cuando hay internet (igual que antes).

Uso:
  python desofi_app.py                 normal (busca la ESP32 sola)
  python desofi_app.py --demo          sin cámara, sin ESP32 y sin modelos: datos simulados para ver la interfaz
  python desofi_app.py --sin-ventana   no abre la ventana (abre tú http://127.0.0.1:8765)
"""
import argparse
import collections
import csv
import datetime as dt
import glob
import json
import math
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

AQUI = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(AQUI, "app_web")
RUTA_CONFIG = os.path.join(AQUI, "app_config.json")
RUTA_COMANDOS = os.path.join(AQUI, "mis_comandos.json")
CARPETA_SESIONES = os.path.join(AQUI, "logs", "app")

FW_COMANDOS = ["si", "no", "pausa", "cancela", "estoy_bien", "cuanto", "repite", "sube", "baja", "ayuda", "luz"]
ACCIONES = {  # lo que puede hacer un comando propio
    "pausa": "☕ Iniciar un descanso (igual que «pausa»)",
    "sube": "🔊 Subir el volumen (igual que «sube»)",
    "baja": "🔉 Bajar el volumen (igual que «baja»)",
    "luz": "💡 Prender o apagar el halo (igual que «luz»)",
    "cuanto": "⏱️ Decir cuánto llevas (igual que «cuánto llevo»)",
    "estoy_bien": "💪 Descartar la alerta (igual que «estoy bien»)",
    "cancela": "✋ Terminar la pausa (igual que «cancela»)",
    "repite": "🔁 Repetir lo último (igual que «repite»)",
    "pc_musica": "🎵 Abrir mi música en la PC",
    # 7 dic: entrenar desde un comando de voz
    "pc_conoceme": "🙂 Conóceme · aprender mi cara",
    "pc_conoceme_voz": "🎤 Conóceme · aprender mi voz",
    "pc_afinar": "🧠 Entrenar: afinar el modelo con mis fotos",
}
NIVELES = [(80, "critico", "Crítico"), (60, "alerta", "Alerta"), (35, "precaucion", "Precaución"), (0, "monitoreo", "Monitoreo")]

CONFIG_BASE = {
    "puerto": "auto", "baudios": 115200, "camara": 0, "motor_camara": "msmf", "usar_detector": True, "umbral_detector": 0.0,
    "voz": "auto", "frases_pc": False, "hablar_pc": True, "persona": "cristian", "datos": "D:\\DESOFI_datos",
    "fondo": True, "fondo_limite_mb": 500, "descanso_min": 50, "poca_luz": 60, "puerto_web": 8765,
    "cnn_ojos": "", "cnn_bocas": "", "detector": "modelos/detector_rostro_v1.svm",
    "musica": "https://music.youtube.com",
    # 7 dic
    "detector_tipo": "yunet",        # yunet (rápido, recomendado) | hog (el SVM propio) | fijo (guía sin detector)
    "fatiga_v2": True,               # motor gradual (fatiga_v2.py); False = motor difuso original R1–R9
    "animaciones": True,             # animaciones en el display de DESOFÍ por vista y acción
    "fps_video": 20,                 # cuadros por segundo del video en la interfaz (la detección va a lo que dé la cámara)
    "auto_cerrar": True,             # si cierras la ventana, la app se cierra sola (~2 min sin señales)
    "salida_audio": "desofi",        # desofi (bocina del circuito) | pc (laptop) | ambos
    "audio_respaldo_pc": True,       # si DESOFÍ no está conectada, la voz sale por la laptop
    "voz_tts": "es-MX-DaliaNeural",  # voz neuronal de las frases que arma la app (edge-tts)
    "afinar_auto": True,             # afina la CNN de ojos sola: al terminar «Conóceme» y cada 300 fotos nuevas
    "afinar_cada": 300,
    "afinar_ultimo_n": 0,
    "puntos_cara": True,             # 68 puntos (dlib GTX): EAR, MAR, pupilas, giro y cabeceo
    "calibracion": {},               # umbrales personales (se llenan con «Conóceme · Mi cara»)
    # 7 dic (2)
    "marcas": "sutil",               # marcas sobre la cara en el video: sutil | completa | nada (no cambia la detección)
    "dialogos": True,                # DESOFÍ platica: «Hey DESOFÍ, ¿cómo estás?» (dialogos.py)
    "escucha_seguimiento": True,     # tras una pregunta de DESOFÍ, escucha la respuesta sin botón
    "cuidado_vista": True,           # 20-20-20, muy cerca de la pantalla, parpadeo bajo
    "respirar_en_descanso": True,    # al empezar un descanso, respiración guiada
    "acceso_celular": False,         # ver la app desde el celular (misma red Wi-Fi, con código QR)
    "token_celular": "",
    # 7 dic (3)
    "voz_preset": "dalia_juvenil",   # una sola voz para todo (voz_salida.PRESETS)
    "vida_propia": True,             # DESOFÍ reacciona con animaciones a lo que haces (vida.py)
    "record_miradas": 0,
    "duraciones_entreno": {},        # cuánto tardó cada entrenamiento en esta laptop (para estimar el tiempo)
}
# Animación del display de DESOFÍ para cada vista de la interfaz (firmware: cara.h, enum Anim)
ANIM_VISTA = {"monitoreo": "mirar", "voz": "oreja", "sesion": "reloj", "entrenar": "escanear", "ajustes": "engrane"}
ANIM_CMD = {"sube": "rebote", "baja": "rebote", "luz": "arriba", "cuanto": "pensar", "pausa": "corazon",
            "cancela": "despertar", "estoy_bien": "asiente", "repite": "guino", "si": "asiente", "no": "pregunta", "ayuda": "pregunta"}

PASOS_CARA = [  # (instrucción, detalle, carpeta de ojos, carpeta de boca, segundos)
    ("Mira a la cámara con los ojos abiertos", "Quédate natural, como cuando trabajas.", "abiertos", "cerrada", 10),
    ("Ahora cierra los ojos", "Ciérralos suave y mantenlos así hasta que cambie el paso.", "cerrados", "cerrada", 8),
    ("Parpadea normal", "Así aprende cómo son tus parpadeos y tus ojos abiertos entre uno y otro.", "abiertos", "cerrada", 8),
    ("Bosteza (o finge un bostezo)", "Abre bien la boca 2 segundos, varias veces.", None, "bostezo", 8),
    ("Habla un poco", "Cuenta del 1 al 10 en voz alta.", "abiertos", "hablando", 8),
]
# 7 dic (3): sesiones para entrenar la FATIGA. (instrucción, detalle, ojos, boca, segundos, etiqueta 0 activo / 1 cansado)
PASOS_NORMAL = [
    ("Trabaja normal", "Mira la pantalla y lee algo como siempre. No actúes: así eres cuando estás bien.", None, None, 35, 0),
    ("Habla o lee en voz alta", "Lee un párrafo o platica. DESOFÍ aprende cómo se mueve tu boca al hablar.", None, "hablando", 20, 0),
    ("Mira a los lados", "Voltea al teclado, al celular y a los lados, como cuando trabajas.", None, None, 20, 0),
    ("Sigue normal, con energía", "Siéntate derecho, ojos bien abiertos, como cuando estás descansado.", "abiertos", "cerrada", 35, 0),
]
PASOS_CANSADO = [
    ("Entrecierra los ojos", "Párpados pesados, como cuando tienes sueño. Sigue mirando la pantalla.", None, None, 20, 1),
    ("Parpadea muy lento", "Cierra los ojos despacio, quédate un segundo y ábrelos despacio. Repite.", None, None, 20, 1),
    ("Bosteza", "Uno o dos bostezos grandes (o finge uno bien abierto).", None, "bostezo", 15, 1),
    ("Cabecea", "Deja caer la cabeza poco a poco con los ojos cerrados y regresa de golpe. Repite.", None, None, 20, 1),
    ("Cierra los ojos 3 segundos", "Ciérralos, cuenta 3, ábrelos. Repite varias veces.", "cerrados", None, 20, 1),
    ("Mirada perdida", "Ojos pesados, mirando a la nada, casi sin moverte.", None, None, 20, 1),
]
PASOS_BOSTEZO = [
    ("Quédate callado", "Boca cerrada y relajada.", None, "cerrada", 8, None),
    ("Bosteza grande", "Un bostezo bien abierto (o fíngelo) y sostenlo 2 segundos.", None, "bostezo", 8, None),
    ("Descansa", "Boca cerrada.", None, "cerrada", 5, None),
    ("Otro bostezo", "Bien abierto, como si tuvieras mucho sueño.", None, "bostezo", 8, None),
    ("Habla", "Cuenta del 1 al 10 en voz alta.", None, "hablando", 10, None),
    ("Último bostezo", "El más grande que puedas.", None, "bostezo", 8, None),
]
SESIONES_CARA = {"cara": PASOS_CARA, "normal": PASOS_NORMAL, "cansado": PASOS_CANSADO, "bostezo": PASOS_BOSTEZO}
NOMBRE_SESION = {"cara": "Mi cara", "normal": "Mi estado normal", "cansado": "Actuar cansado", "bostezo": "Mis bostezos"}
FIN_SESION = {"cara": "¡Gracias! Ya te conozco un poco mejor.",
              "normal": "Listo. Ya sé cómo te ves cuando estás bien.",
              "cansado": "Listo. Ya sé cómo te ves cuando estás cansado. Entreno tu modelo personal.",
              "bostezo": "Listo. Ya conozco tus bostezos."}

PASOS_VOZ = [  # (carpeta del dataset de voz, lo que se dice, veces)
    ("si", "sí", 5), ("no", "no", 5), ("pausa", "pausa", 5), ("estoy_bien", "estoy bien", 5),
    ("cuanto_llevo", "cuánto llevo", 5), ("_ruido", "nada: quédate en silencio y presiona HABLAR", 3),
]


def ahora_hora():
    return dt.datetime.now().strftime("%H:%M")


def nivel_de(f):
    for umbral, clave, nombre in NIVELES:
        if f >= umbral:
            return clave, nombre
    return "monitoreo", "Monitoreo"


def leer_json(ruta, base):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return base


def guardar_json(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def tam_carpeta(ruta):
    total = 0
    for raiz, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


def hablar(texto):
    """Voz de la PC (Windows) para frases que la ESP32 no tiene grabadas, como repetir tu comando nuevo."""
    if os.name != "nt" or not texto:
        return
    t = texto.replace("'", "").replace('"', "")
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "foreach ($v in $s.GetInstalledVoices()) { if ($v.VoiceInfo.Culture.Name -like 'es-*') { $s.SelectVoice($v.VoiceInfo.Name); break } }; "
          f"$s.Rate = 0; $s.Speak('{t}')")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        pass


# =====================================================================================================
class App:
    """Estado compartido entre el motor (cámara + ESP32), la voz y la interfaz web."""

    def __init__(self, demo=False):
        self.demo = demo
        self.candado = threading.RLock()
        cfg = dict(CONFIG_BASE)
        cfg.update(leer_json(RUTA_CONFIG, {}))
        self.cfg = cfg
        self.comandos = leer_json(RUTA_COMANDOS, [{"frase": "más fuerte", "accion": "sube"}])
        self.eventos = collections.deque(maxlen=200)
        self.voz_hist = collections.deque(maxlen=40)
        self.avisos = collections.deque(maxlen=30)
        self.wizard = None          # {"paso": "frase"|"confirmar"|"accion"|"listo", "frase": str, "accion": str}
        self.captura = None         # {"tipo": "cara"|"voz", "paso": i, "t_paso": t, "n": int, "fin": bool}
        self.entreno = {"modelo": None, "estado": "libre", "log": collections.deque(maxlen=60), "resultado": None}
        self.vision = {"cargando": True, "texto": "Arrancando…", "fatiga": 0.0, "arbol": 0.0, "rostro": False, "ojos": None,
                       "p_abierto": None, "boca": None, "fps": 0.0, "brillo": 0.0, "poca_luz": False, "perclos": 0.0,
                       "parpadeos": 0.0, "bostezos": 0, "cierre_max": 0.0, "pausa_envio": False, "camara": False,
                       "motores": "", "modelos": {}, "ojos_cansados": 0.0, "voz_lenta": 0.0, "microsuenos": 0,
                       "dur_parpadeo": 0.0, "cierre_continuo": 0.0, "linea_base": None, "detector": "", "fps_camara": 0.0,
                       "motor_fatiga": "v2"}
        self.disp = {"conectado": False, "puerto": None, "error": None, "vol": None, "silencio": False, "pausa": False,
                     "fw": None, "ultimo": 0.0, "voz_pc": False}
        self.jpeg, self.jpeg_n = None, 0
        self.inicio = time.time()
        self.puntos = collections.deque(maxlen=4 * 720)  # (t, fatiga) cada 5 s, hasta 4 h
        self.stats = {"suma": 0.0, "n": 0, "max": 0.0, "alertas": 0, "descansos": 0}
        self.ultimo_nivel = "monitoreo"
        self.t_ultimo_descanso = time.time()
        self.t_aviso_descanso = 0.0
        self.motor = None
        self.reco = None
        self.voz_salida = None       # voz de la app por la bocina de DESOFÍ (se crea al primer uso)
        try:
            from dialogos import Dialogos
            self.dialogos = Dialogos(os.path.join(AQUI, "mis_dialogos.json"))
        except Exception as e:  # noqa: BLE001
            print(f"Diálogos no disponibles: {e}")
            self.dialogos = None
        self.ultima_respuesta = None  # lo último que contestó DESOFÍ en un diálogo
        self.muestras_fatiga = []     # (características, etiqueta) de las sesiones normal / cansado
        self.recargar_personal = False
        self.fatiga_info = self._info_personal()
        self.voz_tarea = {"estado": "", "log": ""}
        self.todo = {"estado": ""}
        from vida import Vida
        self.vida = Vida(self)
        self.versiones = self._versiones()
        self.respiracion = {"activa": False, "inicio": 0.0, "ciclos": 0}
        self.vista_ojos = {"t2020": time.time(), "t_cerca": 0.0, "t_aviso_cerca": 0.0, "t_parp_bajo": 0.0,
                           "t_aviso_parp": 0.0, "anchos": [], "ancho_base": None, "aviso": ""}
        self.calib = None            # rostro_puntos.Calibracion (umbrales personales)
        self._calib_pasos = {}       # muestras de EAR/MAR por paso de «Conóceme»
        self.ind = None              # IndicadoresV2 del motor (para medir el ritmo de la voz)
        self.t_poll = 0.0            # última vez que la interfaz pidió el estado (cierre automático)
        self.vista_actual = None
        self.t_anim, self.ultima_anim = 0.0, None
        os.makedirs(CARPETA_SESIONES, exist_ok=True)
        self.ruta_sesion = os.path.join(CARPETA_SESIONES, dt.datetime.now().strftime("sesion_%Y%m%d_%H%M.csv"))
        self._csv = None
        self.evento("Inicio de la sesión", "la app de DESOFÍ se abrió", "info")

    # ------------------------------------------------------------------ utilidades
    def evento(self, texto, det="", tipo="info"):
        with self.candado:
            self.eventos.appendleft({"hora": ahora_hora(), "texto": texto, "det": det, "tipo": tipo})

    def aviso(self, texto):
        print(texto)
        with self.candado:
            self.avisos.appendleft({"hora": ahora_hora(), "texto": texto})

    def _info_personal(self):
        try:
            import fatiga_personal as fp
            with open(os.path.join(AQUI, fp.RUTA), encoding="utf-8") as f:
                m = json.load(f)
            return {"estado": "listo", "n_normal": m["n_normal"], "n_cansado": m["n_cansado"], "exactitud": m["exactitud_cv"],
                    "pesos": fp.explicar_pesos(m)}
        except Exception:  # noqa: BLE001
            return {"estado": "sin_entrenar"}

    def _versiones(self):
        """Fecha de modificación de los archivos de la app: si cambian mientras está abierta, la interfaz avisa."""
        v = {}
        for ruta in glob.glob(os.path.join(AQUI, "*.py")) + [os.path.join(WEB, "index.html")]:
            try:
                v[os.path.basename(ruta)] = os.path.getmtime(ruta)
            except OSError:
                pass
        return v

    def actualizacion(self):
        ahora = self._versiones()
        py = sorted(k for k, m in ahora.items() if k.endswith(".py") and self.versiones.get(k) != m)
        web = ahora.get("index.html") != self.versiones.get("index.html")
        notas = []
        try:
            with open(os.path.join(CARPETA_SESIONES, "novedades.json"), encoding="utf-8") as f:
                notas = json.load(f)[-8:]
        except (OSError, ValueError):
            pass
        return {"py": py, "web": web, "web_v": ahora.get("index.html"), "notas": notas}

    def voz_firmware(self):
        """Regenera las frases de la ESP32 y de voz_pc con la MISMA voz de la app (una sola voz para todo)."""
        def trabajo():
            self.voz_tarea = {"estado": "corriendo", "log": "Generando las 7 frases con la voz elegida…"}
            try:
                if self.voz_salida is None:
                    self.decir("")
                vs = self.voz_salida
                sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "05_voz"))
                import generar_voz_neural as gv
                frases = [(n, t, vs.sintetizar(t)) for n, t in gv.FRASES]
                gv.respaldar([gv.VOZ_PC, gv.FW_H], motivo="antes_voz_" + (self.cfg.get("voz_preset") or ""))
                mapa = {}
                for n, t, pcm in frases:
                    gv.guardar_wav(os.path.join(gv.VOZ_PC, n + ".wav"), pcm)
                    mapa[t] = n + ".wav"
                with open(os.path.join(gv.VOZ_PC, "frases.json"), "w", encoding="utf-8") as f:
                    json.dump(mapa, f, ensure_ascii=False, indent=1)
                gv.escribir_h(gv.FW_H, frases, self.cfg.get("voz_preset") or "")
                kb = sum(len(p) for *_, p in frases) * 2 // 1024
                self.voz_tarea = {"estado": "listo", "log": f"Listo ({kb} KB de audio). Sube desofi_fw a la ESP32 para que DESOFÍ use esta voz en sus frases."}
                self.evento("Voz aplicada al firmware", "vuelve a subir desofi_fw", "monitoreo")
            except Exception as e:  # noqa: BLE001
                self.voz_tarea = {"estado": "error", "log": f"No se pudo: {e}"}
        threading.Thread(target=trabajo, daemon=True).start()

    def voz_instalar(self):
        def trabajo():
            self.voz_tarea = {"estado": "corriendo", "log": "Instalando edge-tts y miniaudio (necesita internet)…"}
            py = sys.executable.replace("pythonw.exe", "python.exe")
            r = subprocess.run([py, "-m", "pip", "install", "--quiet", "edge-tts", "miniaudio"], capture_output=True, text=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ok = r.returncode == 0
            self.voz_tarea = {"estado": "listo" if ok else "error",
                              "log": "Instaladas. Ya puedes usar las voces neuronales." if ok else (r.stderr or r.stdout)[-400:]}
        threading.Thread(target=trabajo, daemon=True).start()

    def nivel_actual(self):
        return nivel_de(float(self.vision.get("fatiga") or 0))[0]

    def pedir_escucha(self, seg=5, forzar=False):
        """La ESP32 abre el micrófono sin botón en cuanto termina de hablar (firmware 7 dic).
        forzar=True: botón «Hablar» de la interfaz (funciona aunque la escucha de seguimiento esté apagada).
        Devuelve False si DESOFÍ no está conectada."""
        if (not forzar and not self.cfg.get("escucha_seguimiento", True)) or self.demo:
            return False
        m = self.motor
        if m and getattr(m, "enlace", None):
            try:
                m.enlace.e.enviar(t="escucha", seg=int(seg))
                return True
            except Exception:  # noqa: BLE001
                return False
        return False

    def decir(self, texto, escuchar=False):
        """Frases que arma la app. 7 dic: salen por la bocina de DESOFÍ (voz_salida.py), no por la laptop.
        escuchar=True: es una pregunta; al terminar de decirla, DESOFÍ escucha la respuesta sin botón."""
        if not self.cfg.get("hablar_pc"):
            return
        if self.voz_salida is None:
            try:
                from voz_salida import VozSalida
                self.voz_salida = VozSalida(self, os.path.join(AQUI, "logs", "tts_cache"))
            except Exception as e:  # noqa: BLE001
                print(f"Voz: uso la voz de Windows en la laptop ({e})")
                self.voz_salida = False
        if self.voz_salida:
            self.voz_salida.decir(texto, escuchar)
        else:
            hablar(texto)
            if escuchar:
                threading.Timer(0.5 + len(texto) / 14.0, self.pedir_escucha).start()

    def guardar_config(self):
        guardar_json(RUTA_CONFIG, self.cfg)

    def anim(self, nombre, min_s=0.6, forzar=False):
        """Pide una animación al display de DESOFÍ ({"t":"anim","id":...}). La ESP32 no la muestra encima de
        una alerta, un crítico, ni mientras escucha o piensa. Limitado para no saturar el USB."""
        if not nombre or not (self.cfg.get("animaciones", True) or forzar):
            return False
        t = time.time()
        if not forzar and nombre == self.ultima_anim and t - self.t_anim < min_s:
            return False
        self.t_anim, self.ultima_anim = t, nombre
        with self.candado:
            self.disp["anim"] = nombre
            self.disp["t_anim"] = t
        if self.demo:
            return True
        m = self.motor
        if not m or not getattr(m, "enlace", None):
            return False
        try:
            m.enlace.e.enviar(t="anim", id=nombre)
            return True
        except Exception as e:  # noqa: BLE001
            print(f"No se pudo mandar la animación {nombre}: {e}")
            return False

    def _escucha_config(self):
        m = self.motor
        if m and getattr(m, "enlace", None):
            try:
                m.enlace.e.enviar(t="escucha", on=int(bool(self.cfg.get("escucha_seguimiento", True))))
            except Exception:  # noqa: BLE001
                pass

    def vista(self, v):
        if v in ANIM_VISTA and v != self.vista_actual:
            self.vista_actual = v
            self.anim(ANIM_VISTA[v])

    def carpeta_vision(self, sufijo):
        base = self.cfg.get("datos") or ""
        if base and os.path.isdir(base):
            raiz = os.path.join(base, "dataset_vision")
        else:  # sin la memoria: se guarda junto a la app y se avisa
            raiz = os.path.join(AQUI, "datos_app", "dataset_vision")
        return os.path.join(raiz, f"{self.cfg.get('persona', 'persona')}{sufijo}")

    def carpeta_voz(self):
        base = self.cfg.get("datos") or ""
        return os.path.join(base, "dataset_voz") if base and os.path.isdir(base) else os.path.join(AQUI, "datos_app", "dataset_voz")

    def modelo_ojos(self):
        r = self.cfg.get("cnn_ojos")
        if r and os.path.exists(os.path.join(AQUI, r)):
            return r
        for nombre in ("cnn_ojos_v2.keras", "cnn_ojos_v1.keras"):
            if os.path.exists(os.path.join(AQUI, "modelos", nombre)):
                return os.path.join("modelos", nombre)
        return None

    def modelo_bocas(self):
        r = self.cfg.get("cnn_bocas")
        if r and os.path.exists(os.path.join(AQUI, r)):
            return r
        for nombre in ("cnn_bocas_app.keras", "cnn_bocas_v1.keras"):
            if os.path.exists(os.path.join(AQUI, "modelos", nombre)):
                return os.path.join("modelos", nombre)
        return None

    # ------------------------------------------------------------------ sesión
    def registrar(self, t, v):
        """Cada 5 s: punto de la gráfica, CSV de la sesión, eventos por cambio de nivel y recordatorio de descanso."""
        f = v["fatiga"]
        clave, nombre = nivel_de(f)
        with self.candado:
            self.puntos.append((round(t - self.inicio, 1), round(f, 1)))
            self.stats["suma"] += f
            self.stats["n"] += 1
            self.stats["max"] = max(self.stats["max"], f)
        orden = [n[1] for n in reversed(NIVELES)]
        if clave != self.ultimo_nivel:
            sube = orden.index(clave) > orden.index(self.ultimo_nivel)
            if sube and clave in ("alerta", "critico"):
                with self.candado:
                    self.stats["alertas"] += 1
            det = f"PERCLOS {v['perclos']:.0f} % · parpadeos {v['parpadeos']:.0f}/min · bostezos {v['bostezos']} · cierre {v['cierre_max']:.1f} s"
            self.evento(f"{nombre}: la fatiga {'subió' if sube else 'bajó'} a {f:.0f}", det, clave)
            self.ultimo_nivel = clave
        try:
            if self._csv is None:
                nuevo = not os.path.exists(self.ruta_sesion)
                self._csv = open(self.ruta_sesion, "a", newline="", encoding="utf-8")
                if nuevo:
                    csv.writer(self._csv).writerow(["hora", "seg", "fatiga", "estado", "perclos", "parpadeos", "bostezos", "cierre_max", "rostro"])
            csv.writer(self._csv).writerow([dt.datetime.now().strftime("%H:%M:%S"), round(t - self.inicio), round(f, 1), clave,
                                            v["perclos"], v["parpadeos"], v["bostezos"], v["cierre_max"], int(v["rostro"])])
            self._csv.flush()
        except OSError:
            pass
        mins = (time.time() - self.t_ultimo_descanso) / 60.0
        lim = float(self.cfg.get("descanso_min") or 50)
        if mins >= lim and time.time() - self.t_aviso_descanso > lim * 60 / 2 and not self.disp.get("pausa"):
            self.t_aviso_descanso = time.time()
            self.evento(f"Llevas {mins:.0f} min sin descanso", "DESOFÍ sugiere una pausa de 5 minutos", "precaucion")
            self.decir(f"Llevas {mins:.0f} minutos frente a la pantalla. ¿Tomamos un descanso?", escuchar=True)
            if self.dialogos:
                self.dialogos.pendiente = "descanso"

    def sesiones(self):
        filas = []
        for ruta in sorted(glob.glob(os.path.join(CARPETA_SESIONES, "sesion_*.csv")), reverse=True)[:12]:
            try:
                with open(ruta, encoding="utf-8") as f:
                    datos = list(csv.DictReader(f))
            except OSError:
                continue
            if not datos:
                continue
            fat = [float(d["fatiga"]) for d in datos if d.get("fatiga")]
            alertas, ant = 0, "monitoreo"
            for d in datos:
                e = d.get("estado", "monitoreo")
                if e in ("alerta", "critico") and ant not in ("alerta", "critico"):
                    alertas += 1
                ant = e
            seg = int(float(datos[-1].get("seg") or 0))
            nombre = os.path.basename(ruta)[7:-4]
            try:
                fecha = dt.datetime.strptime(nombre, "%Y%m%d_%H%M").strftime("%d/%m %H:%M")
            except ValueError:
                fecha = nombre
            filas.append({"dia": fecha, "dur": f"{seg // 3600} h {seg % 3600 // 60:02d} min" if seg >= 3600 else f"{seg // 60} min",
                          "max": round(max(fat, default=0)), "prom": round(sum(fat) / len(fat)) if fat else 0, "alertas": alertas,
                          "actual": ruta == self.ruta_sesion, "archivo": os.path.basename(ruta)})
        return filas

    # ------------------------------------------------------------------ dispositivo
    def enviar_cmd(self, cmd):
        m = self.motor
        if cmd not in ("pausa",):  # la pausa ya tiene su propia cara en la ESP32
            threading.Timer(0.25, self.anim, args=(ANIM_CMD.get(cmd),)).start()
        if self.demo:
            if cmd == "pausa":
                self.disp["pausa"] = True
            elif cmd == "cancela":
                self.disp["pausa"] = False
            elif cmd in ("sube", "baja"):
                self.disp["vol"] = max(0, min(10, (self.disp["vol"] or 6) + (1 if cmd == "sube" else -1)))
            self.evento(f"Comando a DESOFÍ: {cmd}", "modo demo", "info")
            return True
        if not m or not m.enlace:
            self.aviso("DESOFÍ no está conectada: no se pudo mandar el comando")
            return False
        try:
            m.enlace.e.voz(cmd, conf=0.99)
            return True
        except Exception as e:  # noqa: BLE001
            self.aviso(f"No se pudo mandar «{cmd}» a DESOFÍ: {e}")
            return False

    def mensaje_esp32(self, msg):
        """Mensajes que llegan de la ESP32 (ya sin el audio)."""
        if isinstance(msg, str):
            if msg.startswith("# voz: «"):
                frase = msg[len("# voz: «"):].strip().rstrip("»").strip()
                self.evento(f"DESOFÍ dijo: «{frase}»", "", "voz")
                if self.motor and self.motor.voz_pc:
                    self.motor.voz_pc.escuchar(msg)
            return
        t = msg.get("t")
        with self.candado:
            self.disp["ultimo"] = time.time()
            if t == "hola":
                self.disp["fw"] = msg.get("fw")
                threading.Timer(1.0, self.anim, args=("hola",)).start()
                threading.Timer(1.5, self._escucha_config).start()
            elif t == "latido":
                self.disp["vol"] = msg.get("vol")
                self.disp["silencio"] = bool(msg.get("silencio"))
                self.disp["pausa"] = bool(msg.get("pausa"))
        if t == "comando":
            self.evento(f"Comando en DESOFÍ: {msg.get('cmd')}", f"confianza {float(msg.get('conf', 0)):.0%}", "voz")
            if msg.get("cmd") in ("sube", "baja", "luz", "cuanto"):
                threading.Timer(1.2, self.anim, args=(ANIM_CMD[msg["cmd"]],)).start()
        elif t == "pausa":
            if int(msg.get("seg", 0)) > 0:
                with self.candado:
                    self.stats["descansos"] += 1
                self.t_ultimo_descanso = time.time()
                self.evento("Empezó un descanso", f"{int(msg['seg']) // 60} min", "monitoreo")
                if self.cfg.get("respirar_en_descanso", True):
                    threading.Timer(4.0, self.respirar).start()
                else:
                    threading.Timer(1.5, self.anim, args=("corazon",)).start()
            else:
                self.t_ultimo_descanso = time.time()
                self.evento("Terminó el descanso", "", "monitoreo")
                threading.Timer(1.0, self.anim, args=("despertar",)).start()
        elif t == "boton":
            self.evento(f"Botón {msg.get('id')} · {msg.get('gesto')}", "", "info")

    # ------------------------------------------------------------------ voz: comandos propios y asistentes
    def voz_antes(self, pcm):
        """Antes de reconocer: si está la captura de voz de «Conóceme», el audio se guarda y no se reconoce."""
        c = self.captura
        if not c or c["tipo"] != "voz" or c.get("fin"):
            return False
        carpeta, _, veces = PASOS_VOZ[c["paso"]]
        destino = os.path.join(self.carpeta_voz(), carpeta)
        try:
            os.makedirs(destino, exist_ok=True)
            from reconocedor_voz import guardar_wav
            nombre = f"{self.cfg.get('persona', 'persona')}_{carpeta}_app_{dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]}.wav"
            guardar_wav(os.path.join(destino, nombre), pcm)
        except Exception as e:  # noqa: BLE001
            self.aviso(f"No pude guardar la grabación: {e}")
            return True
        with self.candado:
            c["n"] += 1
            c["total"] = c.get("total", 0) + 1
            if c["n"] >= veces:
                if c["paso"] + 1 >= len(PASOS_VOZ):
                    c["fin"] = True
                    self.evento("Conóceme · voz terminada", f"{c['total']} grabaciones nuevas en el dataset de voz", "monitoreo")
                    self.anim("feliz")
                    self.decir("Listo. Ya tengo tus grabaciones.")
                else:
                    c["paso"] += 1
                    c["n"] = 0
                    self.decir(f"Ahora di {PASOS_VOZ[c['paso']][1]}")
                    self.anim("flash")
        return True

    def voz_decidir(self, r, d, texto_libre=None):
        """Después de los motores: asistente de comando nuevo, «conóceme», tus comandos y luego lo normal."""
        from reconocedor_voz import normalizar, texto_a_comando, _ratio
        texto = r.get("google") or texto_libre or r.get("vosk") or ""
        n = normalizar(texto)
        w = self.wizard
        silencio = {"cmd": "app", "conf": 0.9, "motor": "app"}  # «app»: la PC ya lo atendió (la ESP32 no dice «no entendí»)
        if w and w["paso"] == "frase":
            if not n:
                self.decir("No te escuché. Dime la frase otra vez.", escuchar=True)
                return dict(silencio, motor="app (comando nuevo: no se oyó)")
            return self._wizard_frase(texto)
        if w and w["paso"] == "confirmar":
            if d["cmd"] == "si":
                self.wizard_confirmar(True)
            elif d["cmd"] == "no":
                self.wizard_confirmar(False)
            return dict(silencio, motor="app (comando nuevo: confirmación)")
        if any(p in n for p in ("conoceme", "reconoceme", "aprende mi cara", "entrena")):
            self.captura_iniciar("cara")
            return dict(silencio, motor="app (conóceme)")
        if any(p in n for p in ("agrega un comando", "agregar comando", "nuevo comando", "agrega comando")):
            self.wizard_abrir()
            return dict(silencio, motor="app (comando nuevo)")
        if n:
            mejor, puntos = None, 0.0
            for c in self.comandos:
                f = normalizar(c["frase"])
                p = 100.0 if n == f else 95.0 if f" {f} " in f" {n} " else _ratio(n, f)
                if p > puntos:
                    mejor, puntos = c, p
            if mejor and puntos >= 85:
                acc = mejor["accion"]
                self.evento(f"Tu comando «{mejor['frase']}»", ACCIONES.get(acc, acc), "voz")
                threading.Timer(1.5, self.anim, args=("guino",)).start()
                if acc.startswith("pc_"):
                    self.accion_pc(acc)
                    return dict(silencio, motor="mi comando")
                return {"cmd": acc, "conf": 0.95, "motor": "mi comando"}
        # 7 dic (2): diálogos («Hey DESOFÍ, ¿cómo estás?»)
        if n and self.dialogos and self.cfg.get("dialogos", True):
            pend = self.dialogos.pendiente
            if pend and d.get("cmd") in ("si", "no"):
                self.dialogos.pendiente = None
                if d["cmd"] == "si":
                    self.dialogo_accion(pend)
                else:
                    self.decir("Va. Aquí sigo cuidándote.")
                return dict(silencio, motor="diálogo (respuesta)")
            base_fuerte = d.get("cmd") not in ("desconocido", "silencio") and float(d.get("conf") or 0) >= 0.8
            k, puntos, activada = self.dialogos.clasificar(texto)
            if k and (not base_fuerte or activada):
                self.dialogo_responder(k, texto)
                return dict(silencio, motor=f"diálogo · {k} ({puntos:.0f})")
        return d

    def dialogo_responder(self, k, texto=""):
        from dialogos import contexto
        res = self.dialogos.responder(k, contexto(self))
        self.ultima_respuesta = {"pregunta": texto, "respuesta": res["texto"], "intencion": k, "hora": ahora_hora()}
        self.evento(f"Diálogo · {k}", f"«{texto}» → {res['texto']}", "voz")
        anim = res.get("anim")
        if k == "como_me_ves":  # la cara de DESOFÍ depende de cómo te ve
            f = float(self.vision.get("fatiga") or 0)
            anim = "feliz" if f < 35 else "pensar" if f < 60 else "preocupada"
        if anim:
            threading.Timer(0.3, self.anim, args=(anim,), kwargs={"forzar": True}).start()
        self.decir(res["texto"], escuchar=res["pregunta"])
        self.dialogos.pendiente = res["si"] if res["pregunta"] else None
        if res.get("accion"):
            threading.Timer(0.8, self.dialogo_accion, args=(res["accion"],)).start()
        return res

    def dialogo_accion(self, acc):
        if acc == "todo":
            self.entrenar_todo()
        elif acc == "jugar":
            self.vida.jugar()
        elif acc == "respirar":
            self.respirar()
        elif acc == "descanso":
            self.enviar_cmd("pausa")
        elif acc == "conoceme":
            self.captura_iniciar("cara")
        elif acc == "afinar":
            self.reentrenar("afinar")

    def voz_resultado(self, r):
        texto = r.get("google") or r.get("vosk") or ""
        cmd = r.get("cmd", "desconocido")
        if self.ind is not None and r.get("google") and cmd not in ("silencio", "desconocido"):
            # ritmo de habla (palabras/s) para la fatiga v2: solo con texto de Google (Vosk usa gramática)
            pps = self.ind.voz_comando(time.time(), r.get("google"), r.get("seg"))
            if pps:
                r["pps"] = round(pps, 2)
        if cmd == "app":
            cmd = "contestó la PC"
        if cmd == "silencio" and r.get("motor") in ("rms", "nadie oyó palabras"):
            texto = texto or "(silencio)"
        resp = None
        if str(r.get("motor", "")).startswith("diálogo") and self.ultima_respuesta:
            resp = self.ultima_respuesta["respuesta"]
        with self.candado:
            self.voz_hist.appendleft({"hora": dt.datetime.now().strftime("%H:%M:%S"), "texto": texto, "cmd": cmd, "respuesta": resp,
                                      "conf": round(float(r.get("conf", 0)), 2), "motor": r.get("motor", "-"),
                                      "google": r.get("google"), "vosk": r.get("vosk"), "vosk_conf": r.get("vosk_conf", 0),
                                      "ms": r.get("ms", 0)})

    def accion_pc(self, acc):
        if acc == "pc_conoceme":
            self.captura_iniciar("cara")
        elif acc == "pc_conoceme_voz":
            self.captura_iniciar("voz")
        elif acc == "pc_afinar":
            if self.entreno["estado"] == "corriendo":
                self.decir("Ya estoy entrenando. Te aviso cuando termine.")
            else:
                self.decir("Voy a entrenar con tus fotos. Tardo uno o dos minutos.")
                self.reentrenar("afinar")
        elif acc == "pc_musica":
            try:
                webbrowser.open(self.cfg.get("musica") or CONFIG_BASE["musica"])
            except Exception:  # noqa: BLE001
                pass

    # asistente «agregar comando»
    def wizard_abrir(self):
        with self.candado:
            self.wizard = {"paso": "frase", "frase": "", "accion": "pausa"}
        self.evento("Agregar comando", "esperando la frase nueva", "voz")
        self.anim("pregunta")
        self.decir("¿Qué frase quieres usar? Dímela.", escuchar=True)

    def _wizard_frase(self, texto):
        from reconocedor_voz import normalizar, texto_a_comando, _ratio
        n = normalizar(texto)
        choque = None
        cmd, puntos, _ = texto_a_comando(texto)
        if cmd:
            choque = f"se parece al comando «{cmd}»"
        for c in self.comandos:
            if _ratio(n, normalizar(c["frase"])) >= 80:
                choque = f"se parece a tu comando «{c['frase']}»"
        palabras = len(n.split())
        with self.candado:
            if choque or palabras < 2 or palabras > 5:
                self.wizard.update(paso="frase", frase=texto, error=choque or "usa de 2 a 5 palabras")
                self.decir(f"Escuché {texto}, pero {choque or 'necesito de dos a cinco palabras'}. Dime otra frase.")
            else:
                self.wizard.update(paso="confirmar", frase=texto, error=None)
                threading.Timer(0.5, self.anim, args=("guino",)).start()
                self.decir(f"Escuché: {texto}. ¿Es correcto?", escuchar=True)
        return {"cmd": "silencio", "conf": 0.9, "motor": "app (comando nuevo)"}

    def wizard_frase_texto(self, texto):
        """Desde la interfaz: escribir la frase en vez de decirla (por si no hay ESP32 o no se entiende)."""
        if self.wizard:
            self._wizard_frase(texto)

    def wizard_confirmar(self, si):
        with self.candado:
            if not self.wizard:
                return
            self.wizard["paso"] = "accion" if si else "frase"
        self.decir("¿Qué quieres que haga? Elígelo en la pantalla." if si else "Va, dime la frase otra vez.")

    def wizard_guardar(self, accion):
        with self.candado:
            w = self.wizard
            if not w or not w.get("frase") or accion not in ACCIONES:
                return
            self.comandos = [c for c in self.comandos if c["frase"].lower() != w["frase"].lower()]
            self.comandos.append({"frase": w["frase"], "accion": accion})
            w.update(paso="listo", accion=accion)
        guardar_json(RUTA_COMANDOS, self.comandos)
        self.evento(f"Comando nuevo: «{w['frase']}»", ACCIONES[accion], "voz")
        self.anim("confeti")
        self.decir(f"Listo. Ya puedes decir {w['frase']}.")

    def borrar_comando(self, frase):
        with self.candado:
            self.comandos = [c for c in self.comandos if c["frase"] != frase]
        guardar_json(RUTA_COMANDOS, self.comandos)

    # ------------------------------------------------------------------ Conóceme
    def fin_sesion_cara(self, ses):
        """Qué se aprende al terminar cada sesión guiada de cara."""
        if ses == "cara":
            self.calibrar_con_conoceme()
            if self.cfg.get("afinar_auto", True):
                time.sleep(6)
                self.reentrenar("afinar", auto=True)
        elif ses == "bostezo":
            import numpy as np
            mb = getattr(self, "_mar_bostezos", [])
            if len(mb) > 30:
                cal = dict(self.cfg.get("calibracion") or {})
                cal["mar_bostezo"] = round(float(np.percentile(mb, 85)), 4)
                self.cfg["calibracion"] = cal
                self.guardar_config()
                if self.calib is not None:
                    self.calib.mar_bostezo = cal["mar_bostezo"]
                self.evento("Bostezos calibrados", f"tu bostezo abre la boca a MAR {cal['mar_bostezo']:.2f}", "monitoreo")
            self._mar_bostezos = []
            if self.cfg.get("afinar_auto", True):
                time.sleep(4)
                self.reentrenar("bocas", auto=True)  # la CNN de boca con tus bostezos, habla y boca cerrada
        elif ses == "normal":
            import numpy as np
            ap = [f["p_abierto"] for f, e in self.muestras_fatiga if e == 0 and f.get("p_abierto") is not None]
            if ap and self.ind is not None:
                self.ind.base_ap = float(np.percentile(ap, 60))  # línea base de «ojos cansados» = tu normal de hoy
            self.entrenar_fatiga_personal()
        elif ses == "cansado":
            self.entrenar_fatiga_personal()

    def fatiga_muestra(self, feats):
        """El motor la llama cada 0.5 s: durante «Mi estado normal» / «Actuar cansado» guarda las características."""
        c = self.captura
        if not c or c.get("fin") or c.get("sesion") not in ("normal", "cansado") or feats is None:
            return
        if time.time() < c["t_paso"] + 1.5:  # cuenta regresiva y primer segundo del paso: se ignora
            return
        etiqueta = SESIONES_CARA[c["sesion"]][c["paso"]][5]
        self.muestras_fatiga.append((dict(feats), etiqueta))
        with self.candado:
            c["n"] += 1
            c["total"] += 1

    def entrenar_fatiga_personal(self):
        """Regresión logística con tus muestras normal/cansado (todas las sesiones guardadas)."""
        import fatiga_personal as fp
        ruta_m = os.path.join(AQUI, "logs", "app", "muestras_fatiga.jsonl")
        try:
            nuevas = [m for m in self.muestras_fatiga if not m[0].get("_guardada")]
            with open(ruta_m, "a", encoding="utf-8") as f:
                for feats, e in nuevas:
                    f.write(json.dumps({"f": feats, "e": e}) + "\n")
                    feats["_guardada"] = True
            todas = []
            with open(ruta_m, encoding="utf-8") as f:
                for ln in f:
                    d = json.loads(ln)
                    todas.append((d["f"], d["e"]))
        except OSError as ex:
            self.aviso(f"No pude guardar las muestras de fatiga: {ex}")
            return
        n0 = sum(1 for _, e in todas if e == 0)
        n1 = len(todas) - n0
        if n0 < 40 or n1 < 40:
            falta = "«Actuar cansado»" if n1 < 40 else "«Mi estado normal»"
            self.evento("Modelo personal de fatiga", f"faltan muestras: normal {n0}, cansado {n1}. Haz {falta}.", "info")
            self.fatiga_info = {"estado": "faltan", "n_normal": n0, "n_cansado": n1}
            return
        try:
            m = fp.entrenar(todas, ruta=os.path.join(AQUI, fp.RUTA))
        except Exception as ex:  # noqa: BLE001
            self.aviso(f"No pude entrenar el modelo personal: {ex}")
            return
        self.fatiga_info = {"estado": "listo", "n_normal": m["n_normal"], "n_cansado": m["n_cansado"],
                            "exactitud": m["exactitud_cv"], "pesos": fp.explicar_pesos(m)}
        self.recargar_personal = True
        self.evento("Modelo personal de fatiga listo", f"exactitud {m['exactitud_cv'] * 100:.0f} % con {len(todas)} muestras tuyas", "monitoreo")
        self.decir(f"Entrené tu modelo personal de fatiga. Acierta el {m['exactitud_cv'] * 100:.0f} por ciento.")
        self.anim("confeti", forzar=True)

    def calibrar_con_conoceme(self):
        """Umbrales personales con lo medido en cada paso: 0 ojos abiertos · 1 cerrados · 3 bostezo."""
        import numpy as np
        m = self._calib_pasos
        cal = dict(self.cfg.get("calibracion") or {})
        try:
            if m.get(0) and len(m[0]["ear"]) > 20:
                cal["ear_abierto"] = float(np.median(m[0]["ear"]))
                cal["mar_cerrada"] = float(np.percentile(m[0]["mar"], 50))
                cal["pitch_base"] = float(np.median(m[0]["pitch"]))
            if m.get(1) and len(m[1]["ear"]) > 20:
                cal["ear_cerrado"] = float(np.percentile(m[1]["ear"], 40))
            if m.get(3) and len(m[3]["mar"]) > 20:
                cal["mar_bostezo"] = float(np.percentile(m[3]["mar"], 85))
        except Exception as e:  # noqa: BLE001
            print(f"Calibración: {e}")
            return
        if cal.get("ear_abierto") and cal.get("ear_cerrado") and cal["ear_cerrado"] >= cal["ear_abierto"] * 0.9:
            cal.pop("ear_cerrado")  # no cerró los ojos de verdad: no se usa
        if cal.get("mar_bostezo") and cal.get("mar_cerrada") is not None and cal["mar_bostezo"] < cal["mar_cerrada"] + 0.15:
            cal.pop("mar_bostezo")  # no abrió la boca lo suficiente
        cal = {k: round(v, 4) for k, v in cal.items() if v is not None}
        self.cfg["calibracion"] = cal
        self.guardar_config()
        if self.calib is not None:
            for k, v in cal.items():
                setattr(self.calib, k, v)
        self.evento("Calibración personal lista", " · ".join(f"{k} {v:.2f}" for k, v in cal.items()), "monitoreo")
        self._calib_pasos = {}

    def captura_iniciar(self, tipo):
        self._calib_pasos = {}
        sesion = tipo if tipo in SESIONES_CARA else ("voz" if tipo == "voz" else "cara")
        with self.candado:
            self.captura = {"tipo": "voz" if sesion == "voz" else "cara", "sesion": sesion, "paso": 0, "t_paso": time.time() + 3,
                            "n": 0, "total": 0, "fin": False}
        self.evento("Conóceme", "sesión guiada: " + NOMBRE_SESION.get(sesion, "voz"), "info")
        self.anim("escanear", forzar=False)
        if sesion in SESIONES_CARA:
            intro = {"cara": "Vamos a conocernos. ", "normal": "Vamos a ver cómo eres cuando estás bien. ",
                     "cansado": "Ahora actúa como si tuvieras mucho sueño. ", "bostezo": "Vamos a practicar bostezos. "}[sesion]
            self.decir(intro + SESIONES_CARA[sesion][0][0])
        else:
            self.decir(f"Presiona HABLAR y di {PASOS_VOZ[0][1]}. Cinco veces.")

    def captura_cancelar(self):
        with self.candado:
            self.captura = None

    def captura_cuadro(self, img, cajas, t, rp=None):
        """El motor la llama con cada cuadro: guarda recortes del paso actual de la sesión guiada de cara
        y, con los 68 puntos, mide tu EAR y MAR en cada paso para calibrar los umbrales."""
        c = self.captura
        if not c or c["tipo"] != "cara" or c.get("fin"):
            return
        pasos = SESIONES_CARA[c.get("sesion", "cara")]
        paso = pasos[c["paso"]]
        if t < c["t_paso"]:
            return  # cuenta regresiva antes de cada paso
        if paso[3] == "bostezo" and rp is not None:  # solo los cuadros con la boca realmente abierta cuentan
            c["mar_max"] = max(c.get("mar_max", 0.0), rp["mar"])
            self._mar_bostezos = getattr(self, "_mar_bostezos", [])
            self._mar_bostezos.append(rp["mar"])
        if rp is not None and abs(rp["yaw"]) < 25 and t - c["t_paso"] > 1.0:
            m = self._calib_pasos.setdefault(c["paso"], {"ear": [], "mar": [], "pitch": []})
            m["ear"].append(rp["ear"])
            m["mar"].append(rp["mar"])
            m["pitch"].append(rp["pitch"])
        if t - c["t_paso"] >= paso[4]:
            with self.candado:
                if c["paso"] + 1 >= len(pasos):
                    c["fin"] = True
                    ses = c.get("sesion", "cara")
                    self.evento(f"Conóceme · {NOMBRE_SESION[ses]} terminado", f"{c['total']} muestras nuevas", "monitoreo")
                    self.anim("feliz")
                    self.decir(FIN_SESION[ses])
                    threading.Thread(target=self.fin_sesion_cara, args=(ses,), daemon=True).start()
                else:
                    c["paso"] += 1
                    c["t_paso"] = t + 3
                    c["n"] = 0
                    c["mar_max"] = 0.0
                    self.decir(pasos[c["paso"]][0])
                    self.anim("flash")
            return
        if cajas is None or t - c.get("t_foto", 0) < 0.25:
            return
        c["t_foto"] = t
        base = self.carpeta_vision("_app")
        sello = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        import cv2
        ojos, boca = cajas
        guardadas = 0
        if paso[2]:
            for k, (x0, y0, x1, y1) in enumerate(ojos):
                rec = img[max(0, y0):y1, max(0, x0):x1]
                if rec.size:
                    os.makedirs(os.path.join(base, "ojos", paso[2]), exist_ok=True)
                    cv2.imwrite(os.path.join(base, "ojos", paso[2], f"{sello}_{'izq' if k == 0 else 'der'}.png"), rec)
                    guardadas += 1
        boca_ok = True
        if paso[3] == "bostezo" and rp is not None and self.calib is not None:
            mc = self.calib.mar_cerrada if self.calib.mar_cerrada is not None else 0.05
            boca_ok = rp["mar"] > max(mc + 0.15, 0.6 * c.get("mar_max", 0.0))
        if paso[3] and boca and boca_ok:
            x0, y0, x1, y1 = boca
            rec = img[max(0, y0):y1, max(0, x0):x1]
            if rec.size:
                os.makedirs(os.path.join(base, "boca", paso[3]), exist_ok=True)
                cv2.imwrite(os.path.join(base, "boca", paso[3], f"{sello}_boca.png"), rec)
                guardadas += 1
        with self.candado:
            c["n"] += guardadas
            c["total"] += guardadas

    # ------------------------------------------------------------------ aprendizaje en segundo plano
    def fondo_cuadro(self, img, cajas, p_ojos, probs_boca, t):
        if not self.cfg.get("fondo") or cajas is None or self.captura:
            return
        if t - getattr(self, "_t_fondo", 0) < 2.0:
            return
        self._t_fondo = t
        import cv2
        base = self.carpeta_vision("_fondo")
        sello = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        ojos, boca = cajas

        def guardar(rec, sub, nombre):
            if rec is None or not rec.size:
                return
            d = os.path.join(base, sub)
            os.makedirs(d, exist_ok=True)
            cv2.imwrite(os.path.join(d, nombre), rec)

        if p_ojos is not None:
            rec = img[max(0, ojos[0][1]):ojos[0][3], max(0, ojos[0][0]):ojos[0][2]]
            if p_ojos >= 0.92:
                guardar(rec, os.path.join("ojos", "abiertos"), f"{sello}_izq.png")
            elif p_ojos <= 0.08:
                guardar(rec, os.path.join("ojos", "cerrados"), f"{sello}_izq.png")
            elif 0.35 <= p_ojos <= 0.65 and t - getattr(self, "_t_duda", 0) > 10:
                self._t_duda = t
                guardar(rec, "dudosas", f"{sello}_ojos_{p_ojos:.2f}.png")
        if probs_boca is not None and boca:
            x0, y0, x1, y1 = boca
            rec = img[max(0, y0):y1, max(0, x0):x1]
            k = int(probs_boca.argmax())
            clases = ["cerrada", "bostezo", "hablando"]
            if probs_boca[k] >= 0.92 and (k != 0 or t - getattr(self, "_t_cerrada", 0) > 20):  # cerradas: 1 cada 20 s
                guardar(rec, os.path.join("boca", clases[k]), f"{sello}_boca.png")
                if k == 0:
                    self._t_cerrada = t
            elif (probs_boca[k] < 0.6 and t - getattr(self, "_t_duda_b", 0) > 10) or t - getattr(self, "_t_duda_b", 0) > 45:
                self._t_duda_b = t
                guardar(rec, "dudosas", f"{sello}_boca-{clases[k]}_{probs_boca[k]:.2f}.png")
        if t - getattr(self, "_t_limite", 0) > 60:
            self._t_limite = t
            threading.Thread(target=self._recortar_fondo, daemon=True).start()

    def _recortar_fondo(self):
        base = self.carpeta_vision("_fondo")
        limite = float(self.cfg.get("fondo_limite_mb") or 500) * 1024 * 1024
        if tam_carpeta(base) <= limite:
            return
        archivos = sorted(glob.glob(os.path.join(base, "ojos", "*", "*.png")) + glob.glob(os.path.join(base, "boca", "*", "*.png")),
                          key=os.path.getmtime)
        total = tam_carpeta(base)
        for a in archivos:
            if total <= 0.9 * limite:
                break
            try:
                total -= os.path.getsize(a)
                os.remove(a)
            except OSError:
                pass

    def fondo_resumen(self):
        base = self.carpeta_vision("_fondo")

        def contar(*partes):
            return len(glob.glob(os.path.join(base, *partes)))
        return {"ojos": contar("ojos", "*", "*.png"), "boca": contar("boca", "*", "*.png"), "dudosas": contar("dudosas", "*.png"),
                "mb": round(tam_carpeta(base) / 1024 / 1024, 1) if os.path.isdir(base) else 0.0,
                "limite": self.cfg.get("fondo_limite_mb"), "carpeta": base,
                "clips_voz": len(glob.glob(os.path.join(AQUI, "logs", "voz_pc", "*.wav")))}

    def dudosas(self):
        base = os.path.join(self.carpeta_vision("_fondo"), "dudosas")
        lista = []
        for ruta in sorted(glob.glob(os.path.join(base, "*.png")), reverse=True)[:24]:
            nombre = os.path.basename(ruta)
            partes = nombre[:-4].split("_")
            tipo = partes[-2] if len(partes) >= 2 else "ojos"
            conf = partes[-1]
            if tipo.startswith("boca-"):
                lista.append({"nombre": nombre, "tipo": "boca", "cree": tipo[5:], "conf": conf,
                              "opciones": ["cerrada", "bostezo", "hablando"]})
            else:
                p = float(conf) if conf.replace(".", "").isdigit() else 0.5
                lista.append({"nombre": nombre, "tipo": "ojos", "cree": "abiertos" if p >= 0.5 else "cerrados",
                              "conf": f"{max(p, 1 - p):.0%}", "opciones": ["abiertos", "cerrados"]})
        return lista

    def dudosa_etiquetar(self, nombre, clase):
        nombre = os.path.basename(nombre)
        base = self.carpeta_vision("_fondo")
        origen = os.path.join(base, "dudosas", nombre)
        if not os.path.exists(origen):
            return
        if clase == "descartar":
            os.remove(origen)
            return
        sub = "ojos" if clase in ("abiertos", "cerrados") else "boca"
        destino = os.path.join(base, sub, clase)
        os.makedirs(destino, exist_ok=True)
        shutil.move(origen, os.path.join(destino, nombre))
        self.anim("asiente", min_s=3)

    def respirar(self, ciclos=4):
        """Respiración guiada: 4 ciclos de 8 s (4 inhala, 4 exhala). El display muestra el círculo y la app
        también (la animación «respirar» del firmware dura 8 s y se repite en cada ciclo)."""
        if self.respiracion["activa"]:
            return
        self.respiracion.update(activa=True, inicio=time.time() + 4.0, ciclos=ciclos)
        self.evento("Respiración guiada", f"{ciclos} respiraciones de 8 s", "monitoreo")

        def guiar():
            self.decir("Vamos a respirar juntos. Inhala cuando el círculo crezca y exhala cuando se encoja.")
            time.sleep(4.0)
            for _ in range(ciclos):
                if not self.respiracion["activa"]:
                    break
                self.anim("respirar", forzar=True)
                time.sleep(8.0)
            if self.respiracion["activa"]:
                self.decir("Muy bien. Tu cuerpo te lo agradece.")
                self.anim("feliz", forzar=True)
            self.respiracion["activa"] = False
        threading.Thread(target=guiar, daemon=True).start()

    def cuidar_vista(self, t, caja, ancho_img, v):
        """20-20-20, distancia a la pantalla (tamaño de la cara) y parpadeo bajo. Avisos espaciados."""
        if not self.cfg.get("cuidado_vista", True) or self.disp.get("pausa") or caja is None:
            return
        cv = self.vista_ojos
        ahora = time.time()
        if ahora - cv["t2020"] >= 20 * 60:
            cv["t2020"] = ahora
            cv["aviso"] = "👀 20-20-20: mira algo lejano 20 s"
            self.evento("Regla 20-20-20", "mira algo a 6 metros durante 20 segundos", "precaucion")
            self.decir("Regla 20-20-20: mira algo lejano durante veinte segundos. Tus ojos descansan.")
            self.anim("mirar", forzar=True)
        w = caja[2] / float(ancho_img)
        if cv["ancho_base"] is None:
            cv["anchos"].append(w)
            if len(cv["anchos"]) >= 240:  # ~2 min de evaluaciones
                cv["ancho_base"] = float(sorted(cv["anchos"])[len(cv["anchos"]) // 2])
        base = cv["ancho_base"] or 0.30
        if w > max(base * 1.4, 0.42):
            cv["t_cerca"] = cv["t_cerca"] or ahora
            if ahora - cv["t_cerca"] > 12 and ahora - cv["t_aviso_cerca"] > 300:
                cv["t_aviso_cerca"] = ahora
                cv["aviso"] = "📏 Estás muy cerca de la pantalla"
                self.evento("Muy cerca de la pantalla", "aléjate a un brazo de distancia", "precaucion")
                self.decir("Estás muy cerca de la pantalla. Aléjate a un brazo de distancia.")
        else:
            cv["t_cerca"] = 0.0
        if ahora - self.inicio > 180 and v.get("parpadeos", 15) < 6:
            cv["t_parp_bajo"] = cv["t_parp_bajo"] or ahora
            if ahora - cv["t_parp_bajo"] > 120 and ahora - cv["t_aviso_parp"] > 600:
                cv["t_aviso_parp"] = ahora
                cv["aviso"] = "💧 Parpadeas poco: tus ojos se resecan"
                self.evento("Parpadeo bajo", f"{v.get('parpadeos', 0):.0f} parpadeos por minuto (lo normal es 15–20)", "precaucion")
                self.decir("Casi no estás parpadeando. Parpadea varias veces para que tus ojos no se resequen.")
        else:
            cv["t_parp_bajo"] = 0.0

    def reporte_pdf(self, archivo=None):
        """Reporte de una sesión (gráfica, resumen, eventos, recomendaciones) en PDF con matplotlib."""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages
        ruta = self.ruta_sesion if not archivo else os.path.join(CARPETA_SESIONES, os.path.basename(archivo))
        with open(ruta, encoding="utf-8") as f:
            datos = list(csv.DictReader(f))
        if not datos:
            raise ValueError("la sesión no tiene datos")
        seg = [float(d["seg"]) / 60 for d in datos]
        fat = [float(d["fatiga"]) for d in datos]
        alertas, ant = 0, "monitoreo"
        tiempo = {"monitoreo": 0, "precaucion": 0, "alerta": 0, "critico": 0}
        for d in datos:
            e = d.get("estado", "monitoreo")
            tiempo[e] = tiempo.get(e, 0) + 5
            if e in ("alerta", "critico") and ant not in ("alerta", "critico"):
                alertas += 1
            ant = e
        nombre = os.path.basename(ruta)[7:-4]
        try:
            fecha = dt.datetime.strptime(nombre, "%Y%m%d_%H%M").strftime("%d/%m/%Y %H:%M")
        except ValueError:
            fecha = nombre
        prom, mx = sum(fat) / len(fat), max(fat)
        dur = seg[-1]
        recom = []
        if mx >= 80:
            recom.append("Llegaste a nivel crítico: evita sesiones largas sin pausas y duerme mejor la noche anterior.")
        if prom >= 35:
            recom.append("Tu fatiga promedio fue de precaución: programa un descanso de 5 min cada 45 min.")
        if alertas >= 3:
            recom.append(f"Hubo {alertas} alertas: considera cambiar de actividad o tomar una siesta corta (20 min).")
        if dur > 50 and self.stats.get("descansos", 0) == 0:
            recom.append("No tomaste descansos: la regla 20-20-20 y pausas activas reducen el cansancio visual.")
        if not recom:
            recom.append("¡Buena sesión! Mantuviste niveles bajos de fatiga. Sigue con tus pausas.")
        salida = os.path.join(CARPETA_SESIONES, f"reporte_{nombre}.pdf")
        fondo, tinta, menta = "#14162b", "#f5efe4", "#6fd6c4"
        with PdfPages(salida) as pdf:
            fig = plt.figure(figsize=(8.27, 11.69), facecolor=fondo)  # A4
            fig.text(0.07, 0.95, "DESOFÍ · Reporte de sesión", fontsize=22, color=menta, weight="bold")
            fig.text(0.07, 0.925, f"{fecha} · {self.cfg.get('persona', '').capitalize()} · {dur:.0f} min", fontsize=11, color=tinta)
            tarjetas = [("Duración", f"{dur:.0f} min"), ("Fatiga promedio", f"{prom:.0f}"), ("Fatiga máxima", f"{mx:.0f}"), ("Alertas", f"{alertas}")]
            for i, (a, b) in enumerate(tarjetas):
                x = 0.07 + i * 0.225
                fig.patches.append(plt.Rectangle((x, 0.83), 0.2, 0.07, transform=fig.transFigure, color="#22244e"))
                fig.text(x + 0.012, 0.88, a, fontsize=9, color="#a7a6c8")
                fig.text(x + 0.012, 0.845, b, fontsize=18, color=tinta, weight="bold")
            ax = fig.add_axes([0.09, 0.52, 0.84, 0.27], facecolor="#1b1d40")
            for y0, y1, col in ((0, 35, "#6fd6c4"), (35, 60, "#f6cd61"), (60, 80, "#f5a46b"), (80, 100, "#ff7b8a")):
                ax.axhspan(y0, y1, color=col, alpha=0.10)
            ax.plot(seg, fat, color=menta, lw=2)
            ax.set_ylim(0, 100)
            ax.set_xlabel("minutos", color=tinta)
            ax.set_ylabel("fatiga (0–100)", color=tinta)
            ax.tick_params(colors=tinta)
            for sp in ax.spines.values():
                sp.set_color("#3a3d78")
            ax.set_title("Fatiga durante la sesión", color=tinta, loc="left")
            ax2 = fig.add_axes([0.09, 0.30, 0.38, 0.16], facecolor=fondo)
            nombres = ["Normal", "Precaución", "Alerta", "Crítico"]
            vals = [tiempo["monitoreo"] / 60, tiempo["precaucion"] / 60, tiempo["alerta"] / 60, tiempo["critico"] / 60]
            ax2.barh(nombres, vals, color=["#6fd6c4", "#f6cd61", "#f5a46b", "#ff7b8a"])
            ax2.set_title("Minutos en cada nivel", color=tinta, loc="left", fontsize=10)
            ax2.tick_params(colors=tinta, labelsize=8)
            for sp in ax2.spines.values():
                sp.set_visible(False)
            fig.text(0.55, 0.445, "Recomendaciones", fontsize=12, color=menta, weight="bold")
            import textwrap
            y = 0.42
            for r in recom:
                for k, ln in enumerate(textwrap.wrap(r, 46)):
                    fig.text(0.55, y, ("• " if k == 0 else "  ") + ln, fontsize=9, color=tinta)
                    y -= 0.018
                y -= 0.008
            fig.text(0.07, 0.25, "Eventos de la sesión", fontsize=12, color=menta, weight="bold")
            y = 0.225
            for ev in list(self.eventos)[:14] if archivo in (None, os.path.basename(self.ruta_sesion)) else []:
                fig.text(0.07, y, f"{ev.get('hora', '')}  {ev.get('texto', '')} — {str(ev.get('det', ''))[:70]}", fontsize=8, color=tinta)
                y -= 0.015
            fig.text(0.07, 0.03, "Generado por DESOFÍ · visión por computadora + CNN + lógica difusa · UNITEC Sistemas Inteligentes",
                     fontsize=7, color="#a7a6c8")
            pdf.savefig(fig, facecolor=fondo)
            plt.close(fig)
        return salida

    def fotos_ojos_propias(self):
        base = os.path.dirname(self.carpeta_vision(""))
        persona = self.cfg.get("persona", "persona")
        return len(glob.glob(os.path.join(base, f"{persona}*", "ojos", "*", "*.png")))

    def revisar_afinado(self):
        """Cada 10 min: si hay suficientes fotos nuevas (segundo plano + Conóceme), afina la CNN sola."""
        if not self.cfg.get("afinar_auto", True) or self.demo or self.entreno["estado"] == "corriendo" or self.captura:
            return
        n = self.fotos_ojos_propias()
        if n - int(self.cfg.get("afinar_ultimo_n") or 0) >= int(self.cfg.get("afinar_cada") or 300):
            self.evento("Aprendizaje automático", f"{n} fotos tuyas: afino la CNN de ojos en segundo plano", "info")
            self.reentrenar("afinar", auto=True)

    def fondo_borrar(self):
        base = self.carpeta_vision("_fondo")
        if os.path.isdir(base):
            shutil.rmtree(base, ignore_errors=True)
        self.evento("Se borraron las muestras de segundo plano", base, "info")

    # ------------------------------------------------------------------ reentrenar
    def reentrenar(self, modelo, auto=False):
        if self.entreno["estado"] == "corriendo":
            return
        self.entreno["auto"] = auto
        datos = self.cfg.get("datos") or ""
        py = sys.executable
        if py.lower().endswith("pythonw.exe"):  # abierta desde el ejecutable: los scripts necesitan python.exe para su salida
            py = py[:-len("pythonw.exe")] + "python.exe"
        if modelo == "voz":
            bat = os.path.join(os.path.dirname(AQUI), "05_voz", "8_entrenar_voz.bat")
            if os.path.exists(bat):
                subprocess.Popen(["cmd", "/c", "start", "DESOFI - entrenar voz", bat], cwd=os.path.dirname(bat))
                self.evento("Entrenamiento de voz abierto en otra ventana", "al terminar, vuelve a subir desofi_fw a la ESP32", "info")
            return
        if not os.path.isdir(datos):
            self.aviso(f"No encuentro {datos}: conecta la memoria (o cambia la carpeta de datos en Ajustes)")
            return
        if modelo == "afinar":
            base_m = self.modelo_ojos()
            if not base_m:
                self.aviso("No hay CNN de ojos para afinar: entrena una primero")
                return
            pasos = [[py, "-u", "afinar_cnn_ojos.py", "--modelo", base_m, "--propios", os.path.join(datos, "dataset_vision"),
                      "--persona", self.cfg.get("persona", "persona"), "--carpeta-salida", "modelos", "--nombre", "cnn_ojos_afinado"]]
            nombre = "cnn_ojos_afinado"
        elif modelo == "ojos":
            pasos = [[py, "-u", "preparar_ojos.py", "--mrl", os.path.join(datos, "datasets_publicos", "MRL", "mrlEyes_2018_01"),
                      "--cew", os.path.join(datos, "datasets_publicos", "CEW"), "--propios", os.path.join(datos, "dataset_vision"),
                      "--salida", os.path.join("datos_prep", "ojos_32.npz")],
                     [py, "-u", "entrenar_cnn_ojos.py", "--datos", os.path.join("datos_prep", "ojos_32.npz"), "--carpeta-salida", "modelos",
                      "--nombre", "cnn_ojos_app"]]
            nombre = "cnn_ojos_app"
        else:
            personas = [d for d in glob.glob(os.path.join(datos, "dataset_vision", "*")) if os.path.isdir(os.path.join(d, "boca"))]
            if not personas:
                self.aviso("No hay fotos de boca todavía: haz «Conóceme · Mi cara» primero")
                return
            pasos = [[py, "-u", "preparar_bocas.py", "--carpetas", *personas, "--salida", os.path.join("datos_prep", "bocas_48.npz")],
                     [py, "-u", "entrenar_cnn_bocas.py", "--datos", os.path.join("datos_prep", "bocas_48.npz"), "--carpeta-salida", "modelos",
                      "--nombre", "cnn_bocas_app"]]
            nombre = "cnn_bocas_app"
        self.entreno.update(modelo=modelo, estado="corriendo", resultado=None)
        if modelo == "afinar":
            self.cfg["afinar_ultimo_n"] = self.fotos_ojos_propias()
            self.guardar_config()
        self.entreno["log"].clear()
        self.anim("cargando", forzar=True)
        threading.Thread(target=self._correr_entreno, args=(pasos, nombre), daemon=True).start()

    def _correr_entreno(self, pasos, nombre):
        os.makedirs(os.path.join(AQUI, "datos_prep"), exist_ok=True)
        entorno = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        import re as _re
        self.entreno["epoca"] = None
        for ip, cmd in enumerate(pasos):
            self.entreno["subpaso"] = (ip, len(pasos))
            self.entreno["epoca"] = None
            self.entreno["log"].append("▶ " + os.path.basename(cmd[2]))
            try:
                p = subprocess.Popen(cmd, cwd=AQUI, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace", env=entorno,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                for linea in p.stdout:
                    linea = linea.rstrip()
                    if linea:
                        self.entreno["log"].append(linea[-160:])
                        m_ep = _re.search(r"Epoch (\d+)/(\d+)", linea)
                        if m_ep:
                            self.entreno["epoca"] = (int(m_ep.group(1)), int(m_ep.group(2)))
                p.wait()
            except OSError as e:
                self.entreno["log"].append(f"No se pudo correr: {e}")
                self.entreno["estado"] = "error"
                self.anim("pregunta", forzar=True)
                return
            if p.returncode == 2 and nombre == "cnn_ojos_afinado":  # terminó bien pero no mejoró: se queda el actual
                self.entreno.update(estado="sin_mejora")
                self.evento("Afinado: el modelo actual sigue siendo mejor", "se juntan más fotos y se vuelve a intentar", "info")
                return
            if p.returncode != 0:
                self.entreno["estado"] = "error"
                self.anim("pregunta", forzar=True)
                return
        res = leer_json(os.path.join(AQUI, "modelos", nombre + "_resultados.json"), {})
        nuevo = (res.get("prueba_total") or res.get("prueba") or {}).get("exactitud")
        actual_ruta = self.modelo_ojos() if nombre.startswith("cnn_ojos") else self.modelo_bocas()
        actual = None
        if actual_ruta:
            r2 = leer_json(os.path.join(AQUI, actual_ruta.replace(".keras", "_resultados.json")), {})
            actual = (r2.get("prueba_total") or r2.get("prueba") or {}).get("exactitud")
        self.entreno.update(estado="listo", resultado={"nombre": nombre, "nuevo": nuevo, "actual": actual,
                                                         "ruta": os.path.join("modelos", nombre + ".keras"),
                                                         "usuario": (res.get("usuario") or {}).get("exactitud"),
                                                         "usuario_antes": (res.get("usuario_antes") or {}).get("exactitud")})
        self.anim("confeti", forzar=True)
        self.evento("Entrenamiento terminado", f"{nombre}: exactitud {nuevo}", "monitoreo")
        if nombre == "cnn_ojos_afinado" and self.entreno.get("auto"):  # afinado automático: solo se guarda si mejoró
            self.decir("Terminé de aprender tu cara. Ya uso el modelo nuevo.")
            self.usar_modelo_nuevo()
        elif nombre.startswith("cnn_bocas") and self.entreno.get("auto") and (actual is None or (nuevo or 0) >= actual):
            self.decir("Terminé de aprender tus bostezos. Ya uso el modelo nuevo de la boca.")
            self.usar_modelo_nuevo()

    def inventario_datos(self):
        """Cuántos datos tiene DESOFÍ para aprender (todo lo recopilado por cualquier vía)."""
        base = os.path.dirname(self.carpeta_vision(""))
        persona = self.cfg.get("persona", "persona")

        def contar(sub, clase):
            return len(glob.glob(os.path.join(base, f"{persona}*", sub, clase, "*.png")))
        inv = {"ojos_abiertos": contar("ojos", "abiertos"), "ojos_cerrados": contar("ojos", "cerrados"),
               "boca_cerrada": contar("boca", "cerrada"), "boca_bostezo": contar("boca", "bostezo"),
               "boca_hablando": contar("boca", "hablando"), "fatiga_normal": 0, "fatiga_cansado": 0,
               "voz_clips": len(glob.glob(os.path.join(AQUI, "logs", "voz_pc", "*.wav"))),
               "dudosas": len(glob.glob(os.path.join(self.carpeta_vision("_fondo"), "dudosas", "*.png")))}
        try:
            with open(os.path.join(AQUI, "logs", "app", "muestras_fatiga.jsonl"), encoding="utf-8") as f:
                for ln in f:
                    inv["fatiga_cansado" if '"e": 1' in ln else "fatiga_normal"] += 1
        except OSError:
            pass
        inv["ojos"] = inv["ojos_abiertos"] + inv["ojos_cerrados"]
        inv["boca"] = inv["boca_cerrada"] + inv["boca_bostezo"] + inv["boca_hablando"]
        return inv

    def estimar(self, paso, inv):
        """Segundos estimados por paso. Se corrige solo: guarda cuánto tardó la última vez en tu laptop."""
        hist = (self.cfg.get("duraciones_entreno") or {}).get(paso)
        base = {"fatiga": 3, "afinar": 30 + inv["ojos"] * 0.012, "bocas": 60 + inv["boca"] * 0.06, "ojos": 25 * 60}[paso]
        if hist:  # escala la última duración por la cantidad de datos de ahora
            n_ant = max(1, hist.get("n", 1))
            n_ahora = max(1, {"afinar": inv["ojos"], "bocas": inv["boca"]}.get(paso, n_ant))
            return round(0.4 * base + 0.6 * hist["seg"] * (0.5 + 0.5 * n_ahora / n_ant))
        return round(base)

    def todo_progreso(self):
        td = self.todo
        if not td.get("pasos"):
            return td
        ahora = time.time()
        hecho, total, faltan = 0.0, 0.0, 0.0
        for q in td["pasos"]:
            est = max(1.0, q.get("est", 30))
            total += est
            if q["estado"] in ("mejor", "igual", "omitido", "error"):
                hecho += est
            elif q["estado"] == "corriendo":
                trans = ahora - q.get("t0", ahora)
                frac = min(0.97, trans / est)
                ep = self.entreno.get("epoca") if q["id"] != "fatiga" else None
                sp = self.entreno.get("subpaso")
                if ep and sp:  # épocas reales de Keras: más exacto que el tiempo
                    frac_ep = (sp[0] + ep[0] / max(1, ep[1])) / max(1, sp[1])
                    frac = max(frac * 0.3 + frac_ep * 0.7, 0.02)
                    q["epoca"] = f"época {ep[0]} de {ep[1]}"
                hecho += est * frac
                faltan += max(0.0, est * (1 - frac))
                q["pct"] = round(frac * 100)
            else:
                faltan += est
        out = dict(td)
        out["pct"] = round(100 * hecho / total) if total else 0
        out["faltan_seg"] = 0 if td.get("estado") == "listo" else round(faltan)
        out["transcurrido"] = round((td.get("fin") or ahora) - td.get("inicio", ahora))
        out["log"] = (list(self.entreno.get("log") or [])[-1:] or [""])[0] if td.get("estado") == "corriendo" else ""
        return out

    def entrenar_todo(self, completo=False):
        """UN SOLO BOTÓN: junta todo lo que DESOFÍ ha recopilado (Conóceme, segundo plano, dudosas que
        etiquetaste, sesiones normal/cansado/bostezos) y entrena todos los modelos uno tras otro. Al final se
        queda, para cada uno, con el que tenga MAYOR exactitud (el nuevo solo reemplaza al actual si es mejor)."""
        if self.todo.get("estado") == "corriendo" or self.entreno["estado"] == "corriendo":
            return
        pasos = []
        if completo:
            pasos.append(("ojos", "CNN de ojos · reentrenamiento completo (20–40 min)"))
        pasos += [("fatiga", "Modelo personal de fatiga (normal vs cansado)"),
                  ("afinar", "CNN de ojos · afinada con todas tus fotos"),
                  ("bocas", "CNN de boca · bostezo, habla y callado")]
        inv = self.inventario_datos()
        self.todo = {"estado": "corriendo", "inicio": time.time(), "datos": inv,
                     "pasos": [{"id": k, "nombre": n, "estado": "pendiente", "detalle": "", "est": self.estimar(k, inv)} for k, n in pasos]}
        self.evento("Entrenar todo", f"{len(pasos)} modelos con todos tus datos", "info")
        self.decir("Voy a entrenar todo con tus datos. Puedes seguir usándome mientras tanto.")
        self.anim("cargando", forzar=True)

        def pct(x):
            return f"{x * 100:.1f} %" if isinstance(x, (int, float)) else "—"

        def trabajo():
            elegido = {}  # clave de config → (ruta, exactitud)
            for paso in self.todo["pasos"]:
                paso["estado"] = "corriendo"
                paso["t0"] = time.time()
                k = paso["id"]
                self.entreno.update(estado="libre", resultado=None, epoca=None, subpaso=None)
                try:
                    if k == "fatiga":
                        self.entrenar_fatiga_personal()
                        fi = self.fatiga_info
                        if fi.get("estado") == "listo":
                            paso.update(estado="mejor", detalle=f"exactitud {pct(fi['exactitud'])} con {fi['n_normal'] + fi['n_cansado']} muestras tuyas")
                        else:
                            paso.update(estado="omitido", detalle=f"faltan muestras (normal {fi.get('n_normal', 0)}, cansado {fi.get('n_cansado', 0)}): haz las sesiones de fatiga")
                        continue
                    self.reentrenar(k, auto=False)
                    time.sleep(1)
                    while self.entreno["estado"] == "corriendo":
                        time.sleep(2)
                    est, r = self.entreno["estado"], self.entreno.get("resultado") or {}
                    if est == "libre":  # ni siquiera arrancó (no hay datos o falta la carpeta)
                        paso.update(estado="omitido", detalle="no hay datos suficientes para este modelo todavía")
                    elif est == "sin_mejora":
                        paso.update(estado="igual", detalle="el modelo actual sigue siendo mejor: se queda")
                    elif est == "listo" and r:
                        nuevo, actual = r.get("nuevo"), r.get("actual")
                        clave = "cnn_ojos" if r["nombre"].startswith("cnn_ojos") else "cnn_bocas"
                        mejor = (actual is None) or (nuevo is not None and nuevo > actual) or k == "afinar"
                        previo = elegido.get(clave)
                        if mejor and (previo is None or (nuevo or 0) > previo[1]):
                            elegido[clave] = (r["ruta"], nuevo or 0)
                            extra = f" · contigo {pct(r.get('usuario_antes'))} → {pct(r.get('usuario'))}" if r.get("usuario") is not None else ""
                            paso.update(estado="mejor", detalle=f"{pct(actual)} → {pct(nuevo)}{extra} · se usa el nuevo")
                        else:
                            paso.update(estado="igual", detalle=f"nuevo {pct(nuevo)} vs actual {pct(actual)}: se queda el actual")
                    else:
                        cola = list(self.entreno.get("log") or [])[-2:]
                        paso.update(estado="omitido" if k == "bocas" else "error",
                                    detalle=("no hay suficientes muestras · " if k == "bocas" else "") + " ".join(cola)[-160:])
                except Exception as e:  # noqa: BLE001
                    paso.update(estado="error", detalle=str(e)[:160])
                finally:
                    paso["seg"] = round(time.time() - paso["t0"])
                    if paso["estado"] in ("mejor", "igual"):  # aprende cuánto tarda en tu laptop
                        dur = dict(self.cfg.get("duraciones_entreno") or {})
                        dur[k] = {"seg": paso["seg"], "n": {"afinar": inv["ojos"], "bocas": inv["boca"]}.get(k, 1)}
                        self.cfg["duraciones_entreno"] = dur
            for clave, (ruta, _) in elegido.items():
                self.cfg[clave] = ruta
            if elegido:
                self.guardar_config()
                self.reiniciar_motor()
            self.guardar_config()
            mejoras = sum(1 for q in self.todo["pasos"] if q["estado"] == "mejor")
            self.todo.update(estado="listo", fin=time.time(), mejoras=mejoras)
            self.evento("Entrenar todo terminado", f"{mejoras} modelo(s) mejoraron y ya se usan", "monitoreo")
            self.decir(f"Terminé de entrenar todo. {mejoras} modelos mejoraron y ya los estoy usando." if mejoras
                       else "Terminé. Tus modelos actuales siguen siendo los mejores.")
            threading.Timer(6.0, self.anim, args=("confeti",), kwargs={"forzar": True}).start()
        threading.Thread(target=trabajo, daemon=True).start()

    def usar_modelo_nuevo(self):
        r = self.entreno.get("resultado")
        if not r:
            return
        clave = "cnn_ojos" if r["nombre"].startswith("cnn_ojos") else "cnn_bocas"
        self.cfg[clave] = r["ruta"]
        self.guardar_config()
        self.reiniciar_motor()
        threading.Timer(8.0, self.anim, args=("feliz",)).start()

    # ------------------------------------------------------------------ motor
    def arrancar_motor(self):
        self.motor = MotorDemo(self) if self.demo else Motor(self)
        self.motor.start()

    def reiniciar_motor(self):
        if self.motor:
            self.motor.parar()
            self.motor.join(timeout=5)
        self.vision.update(cargando=True, texto="Reiniciando…")
        self.arrancar_motor()

    # ------------------------------------------------------------------ estado para la interfaz
    def estado(self):
        self.t_poll = time.time()
        if self.entreno["estado"] == "corriendo" and time.time() - self.t_anim > 6:
            self.anim("cargando", forzar=True)  # se repite mientras entrena
        with self.candado:
            v = dict(self.vision)
            clave, nombre = nivel_de(v["fatiga"])
            d = dict(self.disp)
            d["conectado"] = self.demo or (d["ultimo"] and time.time() - d["ultimo"] < 6)
            ses = time.time() - self.inicio
            cap = None
            if self.captura:
                c = self.captura
                if c["tipo"] == "cara":
                    sesn = c.get("sesion", "cara")
                    pasos = SESIONES_CARA[sesn]
                    p = pasos[min(c["paso"], len(pasos) - 1)]
                    cuenta = max(0, int(math.ceil(c["t_paso"] - time.time())))
                    restante = max(0, int(p[4] - (time.time() - c["t_paso"]))) if not cuenta else p[4]
                    cap = {"tipo": "cara", "sesion": sesn, "nombre": NOMBRE_SESION[sesn], "fin_msg": FIN_SESION[sesn],
                           "paso": c["paso"], "total_pasos": len(pasos), "instruccion": p[0], "detalle": p[1],
                           "cuenta": cuenta, "restante": restante, "n": c["n"], "total": c["total"], "fin": c["fin"],
                           "pasos": [x[0] for x in pasos]}
                else:
                    p = PASOS_VOZ[min(c["paso"], len(PASOS_VOZ) - 1)]
                    cap = {"tipo": "voz", "paso": c["paso"], "total_pasos": len(PASOS_VOZ), "instruccion": f"Di «{p[1]}»" if p[0] != "_ruido" else "Silencio",
                           "detalle": f"Presiona HABLAR en DESOFÍ y suéltalo al terminar. {c['n']} de {p[2]}.", "n": c["n"], "veces": p[2],
                           "total": c.get("total", 0), "fin": c["fin"], "pasos": [x[1] for x in PASOS_VOZ]}
            return {
                "demo": self.demo, "vision": v, "nivel": clave, "nivel_nombre": nombre, "disp": d,
                "sesion_seg": int(ses), "puntos": list(self.puntos)[-720:],
                "stats": {"prom": round(self.stats["suma"] / self.stats["n"]) if self.stats["n"] else 0,
                          "max": round(self.stats["max"]), "alertas": self.stats["alertas"], "descansos": self.stats["descansos"]},
                "eventos": list(self.eventos)[:30], "voz": list(self.voz_hist)[:20], "avisos": list(self.avisos)[:5],
                "comandos": self.comandos, "acciones": ACCIONES, "wizard": self.wizard, "captura": cap,
                "afinar": {"auto": bool(self.cfg.get("afinar_auto", True)), "fotos": getattr(self, "_fotos_cache", 0),
                           "ultimo": int(self.cfg.get("afinar_ultimo_n") or 0), "cada": int(self.cfg.get("afinar_cada") or 300)},
                "calibracion": self.cfg.get("calibracion") or {},
                "respiracion": dict(self.respiracion), "ultima_respuesta": self.ultima_respuesta,
                "fatiga_personal": self.fatiga_info, "juego": self.vida.estado(), "voz_tarea": self.voz_tarea,
                "voz_preset": self.cfg.get("voz_preset"), "actualizacion": self.actualizacion(), "todo": self.todo_progreso(),
                "aviso_vista": self.vista_ojos.get("aviso", ""),
                "entreno": {"modelo": self.entreno["modelo"], "estado": self.entreno["estado"],
                            "log": list(self.entreno["log"])[-14:], "resultado": self.entreno["resultado"]},
                "min_sin_descanso": int((time.time() - self.t_ultimo_descanso) / 60),
            }


# =====================================================================================================
class Motor(threading.Thread):
    """Cámara + modelos + ESP32. La lógica de cada cuadro es la de desofi_vision.py."""

    def __init__(self, app):
        super().__init__(daemon=True)
        self.app, self.vivo = app, True
        self.enlace, self.voz_pc, self.cap = None, None, None

    def parar(self):
        self.vivo = False

    def _estado(self, **kw):
        if kw.get("texto"):
            print("Motor:", kw["texto"])
        with self.app.candado:
            self.app.vision.update(**kw)

    def run(self):
        try:
            self._run()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            self._estado(cargando=True, texto=f"Error en el motor: {e}")
        finally:
            if self.cap is not None:
                self.cap.release()
            if self.enlace:
                self.enlace.cerrar()

    def _conectar(self, reco):
        a, cfg = self.app, self.app.cfg
        puerto = cfg.get("puerto") or "auto"
        if puerto == "ninguno":
            a.disp.update(error="Sin DESOFÍ (así está en Ajustes): solo la cámara", puerto=None)
            return None
        if puerto == "auto":
            try:
                from serial.tools import list_ports
                ps = list(list_ports.comports())
            except ImportError:
                ps = []
            esp = [p for p in ps if p.vid == 0x303A]
            puerto = esp[0].device if esp else (ps[0].device if len(ps) == 1 else None)
        if not puerto:
            a.disp.update(error="No encuentro la ESP32: conéctala por el USB nativo", puerto=None)
            return None
        try:
            from desofi_vision import Enlace
            e = Enlace(puerto, int(cfg.get("baudios") or 115200), reco)
            a.disp.update(puerto=puerto, error=None, voz_pc=bool(reco and reco.disponible))
            print(f"ESP32: conectada en {puerto} · voz en la PC: {'sí' if reco and reco.disponible else 'no'}")
            a.evento("DESOFÍ conectada", f"USB · {puerto}", "monitoreo")
            return e
        except Exception as ex:  # noqa: BLE001
            msg = str(ex)
            if "PermissionError" in msg or "Acceso denegado" in msg or "could not open" in msg:
                msg = f"{puerto} está ocupado: cierra el Monitor Serie de Arduino u otro programa que lo use"
            a.disp.update(error=msg, puerto=puerto)
            a.aviso(f"No se pudo abrir {puerto}: {msg}")
            return None

    def _solo_enlace(self, reco, motivo):
        """La visión no arrancó, pero DESOFÍ sigue conectada: botones, voz y comandos se siguen mostrando."""
        self._estado(cargando=True, texto=motivo)
        a, t_rec = self.app, time.time()
        while self.vivo:
            if self.enlace:
                for m in self.enlace.leer():
                    a.mensaje_esp32(m)
                for linea in self.enlace.leer_voz():
                    print(linea)
            elif time.time() - t_rec > 10 and a.cfg.get("puerto") != "ninguno":
                t_rec = time.time()
                self.enlace = self._conectar(reco)
            time.sleep(0.05)

    def _run(self):
        import cv2
        import numpy as np
        from captura_rostros import PROPORCIONES, caja_rostro, sub_caja
        from desofi_vision import (CALENTAMIENTO_S, CLASES_BOCA, UMBRAL_ABIERTO, UMBRAL_BOSTEZO, UMBRAL_CERRADO, Indicadores,
                                   VozPC, detectar_rostro, preparar)
        from deteccion_rapida import Camara, DetectorYuNet
        from fatiga_v2 import IndicadoresV2, Suavizador, evaluar_v2
        from motor_difuso import arbol_decision, evaluar
        a, cfg = self.app, self.app.cfg

        # 1) voz y ESP32 primero: aunque la visión falle, los botones y la voz siguen llegando a la app
        reco = None
        if cfg.get("voz", "auto") != "off":
            try:
                reco = RecoApp(a, cfg.get("voz", "auto"))
                for av in reco.avisos:
                    a.aviso("Voz: " + av)
                a.reco = reco
            except Exception as e:  # noqa: BLE001
                a.aviso(f"Voz: no se pudo iniciar ({e})")
                reco = None
        motores = reco.describir() if reco and reco.disponible else "sin motores de voz en la PC (la ESP32 usa su propio modelo)"
        print("Voz:", motores)
        self._estado(motores=motores)
        self.enlace = self._conectar(reco)
        if cfg.get("frases_pc"):
            self.voz_pc = VozPC(os.path.join(AQUI, "voz_pc"))

        # 2) modelos. Rutas RELATIVAS a 04_vision: dlib no abre rutas con acentos («Desofí»)
        self._estado(cargando=True, texto="Cargando los modelos (TensorFlow tarda unos segundos)…")
        try:
            import tensorflow as tf
            det, yunet = None, None
            ruta_det = os.path.normpath(cfg.get("detector") or "modelos/detector_rostro_v1.svm")
            tipo_det = cfg.get("detector_tipo") or "yunet"
            if not cfg.get("usar_detector"):
                tipo_det = "fijo"
            if tipo_det == "yunet":
                try:
                    yunet = DetectorYuNet()
                except Exception as e:  # noqa: BLE001
                    a.aviso(f"YuNet no disponible ({e}): uso el detector HOG")
                    tipo_det = "hog"
            if tipo_det == "hog" and os.path.exists(ruta_det):
                import dlib
                try:
                    det = dlib.fhog_object_detector(ruta_det)
                except Exception:  # noqa: BLE001
                    try:
                        det = dlib.simple_object_detector(ruta_det)
                    except Exception as e:  # noqa: BLE001
                        a.aviso(f"No pude abrir el detector ({e}): uso la guía fija; centra tu cara")
                        det = None
            r_ojos, r_bocas = a.modelo_ojos(), a.modelo_bocas()
            if not r_ojos:
                return self._solo_enlace(reco, "No encuentro la CNN de ojos en modelos\\ (entrénala con 1_entrenar_cnn_ojos.bat)")
            cnn_ojos = tf.keras.models.load_model(os.path.normpath(r_ojos))
            cnn_bocas = tf.keras.models.load_model(os.path.normpath(r_bocas)) if r_bocas else None
            # 7 dic: llamar al modelo «en modo eager» cuesta ~18 ms por cuadro; compilado con tf.function, ~2 ms
            f_ojos = tf.function(tf.autograph.experimental.do_not_convert(lambda x: cnn_ojos(x, training=False)),
                                 input_signature=[tf.TensorSpec([None, 32, 32, 1], tf.float32)])
            f_bocas = tf.function(tf.autograph.experimental.do_not_convert(lambda x: cnn_bocas(x, training=False)),
                                  input_signature=[tf.TensorSpec([None, 48, 48, 1], tf.float32)]) if cnn_bocas is not None else None
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            return self._solo_enlace(reco, f"No se pudieron cargar los modelos: {e}")
        nombre_det = "YuNet (OpenCV)" if yunet else os.path.basename(ruta_det) if det else "guía fija (sin detector)"
        puntos = None
        if cfg.get("puntos_cara", True):
            try:
                from rostro_puntos import BocaTemporal, Cabeceo, Calibracion, PuntosRostro
                puntos = PuntosRostro()
                boca_t, cabeceo = BocaTemporal(), Cabeceo()
                a.calib = Calibracion(cfg.get("calibracion"))
                nombre_det += " + 68 puntos"
            except Exception as e:  # noqa: BLE001
                a.aviso(f"Sin los 68 puntos de la cara ({e}): bostezos y giro de cabeza menos precisos")
                puntos = None
        modelos = {"detector": nombre_det, "ojos": os.path.basename(r_ojos),
                   "bocas": (os.path.basename(r_bocas) + (" + MAR" if puntos else "")) if r_bocas else ("MAR (68 puntos)" if puntos else "sin entrenar todavía")}

        self._estado(texto="Abriendo la cámara…", motores=motores, modelos=modelos)
        backend = cv2.CAP_MSMF if cfg.get("motor_camara") == "msmf" and os.name == "nt" else (cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
        self.cap = Camara(int(cfg.get("camara") or 0), backend)  # lee en su propio hilo (más FPS, sin retraso)
        if not self.cap.isOpened():
            return self._solo_enlace(reco, "No se pudo abrir la cámara: cierra Zoom, Teams o la app Cámara y reinicia el motor (Ajustes)")
        print(f"Motor: cámara {cfg.get('camara')} abierta ({cfg.get('motor_camara')}) · modelos {modelos} · voz: {motores}")
        self._estado(cargando=False, texto="", camara=True)

        v2 = bool(cfg.get("fatiga_v2", True))
        ind = IndicadoresV2() if v2 else Indicadores()
        a.ind = ind if v2 else None
        suave = Suavizador()
        from fatiga_v2 import explicar
        from fatiga_personal import ModeloPersonal, VentanaCorta
        ventana = VentanaCorta()
        personal = ModeloPersonal(os.path.join(AQUI, "modelos", "fatiga_personal.json"))
        hist_f = collections.deque()       # (t, fatiga) para la predicción
        bostezos_ant, nivel_ant = 0, "monitoreo"
        historial = collections.deque(maxlen=3)
        n_cuadro, t_jpeg = -1, 0.0
        periodo_jpeg = 1.0 / max(5.0, float(cfg.get("fps_video") or 20))
        t_eval, t_reg, t_fps, n_fps, fps = -1.0, 0.0, time.time(), 0, 0.0
        fatiga, f_arbol, valores = 0.0, 0.0, ind.valores(0)
        ultima_caja, t_ultima, ojos_cerrados = None, -1e9, False
        t_reconectar = time.time()
        MENTA, CORAL, LUNA = (196, 214, 111), (122, 122, 255), (93, 201, 244)
        while self.vivo:
            n_cuadro, img = self.cap.leer(n_cuadro)
            if img is None:
                if self.cap.fallas > 20:
                    self._estado(texto="La cámara dejó de entregar imagen")
                continue
            t = time.time()
            gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            brillo = float(gris.mean())
            caja = None
            if yunet is not None:
                caja = yunet.detectar(img)
                if caja is not None:
                    ultima_caja, t_ultima = caja, t
                elif ultima_caja is not None and t - t_ultima <= 0.5:
                    caja = ultima_caja
            elif det is not None:
                caja = detectar_rostro(det, gris, float(cfg.get("umbral_detector") or 0.0))
                if caja is not None:
                    ultima_caja, t_ultima = caja, t
                elif ultima_caja is not None and t - t_ultima <= 1.0:
                    caja = ultima_caja
            else:
                caja = caja_rostro(img.shape[1], img.shape[0])

            ojos_cajas, boca_caja, estado_ojos, clase_boca, p_abierto, cerrado, bostezo, probs = [], None, None, None, None, None, False, None
            rp, girada = None, False
            if caja is not None and puntos is not None:
                try:
                    ojos_y = None
                    if yunet is not None and yunet.ultimo:
                        q = yunet.ultimo["puntos"]
                        ojos_y = (tuple(q[0]), tuple(q[1]))
                    rp = puntos.analizar(gris, caja, ojos_y)
                    if not a.captura:
                        a.calib.observar(rp)
                    base_p = a.calib.pitch_base or 0.0
                    girada = abs(rp["yaw"]) > 30 or abs(rp["pitch"] - base_p) > 28
                except Exception as e:  # noqa: BLE001
                    rp = None
                    if t - getattr(self, "_t_err_puntos", 0) > 30:
                        self._t_err_puntos = t
                        print(f"68 puntos: {e}")
            if caja is None:
                historial.clear()
            else:
                ojos_cajas = [sub_caja(caja, PROPORCIONES[k]) for k in ("ojo_izq", "ojo_der")]
                lote = [preparar(img[max(0, y0):y1, max(0, x0):x1], 32) for x0, y0, x1, y1 in ojos_cajas]
                lote = [o for o in lote if o is not None]
                if lote:
                    p_crudo = float(f_ojos(np.stack(lote)[..., None].astype("float32")).numpy().mean())
                    if rp is not None:  # CNN + EAR (geometría): más estable con lentes, luz rara o cara de lado
                        p_crudo = 0.55 * p_crudo + 0.45 * a.calib.p_ear(rp["ear"])
                    historial.append(p_crudo)
                    p_abierto = float(np.median(historial))
                    cerrado = p_abierto < (UMBRAL_ABIERTO if ojos_cerrados else UMBRAL_CERRADO)
                    ojos_cerrados = cerrado
                    estado_ojos = "cerrados" if cerrado else "abiertos"
                if girada:  # cabeza muy girada o agachada: los ojos no se cuentan (ni abiertos ni cerrados)
                    cerrado, estado_ojos = None, "no se ven (cabeza girada)"
                    historial.clear()
                boca_caja = sub_caja(caja, PROPORCIONES["boca"])
                if rp is not None:  # caja de la boca con los labios reales
                    bx0, by0 = rp["puntos"][48:68].min(axis=0)
                    bx1, by1 = rp["puntos"][48:68].max(axis=0)
                    mx, my = (bx1 - bx0) * 0.25, (by1 - by0) * 0.35 + 4
                    boca_caja = (int(bx0 - mx), int(by0 - my), int(bx1 + mx), int(by1 + my))
                probs_cnn = None
                if cnn_bocas is not None:
                    x0, y0, x1, y1 = boca_caja
                    b = preparar(img[max(0, y0):y1, max(0, x0):x1], 48)
                    if b is not None:
                        probs_cnn = f_bocas(b[None, ..., None].astype("float32")).numpy()[0]
                if rp is not None:
                    _, probs_mar, _ = boca_t.paso(t, rp["mar"], a.calib)
                    probs = probs_mar if probs_cnn is None else 0.65 * probs_mar + 0.35 * probs_cnn
                else:
                    probs = probs_cnn
                if probs is not None:
                    clase_boca = CLASES_BOCA[int(np.argmax(probs))]
                    bostezo = clase_boca == "bostezo" and probs[1] >= min(UMBRAL_BOSTEZO, 0.5)
                    if bostezo:
                        cerrado = None
            if v2:
                if rp is not None:
                    # ojos «cerrados» por EAR aunque la CNN no los vea (con la cabeza abajo la CNN no es confiable)
                    ojos_c = rp["ear"] < a.calib.umbral_ear()
                    ind.cabeceos, ind.cabeza_baja = cabeceo.paso(t, rp["pitch"], a.calib.pitch_base, ojos_c)
                ind.actualizar(t, cerrado, bostezo, p_abierto, bostezo_min_s=0.6)
            else:
                ind.actualizar(t, cerrado, bostezo)
            cajas = (ojos_cajas, boca_caja) if caja is not None else None
            if caja is not None:
                ventana.paso(t, cerrado, p_abierto, rp)
            a.captura_cuadro(img, cajas, t, rp)
            a.fondo_cuadro(img, cajas, p_abierto, probs, t)

            if t - t_eval >= 0.5 and ind.t0 is not None and t - ind.t0 >= CALENTAMIENTO_S:
                t_eval = t
                valores = ind.valores(t)
                base4 = {k: valores[k] for k in ("perclos", "parpadeos", "bostezos", "cierre_max")}
                reglas = []
                if a.recargar_personal:
                    a.recargar_personal = False
                    personal = ModeloPersonal(os.path.join(AQUI, "modelos", "fatiga_personal.json"))
                feats = ventana.caracteristicas(t, a.calib) if caja is not None else None
                a.fatiga_muestra(feats)
                p_pers = personal.paso(feats) if personal else None
                valores["personal"] = p_pers
                if v2:
                    crudo, fuerzas = evaluar_v2(**valores, detalle=True)
                    fatiga = suave.paso(t, crudo)
                    reglas = explicar(fuerzas)
                else:
                    fatiga = evaluar(**base4)
                f_arbol = arbol_decision(**base4)
                # predicción: tendencia de los últimos 3 min
                hist_f.append((t, fatiga))
                while hist_f and t - hist_f[0][0] > 180:
                    hist_f.popleft()
                prediccion = {"texto": "Calculando la tendencia…", "min": None}
                if len(hist_f) > 40 and hist_f[-1][0] - hist_f[0][0] > 60:
                    ts = np.array([q[0] for q in hist_f]) - hist_f[0][0]
                    pend = float(np.polyfit(ts, np.array([q[1] for q in hist_f]), 1)[0])  # puntos por segundo
                    sig = next(((u, nm) for u, _, nm in reversed(NIVELES) if u > fatiga + 0.5), None)
                    if pend > 0.01 and sig:
                        mins = (sig[0] - fatiga) / pend / 60
                        prediccion = {"texto": (f"A este ritmo llegarás a {sig[1].lower()} en ~{mins:.0f} min" if mins < 90
                                                else "Tu fatiga sube muy despacio"), "min": round(mins, 1) if mins < 90 else None,
                                      "nivel": sig[1]}
                    elif pend < -0.01:
                        prediccion = {"texto": "Vas mejorando: tu fatiga va bajando", "min": None}
                    else:
                        prediccion = {"texto": "Estable: sin cambios en los últimos minutos", "min": None}
                # DESOFÍ te imita: bosteza contigo y se preocupa si te ve en alerta
                if valores.get("bostezos", 0) > bostezos_ant:
                    a.anim("bostezo", forzar=True)
                bostezos_ant = valores.get("bostezos", 0)
                nv = nivel_de(fatiga)[0]
                if nv != nivel_ant and nv == "alerta":
                    a.anim("preocupada", forzar=True)
                nivel_ant = nv
                a.cuidar_vista(t, caja, img.shape[1], valores)
                try:
                    a.vida.paso(t, caja is not None, clase_boca, rp["yaw"] if rp else None, nv, cerrado)
                except Exception as e:  # noqa: BLE001
                    print(f"Vida: {e}")
                with a.candado:
                    a.vision["reglas"], a.vision["prediccion"] = reglas, prediccion
                pausa = a.vision.get("pausa_envio") or bool(a.captura and a.captura.get("sesion") in ("cansado", "bostezo"))
                if self.enlace and not pausa:
                    try:
                        self.enlace.enviar(t, fatiga, caja is not None, valores["perclos"], valores["bostezos"])
                    except Exception as e:  # noqa: BLE001
                        a.disp["error"] = f"Se perdió la conexión con DESOFÍ ({e})"
                        self.enlace = None
            if t - t_reg >= 5.0 and ind.t0 is not None and t - ind.t0 >= CALENTAMIENTO_S:
                t_reg = t
                a.registrar(t, dict(valores, fatiga=fatiga, rostro=caja is not None))
            if self.enlace:
                for m in self.enlace.leer():
                    a.mensaje_esp32(m)
                for linea in self.enlace.leer_voz():
                    print(linea)
            elif t - t_reconectar > 10 and cfg.get("puerto") != "ninguno":
                t_reconectar = t
                self.enlace = self._conectar(reco)

            n_fps += 1
            if t - t_fps >= 1.0:
                fps, n_fps, t_fps = n_fps / (t - t_fps), 0, t
            if t - t_jpeg < periodo_jpeg:  # el video de la interfaz no necesita más de ~20 fps
                with a.candado:
                    a.vision.update(fatiga=round(fatiga, 1), arbol=round(f_arbol, 1), rostro=caja is not None, ojos=estado_ojos,
                                    p_abierto=None if p_abierto is None else round(p_abierto, 2), boca=clase_boca, fps=round(fps, 1),
                                    **valores)
                continue
            t_jpeg = t
            # vista para la interfaz (colores de la app, en BGR)
            vista = img
            marcas = a.cfg.get("marcas") or "sutil"
            if caja is not None and marcas == "sutil":
                dibujar_sutil(vista, caja, rp, estado_ojos == "cerrados" or clase_boca == "bostezo")
            elif caja is not None and marcas == "completa":
                x, y, cw, ch = caja
                cv2.rectangle(vista, (x, y), (x + cw, y + ch), MENTA, 2)
                for (x0, y0, x1, y1) in ojos_cajas:
                    cv2.rectangle(vista, (x0, y0), (x1, y1), CORAL if estado_ojos == "cerrados" else MENTA, 1)
                if boca_caja:
                    x0, y0, x1, y1 = boca_caja
                    cv2.rectangle(vista, (x0, y0), (x1, y1), CORAL if clase_boca == "bostezo" else LUNA, 1)
                if rp is not None:
                    from rostro_puntos import dibujar as dibujar_puntos
                    dibujar_puntos(vista, rp)
                elif yunet is not None and yunet.ultimo:
                    for px, py in yunet.ultimo["puntos"]:
                        cv2.circle(vista, (px, py), 2, LUNA, -1)
            ok, buf = cv2.imencode(".jpg", vista, [cv2.IMWRITE_JPEG_QUALITY, 72])
            with a.candado:
                if ok:
                    a.jpeg, a.jpeg_n = buf.tobytes(), a.jpeg_n + 1
                a.vision.update(fatiga=round(fatiga, 1), arbol=round(f_arbol, 1), rostro=caja is not None, ojos=estado_ojos,
                                p_abierto=None if p_abierto is None else round(p_abierto, 2), boca=clase_boca, fps=round(fps, 1),
                                brillo=round(brillo), poca_luz=brillo < float(cfg.get("poca_luz") or 60),
                                detector=nombre_det, fps_camara=round(self.cap.fps_camara, 1), motor_fatiga="v2" if v2 else "v1",
                                ear=round(rp["ear"], 3) if rp else None, mar=round(rp["mar"], 3) if rp else None,
                                yaw=round(rp["yaw"]) if rp else None, pitch=round(rp["pitch"] - (a.calib.pitch_base or 0)) if rp else None,
                                boca_probs=[round(float(x), 2) for x in probs] if probs is not None else None,
                                **valores)


class RecoApp:
    """Reconocedor de reconocedor_voz.py con los ganchos de la app (comandos propios, asistentes, captura)."""

    def __new__(cls, app, modo):
        from reconocedor_voz import Reconocedor

        class _Reco(Reconocedor):
            def reconocer(self, pcm, rms=None, guardar=True, etiqueta=""):
                if app.voz_antes(pcm):
                    r = {"cmd": "silencio", "conf": 0.9, "motor": "conóceme (grabación guardada)", "google": None, "vosk": None,
                         "vosk_conf": 0.0, "google_error": None, "seg": round(len(pcm) / 16000, 2), "ms": 0}
                    app.voz_resultado(r)
                    return r
                self._pcm = pcm
                return super().reconocer(pcm, rms=rms, guardar=guardar, etiqueta=etiqueta)

            def _vosk_libre(self):
                """Vosk sin gramática: para escuchar una frase nueva cuando no hay Google."""
                try:
                    import vosk
                    from reconocedor_voz import preparar_audio
                    rec = vosk.KaldiRecognizer(self.vosk_modelo, 16000)
                    rec.AcceptWaveform(preparar_audio(self._pcm).tobytes())
                    return json.loads(rec.FinalResult()).get("text", "")
                except Exception:  # noqa: BLE001
                    return ""

            def _decidir(self, r):
                d = super()._decidir(r)
                libre = None
                if app.wizard and app.wizard.get("paso") == "frase" and not r.get("google") and self.hay_vosk:
                    libre = self._vosk_libre()
                return app.voz_decidir(r, d, libre)

            def _terminar(self, r, pcm, t0, guardar, etiqueta):
                r = super()._terminar(r, pcm, t0, guardar, etiqueta)
                app.voz_resultado(r)
                return r

        return _Reco(modo, log=app.aviso)


class MotorDemo(threading.Thread):
    """Sin cámara ni ESP32: fatiga simulada para revisar la interfaz (y como plan B en la clase)."""

    def __init__(self, app):
        super().__init__(daemon=True)
        self.app, self.vivo, self.enlace, self.voz_pc = app, True, None, None

    def parar(self):
        self.vivo = False

    def run(self):
        a = self.app
        a.disp.update(puerto="DEMO", vol=6, fw="0.1", ultimo=time.time())
        a.vision.update(cargando=False, texto="", camara=True, motores="modo demo (datos simulados)",
                        modelos={"detector": "demo", "ojos": "demo", "bocas": "demo"})
        try:
            import cv2
            import numpy as np
        except ImportError:
            cv2 = np = None
        t0, t_reg, cerrado_hasta = time.time(), 0.0, 0.0
        while self.vivo:
            t = time.time()
            s = t - t0
            fatiga = max(0, min(100, 30 + 28 * math.sin(s / 25) + 10 * math.sin(s / 7)))
            if random.random() < 0.02:
                cerrado_hasta = t + random.uniform(0.15, 0.4)
            cerrado = t < cerrado_hasta
            v = {"perclos": round(fatiga * 0.45, 1), "parpadeos": round(18 - fatiga / 9, 1), "bostezos": int(fatiga // 22),
                 "cierre_max": round(0.2 + fatiga / 40, 2), "ojos_cansados": round(max(0, fatiga - 25) * 0.9, 1),
                 "voz_lenta": round(max(0, fatiga - 40) * 0.8, 1), "microsuenos": int(fatiga > 75),
                 "dur_parpadeo": round(0.15 + fatiga / 400, 2), "cierre_continuo": 0.0, "linea_base": 0.93,
                 "cabeceos": int(fatiga > 80), "cabeza_baja": 0.0, "yaw": int(12 * math.sin(s / 6)), "pitch": int(-6 * math.sin(s / 9)),
                 "mar": round(0.05 + 0.5 * (fatiga > 70), 2), "ear": 0.3,
                 "boca_probs": [0.2, 0.75, 0.05] if fatiga > 70 else [0.85, 0.05, 0.1]}
            if cv2 is not None:
                img = np.full((480, 640, 3), (32, 22, 13), np.uint8)
                cv2.ellipse(img, (320, 250), (110, 145), 0, 0, 360, (90, 70, 60), -1)
                for x in (275, 365):
                    cv2.ellipse(img, (x, 220), (22, 3 if cerrado else 11), 0, 0, 360, (30, 30, 30), -1)
                    cv2.rectangle(img, (x - 40, 195), (x + 40, 245), (122, 122, 255) if cerrado else (196, 214, 111), 1)
                cv2.rectangle(img, (195, 95), (445, 405), (196, 214, 111), 2)
                cv2.ellipse(img, (320, 320), (34, 8 + int(fatiga / 8)), 0, 0, 360, (40, 40, 60), -1)
                cv2.putText(img, "DEMO", (16, 460), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (196, 214, 111), 2)
                cajas = ([(235, 195, 315, 245), (325, 195, 405, 245)], (280, 300, 360, 345))
                a.captura_cuadro(img.copy(), cajas, t)
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
                with a.candado:
                    a.jpeg, a.jpeg_n = buf.tobytes(), a.jpeg_n + 1
            with a.candado:
                a.vision.update(fatiga=round(fatiga, 1), arbol=round(min(100, fatiga + 3), 1), rostro=True,
                                ojos="cerrados" if cerrado else "abiertos", p_abierto=0.1 if cerrado else 0.93,
                                boca="bostezo" if fatiga > 70 else "cerrada", fps=29.5, brillo=104, poca_luz=False,
                                detector="demo", fps_camara=30.0, motor_fatiga="v2", **v)
            try:
                from fatiga_v2 import evaluar_v2, explicar
                _, fz = evaluar_v2(**v, detalle=True)
                with a.candado:
                    a.vision["reglas"] = explicar(fz)
                    a.vision["prediccion"] = {"texto": "A este ritmo llegarás a alerta en ~9 min" if fatiga < 60 else "Vas mejorando: tu fatiga va bajando"}
            except Exception:  # noqa: BLE001
                pass
                a.disp["ultimo"] = t
            if t - t_reg >= 5:
                t_reg = t
                a.registrar(t, dict(v, fatiga=fatiga, rostro=True))
            time.sleep(0.08)


# =====================================================================================================
APP = None
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon", ".json": "application/json", ".woff2": "font/woff2"}


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, datos, codigo=200):
        cuerpo = json.dumps(datos, ensure_ascii=False, default=float).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _archivo(self, ruta, tipo=None):
        if not os.path.isfile(ruta):
            self.send_error(404)
            return
        with open(ruta, "rb") as f:
            datos = f.read()
        self.send_response(200)
        self.send_header("Content-Type", tipo or TIPOS.get(os.path.splitext(ruta)[1].lower(), "application/octet-stream"))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def _permitido(self, u):
        """Desde otra computadora o celular (acceso_celular) se pide la clave del código QR."""
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        clave = (parse_qs(u.query).get("k") or [""])[0]
        return bool(APP.cfg.get("acceso_celular")) and clave and clave == APP.cfg.get("token_celular")

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        ruta = u.path
        if not self._permitido(u) and not ruta.startswith("/fuentes/") and ruta not in ("/icono.png", "/qrcode.js"):
            self.send_error(403, "Escanea el código QR de la app")
            return
        if ruta in ("/", "/index.html"):
            return self._archivo(os.path.join(WEB, "index.html"))
        if ruta == "/api/estado":
            return self._json(APP.estado())
        if ruta == "/api/sesiones":
            return self._json(APP.sesiones())
        if ruta == "/api/reporte":
            try:
                pdf = APP.reporte_pdf((parse_qs(u.query).get("s") or [None])[0])
            except Exception as e:  # noqa: BLE001
                return self._json({"ok": False, "error": str(e)}, 500)
            with open(pdf, "rb") as f:
                datos = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(pdf)}"')
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        if ruta == "/api/voces":
            from voz_salida import PRESETS
            try:
                import edge_tts  # noqa: F401
                hay_edge = True
            except ImportError:
                hay_edge = False
            return self._json({"presets": PRESETS, "actual": APP.cfg.get("voz_preset"), "edge": hay_edge})
        if ruta == "/api/celular":
            return self._json({"activo": bool(APP.cfg.get("acceso_celular")), "url": url_celular(), "escuchando": SERVIDOR_LAN})
        if ruta == "/api/config":
            return self._json(APP.cfg)
        if ruta == "/api/puertos":
            try:
                from serial.tools import list_ports
                ps = [{"device": p.device, "desc": p.description, "esp32": p.vid == 0x303A} for p in list_ports.comports()]
            except ImportError:
                ps = []
            return self._json(ps)
        if ruta == "/api/entrenar":
            APP._fotos_cache = APP.fotos_ojos_propias()
            return self._json({"fondo": APP.fondo_resumen(), "dudosas": APP.dudosas(), "modelos": self._modelos()})
        if ruta.startswith("/dudosa/"):
            nombre = os.path.basename(ruta[len("/dudosa/"):])
            return self._archivo(os.path.join(APP.carpeta_vision("_fondo"), "dudosas", nombre), "image/png")
        if ruta == "/video":
            return self._video()
        if ruta == "/foto.jpg":
            with APP.candado:
                datos = APP.jpeg
            if not datos:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(datos)
            return
        destino = os.path.normpath(os.path.join(WEB, ruta.lstrip("/")))
        if destino.startswith(WEB):
            return self._archivo(destino)
        self.send_error(404)

    def _modelos(self):
        filas = []
        for clave, ruta in (("ojos", APP.modelo_ojos()), ("bocas", APP.modelo_bocas())):
            if not ruta:
                filas.append({"clave": clave, "nombre": f"CNN de {'ojos' if clave == 'ojos' else 'boca'}", "archivo": "sin entrenar", "exactitud": None})
                continue
            r = leer_json(os.path.join(AQUI, ruta.replace(".keras", "_resultados.json")), {})
            ex = (r.get("prueba_total") or r.get("prueba") or {}).get("exactitud")
            n = (r.get("entrenamiento") or {}).get("n")
            fecha = dt.datetime.fromtimestamp(os.path.getmtime(os.path.join(AQUI, ruta))).strftime("%d/%m")
            filas.append({"clave": clave, "nombre": f"CNN de {'ojos' if clave == 'ojos' else 'boca'}", "archivo": os.path.basename(ruta),
                          "exactitud": ex, "n": n, "fecha": fecha})
        pesos = os.path.join(os.path.dirname(AQUI), "03_firmware", "DESOFI_banco_pruebas", "desofi_fw", "red_voz_pesos.h")
        filas.append({"clave": "voz", "nombre": "Voz de la ESP32 (13 clases)", "archivo": "red_voz_pesos.h",
                      "exactitud": None, "fecha": dt.datetime.fromtimestamp(os.path.getmtime(pesos)).strftime("%d/%m") if os.path.exists(pesos) else "—"})
        return filas

    def _video(self):
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=cuadro")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        ultimo = -1
        try:
            while True:
                with APP.candado:
                    n, datos = APP.jpeg_n, APP.jpeg
                if datos and n != ultimo:
                    ultimo = n
                    self.wfile.write(b"--cuadro\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(datos)).encode() + b"\r\n\r\n" + datos + b"\r\n")
                time.sleep(0.06)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def do_POST(self):  # noqa: N802
        if not self._permitido(urlparse(self.path)):
            self.send_error(403)
            return
        largo = int(self.headers.get("Content-Length") or 0)
        try:
            p = json.loads(self.rfile.read(largo) or b"{}")
        except ValueError:
            p = {}
        acc = p.get("accion")
        a = APP
        ok = True
        if acc == "pausar_envio":
            a.vision["pausa_envio"] = not a.vision.get("pausa_envio")
            a.anim("dormir" if a.vision["pausa_envio"] else "despertar", forzar=True)
        elif acc == "cmd" and p.get("cmd") in FW_COMANDOS:
            ok = a.enviar_cmd(p["cmd"])
        elif acc == "wizard_abrir":
            a.wizard_abrir()
        elif acc == "wizard_texto":
            a.wizard_frase_texto(str(p.get("texto", ""))[:60])
        elif acc == "wizard_confirmar":
            a.wizard_confirmar(bool(p.get("si")))
        elif acc == "wizard_guardar":
            a.wizard_guardar(p.get("accion_cmd"))
        elif acc == "wizard_cerrar":
            a.wizard = None
        elif acc == "borrar_comando":
            a.borrar_comando(p.get("frase"))
        elif acc == "captura_iniciar":
            a.captura_iniciar(str(p.get("tipo") or "cara"))
        elif acc == "captura_cancelar":
            a.captura_cancelar()
        elif acc == "reentrenar":
            a.reentrenar(p.get("modelo"))
        elif acc == "usar_modelo_nuevo":
            a.usar_modelo_nuevo()
        elif acc == "dudosa":
            a.dudosa_etiquetar(p.get("nombre", ""), p.get("clase", "descartar"))
        elif acc == "fondo_borrar":
            a.fondo_borrar()
        elif acc == "config":
            nuevos = p.get("cfg") or {}
            for k, v in nuevos.items():
                if k in CONFIG_BASE:
                    a.cfg[k] = v
            a.guardar_config()
            if "escucha_seguimiento" in nuevos:
                a._escucha_config()
            if "marcas" not in nuevos or len(nuevos) > 1:
                a.anim("asiente", min_s=2)
            if p.get("reiniciar"):
                a.reiniciar_motor()
        elif acc == "reiniciar":
            a.reiniciar_motor()
        elif acc == "descanso_hecho":
            a.t_ultimo_descanso = time.time()
        elif acc == "vista":
            a.vista(str(p.get("vista", "")))
        elif acc == "voz_probar":
            if a.voz_salida is None:
                a.decir("")
            if a.voz_salida:
                a.voz_salida.probar(str(p.get("preset", "")))
        elif acc == "voz_usar":
            from voz_salida import PRESETS
            if p.get("preset") in PRESETS:
                a.cfg["voz_preset"] = p["preset"]
                a.guardar_config()
                a.decir("¡Listo! Esta será mi voz.")
        elif acc == "voz_firmware":
            a.voz_firmware()
        elif acc == "voz_instalar":
            a.voz_instalar()
        elif acc == "hablar":  # botón «Hablar» de la interfaz = como presionar HABLAR en DESOFÍ
            ok = a.pedir_escucha(6, forzar=True)
            if ok:
                a.evento("Hablar desde la app", "DESOFÍ te escucha (se cierra sola al terminar de hablar)", "voz")
            return self._json({"ok": ok, "error": "" if ok else ("modo demo" if a.demo else "DESOFÍ no está conectada")})
        elif acc == "hora":
            res = a.dialogo_responder("hora", "¿qué hora es?") if a.dialogos else None
            return self._json({"ok": bool(res), "respuesta": res["texto"] if res else ""})
        elif acc == "inventario":
            inv = a.inventario_datos()
            pasos = (["ojos"] if p.get("completo") else []) + ["fatiga", "afinar", "bocas"]
            return self._json({"datos": inv, "est": {k: a.estimar(k, inv) for k in pasos}})
        elif acc == "entrenar_todo":
            a.entrenar_todo(bool(p.get("completo")))
        elif acc == "fatiga_entrenar":
            threading.Thread(target=a.entrenar_fatiga_personal, daemon=True).start()
        elif acc == "jugar":
            a.vida.jugar()
        elif acc == "reiniciar_app":
            self._json({"ok": True})
            threading.Timer(0.3, reiniciar_app).start()
            return
        elif acc == "respirar":
            if a.respiracion["activa"]:
                a.respiracion["activa"] = False
            else:
                a.respirar()
        elif acc == "dialogo":  # escribir en vez de hablar (útil si hay mucho ruido)
            texto = str(p.get("texto", ""))[:120]
            k, puntos, _ = a.dialogos.clasificar(texto) if a.dialogos else (None, 0, False)
            if not k:
                return self._json({"ok": False, "respuesta": "No tengo una respuesta para eso todavía."})
            res = a.dialogo_responder(k, texto)
            return self._json({"ok": True, "respuesta": res["texto"], "intencion": k})
        elif acc == "anim":
            ok = a.anim(str(p.get("id", ""))[:20], forzar=True)
        elif acc == "salir":
            self._json({"ok": True})
            threading.Timer(0.3, salir, args=("botón Cerrar DESOFÍ",)).start()
            return
        else:
            ok = False
        self._json({"ok": ok})


def abrir_ventana(url):
    """Ventana propia (sin barra de direcciones) con Edge o Chrome; si no, el navegador normal."""
    if os.name == "nt":
        rutas = [os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
                 os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
                 os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                 os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")]
        for r in rutas:
            if os.path.exists(r):
                perfil = os.path.join(AQUI, "logs", "ventana_app")
                # sin estas banderas, Edge frena los temporizadores de una ventana minimizada y el cierre
                # automático creería que la cerraste
                subprocess.Popen([r, f"--app={url}", f"--user-data-dir={perfil}", "--window-size=1360,900",
                                  "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                                  "--disable-backgrounding-occluded-windows"])
                return
    webbrowser.open(url)


def dibujar_sutil(vista, caja, rp, aviso):
    """Marcas discretas: cuatro esquinas finas alrededor de la cara y un punto en cada pupila.
    Se ponen coral un momento cuando los ojos se cierran o hay bostezo. La detección no cambia."""
    import cv2
    x, y, w, h = caja
    col = (138, 123, 255) if aviso else (196, 214, 111)
    L = max(10, int(min(w, h) * 0.14))
    for (cx, cy, dx, dy) in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
        cv2.line(vista, (cx, cy), (cx + dx * L, cy), col, 2, cv2.LINE_AA)
        cv2.line(vista, (cx, cy), (cx, cy + dy * L), col, 2, cv2.LINE_AA)
    if rp is not None:
        for q in rp.get("pupilas") or []:
            if q:
                cv2.circle(vista, q, 2, (244, 201, 93), -1, cv2.LINE_AA)


def salir(motivo=""):
    """Cierra todo: motor (cámara, ESP32) y proceso. Lo usan el botón «Cerrar DESOFÍ» y el cierre automático."""
    print(f"DESOFÍ se cierra ({motivo}).")
    try:
        if APP and APP.motor:
            APP.motor.parar()
            APP.motor.join(timeout=3)
        if APP and APP._csv:
            APP._csv.close()
    except Exception:  # noqa: BLE001
        pass
    os._exit(0)


def reiniciar_app():
    """Abre una copia nueva de la app (sin ventana: la que ya tienes se reconecta sola) y cierra esta."""
    args = [sys.executable, os.path.abspath(__file__), "--sin-ventana", "--esperar-puerto"] + [x for x in sys.argv[1:] if x not in ("--sin-ventana", "--esperar-puerto")]
    print("DESOFÍ se reinicia para aplicar los cambios…")
    subprocess.Popen(args, cwd=AQUI, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    salir("reinicio para aplicar cambios")


def vigilar_ventana():
    """Si la interfaz deja de preguntar el estado ~2 min (cerraste la ventana), la app se cierra sola.
    Así el ejecutable no deja la cámara ni el COM5 ocupados en segundo plano. También revisa cada 10 min
    si ya hay fotos nuevas suficientes para afinar el modelo solo."""
    t_afinar = time.time()
    while True:
        time.sleep(5)
        if APP and time.time() - t_afinar > 600:
            t_afinar = time.time()
            try:
                APP.revisar_afinado()
            except Exception as e:  # noqa: BLE001
                print(f"Afinado automático: {e}")
        if not APP or not APP.cfg.get("auto_cerrar", True) or not APP.t_poll:
            continue
        if time.time() - APP.t_poll > 120:
            salir("la ventana se cerró")


SERVIDOR_LAN = False


def ip_local():
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no manda nada: solo elige la interfaz de la red local
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def url_celular():
    if not APP:
        return ""
    puerto = int(APP.cfg.get("puerto_web") or 8765)
    return f"http://{ip_local()}:{puerto}/?k={APP.cfg.get('token_celular', '')}"


def ya_abierta(puerto):
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


class _Tee:
    """Todo lo que sale en la consola también queda en logs/app/consola.txt (para revisar errores después)."""

    def __init__(self, original, archivo):
        self.original, self.archivo = original, archivo

    def write(self, s):
        try:
            self.original.write(s)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.archivo.write(s)
            self.archivo.flush()
        except Exception:  # noqa: BLE001
            pass

    def flush(self):
        for f in (self.original, self.archivo):
            try:
                f.flush()
            except Exception:  # noqa: BLE001
                pass


def main():
    global APP
    # abierta con el acceso directo (pythonw, sin consola): los scripts de entrenamiento heredan UTF-8
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.makedirs(CARPETA_SESIONES, exist_ok=True)
    consola = open(os.path.join(CARPETA_SESIONES, "consola.txt"), "a", encoding="utf-8")
    consola.write(f"\n===== {dt.datetime.now():%Y-%m-%d %H:%M:%S} · {' '.join(sys.argv)} =====\n")
    sys.stdout, sys.stderr = _Tee(sys.stdout, consola), _Tee(sys.stderr, consola)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="datos simulados: sin cámara, sin ESP32 y sin modelos")
    ap.add_argument("--sin-ventana", action="store_true")
    ap.add_argument("--puerto-web", type=int)
    ap.add_argument("--esperar-puerto", action="store_true", help="(reinicio) espera a que la copia anterior se cierre")
    a = ap.parse_args()
    os.chdir(AQUI)
    sys.path.insert(0, AQUI)
    puerto = a.puerto_web or int(leer_json(RUTA_CONFIG, {}).get("puerto_web") or 8765)
    if a.esperar_puerto:
        for _ in range(60):
            if not ya_abierta(puerto):
                break
            time.sleep(0.25)
    if ya_abierta(puerto):  # doble clic al ejecutable con la app ya abierta: solo se abre otra ventana
        print("DESOFÍ ya estaba abierta: abro su ventana.")
        if not a.sin_ventana:
            abrir_ventana(f"http://127.0.0.1:{puerto}/")
        return
    APP = App(demo=a.demo)
    global SERVIDOR_LAN
    if APP.cfg.get("acceso_celular"):
        if not APP.cfg.get("token_celular"):
            import secrets
            APP.cfg["token_celular"] = secrets.token_urlsafe(8)
            APP.guardar_config()
        SERVIDOR_LAN = True
    # Normalmente solo la propia laptop (127.0.0.1). Con «Ver en el celular», toda la red local, con clave.
    servidor = ThreadingHTTPServer(("0.0.0.0" if SERVIDOR_LAN else "127.0.0.1", puerto), Manejador)
    servidor.daemon_threads = True
    url = f"http://127.0.0.1:{puerto}/"
    print(f"DESOFÍ · app lista en {url}  (cierra esta ventana para salir)")
    APP.arrancar_motor()
    threading.Thread(target=vigilar_ventana, daemon=True).start()
    if not a.sin_ventana:
        threading.Timer(0.8, abrir_ventana, args=(url,)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if APP.motor:
            APP.motor.parar()
        print("DESOFÍ cerrada.")


if __name__ == "__main__":
    main()
