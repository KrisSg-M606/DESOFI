"""DESOFÍ · Prepara la carpeta wokwi/ para subirla a wokwi.com.

Copia el firmware (desofi_fw/) con el nombre que Wokwi espera (sketch.ino),
el diagrama y la lista de bibliotecas. Ejecutar después de cambiar el código:
    python preparar_wokwi.py
"""
import os
import shutil

AQUI = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(AQUI, "desofi_fw")
OUT = os.path.join(AQUI, "wokwi")
BIBLIOTECAS = ["Adafruit GFX Library", "Adafruit BusIO", "Adafruit ILI9341", "Adafruit NeoPixel", "ArduinoJson"]

os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    if f.endswith((".ino", ".h", ".cpp", ".json", ".txt")):
        os.remove(os.path.join(OUT, f))
for f in sorted(os.listdir(FW)):
    if f.endswith((".h", ".cpp")):
        shutil.copy(os.path.join(FW, f), os.path.join(OUT, f))
shutil.copy(os.path.join(FW, "desofi_fw.ino"), os.path.join(OUT, "sketch.ino"))
shutil.copy(os.path.join(AQUI, "diagram.json"), os.path.join(OUT, "diagram.json"))
with open(os.path.join(OUT, "libraries.txt"), "w", encoding="utf-8") as fh:
    fh.write("# Bibliotecas que Wokwi instala al compilar\n" + "\n".join(BIBLIOTECAS) + "\n")
print("Listo:", ", ".join(sorted(os.listdir(OUT))))
