"""DESOFÍ · «Vida propia»: animaciones que reaccionan a lo que haces (7 dic 2026).

Antes las animaciones salían solo al cambiar de vista o al pulsar un botón. Ahora DESOFÍ las usa
para interactuar contigo, con reglas sencillas (un agente reactivo) que corren cada medio segundo:

  · Llegas a la cámara → «despertar» y te saluda (máx. una vez cada 5 min).
  · Te vas 20 s → «dormir» (te espera).
  · Hablas sin presionar nada (la boca se mueve como al hablar 1.5 s) → «oreja»: para el oído.
  · Volteas a otro lado más de 4 s → «mirar» (te busca).
  · Bostezas → «bostezo» (bosteza contigo).  Llegas a alerta → «preocupada».
  · Cada 30 min de sesión → «reloj» y te dice cuánto llevas.
  · Si todo está tranquilo, cada 1–2 min hace algo pequeño: guiño, rebote, pensar, mirar.
  · Juego «duelo de miradas»: «Hey DESOFÍ, juguemos». Cuenta 3-2-1 y mide cuánto aguantas sin parpadear
    (con la misma detección de ojos). Si superas tu récord: confeti.
"""
import random
import threading
import time


class Vida:
    def __init__(self, app):
        self.app = app
        self.t_ultima = time.time()
        self.t_visto = None
        self.t_sin_cara = None
        self.dormida = False
        self.t_saludo = 0.0
        self.t_habla = None
        self.t_oreja = 0.0
        self.t_lejos = None
        self.t_mirar = 0.0
        self.t_media_hora = time.time()
        self.prox_idle = time.time() + random.uniform(60, 120)
        self.juego = None  # {"fase": "cuenta"|"jugando", "t0":…, "record":…}
        self.record = float(app.cfg.get("record_miradas") or 0)

    def ocupado(self):
        a = self.app
        return bool(a.captura or a.wizard or a.respiracion.get("activa") or a.entreno.get("estado") == "corriendo")

    def paso(self, t, rostro, clase_boca, yaw, nivel, cerrado):
        a = self.app
        if self.juego:
            self._juego(t, rostro, cerrado)
            return
        if not a.cfg.get("vida_propia", True) or self.ocupado() or a.disp.get("pausa"):
            return
        ahora = time.time()
        # presencia
        if rostro:
            if self.dormida or (self.t_sin_cara and ahora - self.t_sin_cara > 20):
                a.anim("despertar", forzar=True)
                if ahora - self.t_saludo > 300:
                    self.t_saludo = ahora
                    a.decir(random.choice(["¡Volviste! Aquí sigo.", "¡Hola de nuevo!", "Qué bueno que regresaste."]))
            self.dormida, self.t_sin_cara = False, None
        else:
            self.t_sin_cara = self.t_sin_cara or ahora
            if not self.dormida and ahora - self.t_sin_cara > 20:
                self.dormida = True
                a.anim("dormir", forzar=True)
            return
        # hablas sin botón → para el oído
        if clase_boca == "hablando":
            self.t_habla = self.t_habla or ahora
            if ahora - self.t_habla > 1.5 and ahora - self.t_oreja > 25:
                self.t_oreja = ahora
                a.anim("oreja", forzar=True)
        else:
            self.t_habla = None
        # volteas → te busca
        if yaw is not None and abs(yaw) > 35:
            self.t_lejos = self.t_lejos or ahora
            if ahora - self.t_lejos > 4 and ahora - self.t_mirar > 40:
                self.t_mirar = ahora
                a.anim("mirar", forzar=True)
        else:
            self.t_lejos = None
        # cada 30 min
        if ahora - self.t_media_hora > 1800:
            self.t_media_hora = ahora
            mins = int((ahora - a.inicio) / 60)
            a.anim("reloj", forzar=True)
            a.decir(f"Llevamos {mins} minutos juntos. ¡Vas muy bien!" if nivel == "monitoreo" else f"Llevas {mins} minutos. Considera un descanso.")
        # gestos pequeños cuando todo está tranquilo
        if nivel == "monitoreo" and ahora > self.prox_idle:
            self.prox_idle = ahora + random.uniform(60, 120)
            a.anim(random.choice(["guino", "rebote", "pensar", "mirar", "asiente", "feliz"]))
        elif nivel == "precaucion" and ahora > self.prox_idle:
            self.prox_idle = ahora + random.uniform(90, 150)
            a.anim(random.choice(["pensar", "preocupada"]))

    # ---------------------------------------------------------------- juego: duelo de miradas
    def jugar(self):
        if self.juego:
            return "Ya estamos jugando."
        self.juego = {"fase": "cuenta", "t0": time.time() + 4.5, "max": 60.0}
        self.app.anim("pregunta", forzar=True)

        def contar():
            self.app.decir("¡Duelo de miradas! No parpadees. Tres, dos, uno… ¡ya!")
        threading.Thread(target=contar, daemon=True).start()
        return "¡Duelo de miradas! Mírame sin parpadear… tres, dos, uno, ¡ya!"

    def _juego(self, t, rostro, cerrado):
        j, a = self.juego, self.app
        ahora = time.time()
        if j["fase"] == "cuenta":
            if ahora >= j["t0"]:
                j["fase"], j["inicio"] = "jugando", ahora
                a.anim("escanear", forzar=True)
            return
        dur = ahora - j["inicio"]
        if j["fase"] == "jugando" and dur > 0.4 and (cerrado or not rostro or dur >= j["max"]):
            self.juego = None
            gano = dur > self.record
            if gano:
                self.record = dur
                a.cfg["record_miradas"] = round(dur, 1)
                a.guardar_config()
                a.anim("confeti", forzar=True)
                a.decir(f"¡Nuevo récord! Aguantaste {dur:.1f} segundos sin parpadear.")
            else:
                a.anim("guino", forzar=True)
                a.decir(f"¡Parpadeaste! {dur:.1f} segundos. Tu récord es {self.record:.1f}. Y recuerda: parpadear es bueno para tus ojos.")
            a.evento("Duelo de miradas", f"{dur:.1f} s sin parpadear · récord {self.record:.1f} s", "monitoreo")
        elif j["fase"] == "jugando" and int(dur) % 5 == 0 and int(dur) != j.get("ult"):
            j["ult"] = int(dur)
            if int(dur):
                a.anim("asiente", forzar=True)

    def estado(self):
        j = self.juego
        if not j:
            return {"activo": False, "record": round(self.record, 1)}
        return {"activo": True, "fase": j["fase"], "seg": round(time.time() - j.get("inicio", time.time()), 1),
                "record": round(self.record, 1)}
