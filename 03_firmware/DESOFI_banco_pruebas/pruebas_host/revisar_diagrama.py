"""DESOFÍ · Revisa que el diagrama de Wokwi y config.h digan lo mismo.

Comprueba:
  1. Cada pin de config.h llega a la terminal correcta del diagrama.
  2. Los comentarios J1-x / J3-x de config.h coinciden con la serigrafía real
     de la ESP32-S3-DevKitC-1 (la misma tabla del documento v0.3).
  3. Ningún GPIO se usa dos veces y no se usan pines prohibidos
     (arranque 0/3/45/46, PSRAM 35–37, USB 19/20, LED de la tarjeta 38).
  4. Los botones van a GND y las terminales existen.
Uso:  python3 revisar_diagrama.py
"""
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)

J1 = ["3V3", "3V3", "RST", 4, 5, 6, 7, 15, 16, 17, 18, 8, 3, 46, 9, 10, 11, 12, 13, 14, "5V", "G"]
J3 = ["G", "TX", "RX", 1, 2, 42, 41, 40, 39, 38, 37, 36, 35, 0, 45, 48, 47, 21, 20, 19, "G", "G"]
PINES_PLACA = {"3V3.1", "3V3.2", "RST", "5V", "GND.1", "GND.2", "GND.3", "GND.4", "TX", "RX"} | {
    str(p) for p in J1 + J3 if isinstance(p, int)}
TERMINALES = {
    "wokwi-ili9341": {"VCC", "GND", "CS", "RST", "D/C", "MOSI", "SCK", "LED", "MISO"},
    "wokwi-led-ring": {"GND", "VCC", "DIN", "DOUT"},
    "wokwi-buzzer": {"1", "2"},
    "wokwi-pushbutton": {"1.l", "1.r", "2.l", "2.r"},
}
ESPERADO = {  # define de config.h → terminal del diagrama
    "PIN_TFT_CS": "lcd:CS", "PIN_TFT_DC": "lcd:D/C", "PIN_TFT_MOSI": "lcd:MOSI", "PIN_TFT_SCK": "lcd:SCK",
    "PIN_TFT_RST": "lcd:RST", "PIN_TFT_BL": "lcd:LED", "PIN_HALO": "halo:DIN", "PIN_BUZZER_SIM": "bocina:2",
    "PIN_BTN_HABLAR": "b_hablar:1.l", "PIN_BTN_SILENCIAR": "b_silenciar:1.l", "PIN_BTN_VOLMENOS": "b_volmenos:1.l",
    "PIN_BTN_VOLMAS": "b_volmas:1.l", "PIN_TOQUE": "b_toque:1.l",
}
PROHIBIDOS = {0: "arranque", 3: "arranque", 45: "arranque", 46: "arranque", 35: "PSRAM", 36: "PSRAM", 37: "PSRAM",
              19: "USB D−", 20: "USB D+", 38: "LED de la tarjeta"}

errores = []
cfg = open(os.path.join(RAIZ, "desofi_fw", "config.h"), encoding="utf-8").read()
pines = {}
for m in re.finditer(r"#define\s+(PIN_\w+)\s+(\d+)\s*(//\s*(J[13])-(\d+))?", cfg):
    nombre, gpio = m.group(1), int(m.group(2))
    pines[nombre] = gpio
    if m.group(4):
        fila = J1 if m.group(4) == "J1" else J3
        pos = int(m.group(5))
        if fila[pos - 1] != gpio:
            errores.append(f"{nombre}: el comentario dice {m.group(4)}-{pos} = {fila[pos - 1]}, pero el pin es GPIO{gpio}")
    if gpio in PROHIBIDOS:
        errores.append(f"{nombre} usa GPIO{gpio}, reservado para {PROHIBIDOS[gpio]}")
usados = {}
for n, g in pines.items():
    if g in usados:
        errores.append(f"GPIO{g} repetido: {usados[g]} y {n}")
    usados[g] = n

dia = json.load(open(os.path.join(RAIZ, "diagram.json"), encoding="utf-8"))
tipos = {p["id"]: p["type"] for p in dia["parts"]}
conexiones = set()
for a, b, *_ in dia["connections"]:
    for t in (a, b):
        if t.startswith("$"):
            continue
        pid, term = t.split(":", 1)
        if pid not in tipos:
            errores.append(f"conexión a una pieza que no existe: {t}")
        elif tipos[pid].startswith("board-"):
            if term not in PINES_PLACA:
                errores.append(f"la placa no tiene la terminal {term}")
        elif term not in TERMINALES.get(tipos[pid], set()):
            errores.append(f"{tipos[pid]} no tiene la terminal {term}")
    conexiones.add((a, b))
    conexiones.add((b, a))

for nombre, term in ESPERADO.items():
    if nombre not in pines:
        errores.append(f"falta {nombre} en config.h")
        continue
    if (term, f"esp:{pines[nombre]}") not in conexiones:
        errores.append(f"{nombre} = GPIO{pines[nombre]}, pero en el diagrama {term} no va a esp:{pines[nombre]}")
for pid, tipo in tipos.items():
    if tipo == "wokwi-pushbutton":
        if not any((f"{pid}:2.l", f"esp:{g}") in conexiones for g in ("GND.1", "GND.2", "GND.3", "GND.4")):
            errores.append(f"el botón {pid} no va a tierra")

# Los programas de prueba por módulo deben usar los mismos pines que config.h
import glob
nMod = 0
for ino in sorted(glob.glob(os.path.join(RAIZ, "pruebas_modulo", "*", "*.ino"))):
    txt = open(ino, encoding="utf-8").read()
    nMod += 1
    for nombre, valor in re.findall(r"\b(PIN_\w+)\s*=\s*(\d+)", txt):
        if nombre in pines and pines[nombre] != int(valor):
            errores.append(f"{os.path.basename(ino)}: {nombre} = {valor}, pero config.h dice {pines[nombre]}")
    m = re.search(r"PIN_BTN\[4\]\s*=\s*\{([^}]*)\}", txt)
    if m:
        lista = [int(x) for x in m.group(1).split(",")]
        esperado = [pines[k] for k in ("PIN_BTN_HABLAR", "PIN_BTN_SILENCIAR", "PIN_BTN_VOLMENOS", "PIN_BTN_VOLMAS")]
        if lista != esperado:
            errores.append(f"{os.path.basename(ino)}: botones {lista}, config.h {esperado}")

if errores:
    print("PROBLEMAS EN EL DIAGRAMA:")
    for e in errores:
        print("  -", e)
    sys.exit(1)
print(f"Diagrama correcto: {len(ESPERADO)} señales, {len(dia['parts'])} piezas, "
      f"{len(dia['connections'])} cables; J1/J3 de config.h coinciden con la tarjeta; "
      f"{nMod} programas de prueba usan los mismos pines.")
