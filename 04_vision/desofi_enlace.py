"""DESOFÍ · Enlace con el dispositivo (lado de la computadora).

Habla el mismo protocolo que el firmware: JSON, un mensaje por línea.
Funciona con la ESP32 real (COM5, /dev/ttyACM0) y con la simulada en Wokwi
para VS Code (rfc2217://localhost:4000). La aplicación de visión lo usa así:

    from desofi_enlace import EnlaceDESOFI
    enlace = EnlaceDESOFI("COM5", al_recibir=print)
    enlace.estado(nivel=63, perclos=0.21, bostezos=3, sesion=2700)

Requiere:  pip install pyserial
"""
import json
import threading
import time

import serial  # pyserial


def nivel_a_estado(nivel):
    """Mismos umbrales que el firmware (protocolo.cpp)."""
    if nivel >= 80:
        return "critico"
    if nivel >= 60:
        return "alerta"
    if nivel >= 35:
        return "precaucion"
    return "monitoreo"


class EnlaceDESOFI:
    def __init__(self, puerto, baud=115200, al_recibir=None, al_texto=None, latido=True, extra_latido=None):
        """al_recibir(dict): mensajes JSON del dispositivo · al_texto(str): líneas de registro («# ...»)."""
        self.al_recibir = al_recibir
        self.al_texto = al_texto
        self.ultimo_rx = 0.0
        self._candado = threading.Lock()
        self._vivo = True
        self.latido_activo = latido  # se puede apagar para probar la pérdida de conexión
        # 4 dic: campos extra del latido. {"voz_pc": 1} le dice a la ESP32 que la PC reconoce la voz
        # (Google + Vosk, reconocedor_voz.py) y que le mande el audio al soltar HABLAR.
        self.extra_latido = dict(extra_latido or {})
        self.ser = serial.serial_for_url(puerto, baudrate=baud, timeout=0.2, do_not_open=True)
        # Sin pulsos en DTR/RTS: en el puerto COM (CH340) reiniciarían la ESP32 al abrir
        try:
            self.ser.dtr = False
            self.ser.rts = False
        except (AttributeError, ValueError, serial.SerialException):
            pass
        self.ser.open()
        threading.Thread(target=self._leer, daemon=True).start()
        threading.Thread(target=self._latir, daemon=True).start()

    # ---------- Envío ----------
    def enviar(self, **msg):
        linea = json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._candado:
            self.ser.write(linea.encode("utf-8"))

    def estado(self, nivel, estado=None, perclos=0.0, bostezos=0, sesion=None):
        nivel = max(0, min(100, int(round(nivel))))
        msg = dict(t="estado", nivel=nivel, estado=estado or nivel_a_estado(nivel),
                   perclos=round(float(perclos), 3), bostezos=int(bostezos))
        if sesion is not None:
            msg["sesion"] = int(sesion)
        self.enviar(**msg)

    def rostro(self, presente):
        self.enviar(t="rostro", presente=bool(presente))

    def calibrado(self):
        self.enviar(t="config", calibrado=True)

    def voz(self, cmd, conf=0.95, **extra):
        """Manda un comando de voz. Con pc=1 e id=N es la respuesta del reconocedor de la PC a un audio."""
        self.enviar(t="voz", cmd=cmd, conf=conf, **extra)

    def fuente(self, desde_pc):
        """Solo para pruebas en el simulador: alimentación desde la PC o desde el cargador."""
        self.enviar(t="fuente", pc=bool(desde_pc))

    def conectado(self):
        return time.time() - self.ultimo_rx < 6

    def cerrar(self):
        self._vivo = False
        try:
            self.ser.close()
        except serial.SerialException:
            pass

    # ---------- Hilos ----------
    def _latir(self):
        while self._vivo:
            if self.latido_activo:
                try:
                    self.enviar(t="latido", **self.extra_latido)
                except serial.SerialException:
                    pass
            time.sleep(2)

    def _leer(self):
        pendiente = b""
        while self._vivo:
            try:
                datos = self.ser.read(4096)
            except (serial.SerialException, OSError, TypeError):  # TypeError: puerto cerrado mientras leía
                if not self._vivo:
                    break
                time.sleep(0.5)
                continue
            if not datos:
                continue
            pendiente += datos
            while b"\n" in pendiente:
                linea, pendiente = pendiente.split(b"\n", 1)
                texto = linea.decode("utf-8", "replace").strip()
                if not texto:
                    continue
                self.ultimo_rx = time.time()
                if texto.startswith("{"):
                    try:
                        msg = json.loads(texto)
                    except json.JSONDecodeError:
                        if self.al_texto:  # una línea de audio dañada mide ~100 KB: no se imprime entera
                            self.al_texto(texto if len(texto) < 400 else
                                          f"{texto[:80]}… (línea dañada de {len(texto)} caracteres, se ignora)")
                        continue
                    if self.al_recibir:
                        self.al_recibir(msg)
                elif self.al_texto:
                    self.al_texto(texto)
