# DESOFÍ · Banco de pruebas del firmware (v0.1)

Cristian González Marín y Diego · Sistemas Inteligentes, UNITEC

Este paquete sirve para probar el programa de DESOFÍ **antes de comprar todo y antes de imprimir**:

| Qué | Dónde | Para qué |
|---|---|---|
| Firmware v0.1 | `desofi_fw/` | Botones y gestos, estados, cara animada, halo, sonidos y protocolo con la PC. Es el mismo código para el simulador y para la tarjeta real |
| Simulación en Wokwi | `wokwi/`, `diagram.json`, `wokwi.toml` | Correr el firmware en el navegador (o en VS Code) sin hardware |
| Pruebas en la PC | `pruebas_host/` | 115 chequeos automáticos de la lógica, compilación del firmware en los dos modos, pruebas de punta a punta y vista previa de la cara |
| Pruebas por módulo | `pruebas_modulo/01…07` | Un programa por componente para la protoboard, con lo que debe pasar en cada uno |
| Lado de la PC | `pc/` | Enlace reutilizable para la app de visión, simulador de la PC y grabadora del dataset de voz |
| Compras por fases | `DESOFI_Lista_de_compras_por_fases.xlsx` | Fase 1 (protoboard) ya separada de la Fase 2 (carcasa) |

## Lo que ya se verificó

| Prueba | Resultado |
|---|---|
| Lógica (gestos, estados, protocolo, sonidos, halo, acentos) | 115 de 115 chequeos |
| Firmware compilado contra la interfaz de Arduino, modo simulación y modo real | Compila sin advertencias |
| Los 7 programas de prueba por módulo | Compilan sin advertencias |
| Firmware ↔ `pc/desofi_enlace.py` por un puerto serie virtual | 11 de 11 |
| Prueba 04 ↔ `pc/grabar_comandos.py` (micrófono falso de 440 Hz) | WAV correcto: 16 kHz, 440 Hz, −23 dBFS |
| `diagram.json` contra `config.h` y la serigrafía J1/J3 | Sin diferencias |

Lo que **no** se puede verificar sin hardware: micrófono, bocina, sensor táctil, consumo y velocidad real. Para eso están las pruebas por módulo.

---

## 1. Simular en el navegador (sin instalar nada)

1. Entra a <https://wokwi.com>, crea un proyecto nuevo de **ESP32 con Arduino** (cualquiera; la tarjeta la define el diagrama).
2. Pestaña `diagram.json`: borra todo y pega el contenido de `wokwi/diagram.json`.
3. Pestaña `sketch.ino`: borra todo y pega el contenido de `wokwi/sketch.ino`.
4. Agrega los demás archivos de `wokwi/` (`.h` y `.cpp`): en el menú ▾ junto a las pestañas, **Upload file(s)…**, o **New file…** y pega cada uno.
5. Bibliotecas: en el **Library Manager** agrega las de `wokwi/libraries.txt` (Adafruit GFX Library, Adafruit BusIO, Adafruit ILI9341, Adafruit NeoPixel, ArduinoJson).
6. Presiona ▶. Haz clic sobre el diagrama para que funcionen las teclas:

| Tecla | Botón | Prueba |
|---|---|---|
| **H** (mantener) | HABLAR | Mantener = escucha · clic = acepta la pausa o dice tu estado · doble = pausa de 5 min |
| **S** | SILENCIAR | Clic = silencio · 2 s = dormir · 10 s = reiniciar |
| **B** / **A** | VOL− / VOL+ | Clic = un paso · mantener = continuo · B + A 3 s = Wi-Fi |
| **T** | Toque | Clic = halo encendido/apagado · mantener = brillo |
| H + A 3 s · H + S 3 s | Combinaciones | Modo demo · calibración |

7. En el monitor serie escribe `ayuda`. Atajos útiles: `n 20`, `n 45`, `n 70`, `n 90` (niveles de fatiga), `rostro 0`, `voz pausa`, `voz luz`, `voz estoy bien`, `fuente pc`.

Notas: la pantalla redonda GC9A01 no existe en Wokwi; se usa una ILI9341 y la cara se dibuja en su zona de 240 × 240 (el código cambia en una línea). La bocina se sustituye por un buzzer. El simulador corre más lento que la tarjeta: la cara se ve a pocos cuadros por segundo y eso es normal. Wokwi no tiene micrófono I2S: los comandos de voz se escriben (`voz pausa`).

### Guion de prueba en el simulador (≈ 10 min)

| Haz esto | Debe pasar |
|---|---|
| Arranca | Ojos se abren, «DESOFÍ», melodía; a los 2 s «Esperando a la PC» |
| `n 20` | Cara normal, halo cálido fijo |
| `n 45` | Párpados caídos, halo ámbar respirando, aviso y «¿Pausa? Pulsa HABLAR» |
| Clic en H | Pausa de 5 min: ojos cerrados, cuenta regresiva, anillo verde |
| Doble clic en H | Cancela la pausa |
| `n 90` | Anillo rojo pulsando, ojos muy abiertos; el aviso se repite cada 20 s |
| `voz estoy bien` | Avisos en pausa 10 min (la cara sigue en alerta, sin sonido) |
| Mantén H y suelta | «Te escucho» con barras azules, luego «En serie escribe voz pausa» |
| S | Ícono de silencio; los avisos ya no suenan |
| T y mantener T | Halo apagado / brillo 15 → 40 → 70 % |
| A varias veces | Barra de volumen |
| H + A 3 s | Modo DEMO: recorre todos los estados |
| S 2 s y soltar | Dormir; cualquier botón despierta |

## 2. VS Code + PlatformIO + Wokwi (opcional)

1. Instala VS Code, la extensión **PlatformIO IDE** y la extensión **Wokwi Simulator** (pide una licencia personal gratuita que se renueva cada 30 días).
2. Abre esta carpeta. Compila el entorno de simulación: `pio run -e sim`.
3. F1 → **Wokwi: Start Simulator**.
4. Con la simulación corriendo, conecta el simulador de la PC al puerto de la ESP32 simulada:
   `python pc/desofi_pc_sim.py --puerto rfc2217://localhost:4000 --auto`
5. Para la tarjeta real: `pio run -e real -t upload`.

`platformio.ini` usa la plataforma *pioarduino* porque la oficial de PlatformIO se quedó en Arduino-ESP32 2.x y este firmware necesita la 3.x.

## 3. Hardware real con Arduino IDE

- Gestor de tarjetas: **esp32 de Espressif, versión 3.x**. Placa: **ESP32S3 Dev Module**.
- Herramientas: USB CDC On Boot = **Enabled** · Flash Size = **16MB** · PSRAM = **OPI PSRAM** · Partition Scheme = cualquiera de 16 MB.
- Conecta el cable al puerto marcado **USB** de la tarjeta (el nativo, el mismo que usará la base), no al marcado COM.
- Bibliotecas (gestor de bibliotecas): Adafruit GFX Library, Adafruit GC9A01A, Adafruit ILI9341, Adafruit NeoPixel, ArduinoJson 7.x.
- En `desofi_fw/config.h` cambia `#define DESOFI_SIM 1` a `0`.

## 4. Pruebas por módulo en la protoboard

Cada programa trae en su encabezado las conexiones y qué debe pasar. Orden recomendado:

| # | Programa | Prueba | Pasa si |
|---|---|---|---|
| 01 | `01_pantalla` | Pantalla GC9A01 | Colores limpios, círculo parejo, < 25 ms por cuadro, brillo variable |
| 02 | `02_halo` | Anillo de 16 LED | Cuentas 16 LED, colores correctos, sin parpadeos |
| 03 | `03_botones_toque` | 4 botones y toque | Un evento por pulsación; el toque sube ≥ 6 % a través de 2.5 mm de plástico |
| 04 | `04_microfono` | INMP441 | Silencio −60 a −45 dBFS, voz −35 a −20 dBFS |
| 05 | `05_bocina` | MAX98357A y bocina | Tonos y barrido limpios; anota el volumen al que distorsiona |
| 06 | `06_eco` | Micrófono + bocina + HABLAR | Repite tu frase de forma entendible |
| — | `desofi_fw` con `DESOFI_SIM 0` | Todo junto | Lo mismo que el guion del simulador, ahora con el hardware y `pc/desofi_pc_sim.py` |
| 07 | `07_energia` | Consumo (Fase 2, con la placa de distribución) | Sin reinicios en 60 s; ≤ 1.5 A de pico |

**Alimentación en la protoboard:** con la tarjeta conectada por USB, mide el pin 5V con el multímetro. Si marca 4.5–5 V, alimenta desde ahí el anillo y el amplificador. Si marca 0 V, puentea los pads IN-OUT (es el mismo paso que pide el ensamble final). Con el USB de la PC no subas el halo arriba de 40 % ni la bocina arriba de 50 %.

**Al terminar, anota y mide con vernier:** pantalla, bocina, ESP32 y anillo. Si algo mide distinto de lo que asume la carcasa, se cambia un parámetro en `v03_piezas.py` y se regeneran los STL **antes** de imprimir.

## 5. Dataset de comandos de voz (con el micrófono real)

1. Carga `pruebas_modulo/04_microfono` en la tarjeta.
2. `pip install pyserial`
3. `python pc/grabar_comandos.py --puerto COM5 --persona cristian` (luego `--persona diego`, amigos, familia).
4. Graba las 13 clases: 11 comandos + `_ruido` + `_otras`. Varía distancia (20–80 cm), tono y volumen, y graba en el salón donde será la presentación.

Meta razonable: 30–50 tomas por clase y por persona, con al menos 4–5 personas. Los WAV quedan en `dataset/<palabra>/` con un `indice.csv`.

**Importante:** el modelo que corra en la ESP32 debe preparar el audio igual que `convertir()` de la prueba 04 (desplazamiento de 12 bits y filtro de CD), porque así se grabó el dataset.

## 6. Pruebas en la computadora (para el reporte)

En Linux, macOS o WSL (Windows):

```
cd pruebas_host
make libs     # descarga Adafruit GFX y ArduinoJson (una vez)
make todo     # pruebas, compilación, punta a punta, vista previa y revisión del diagrama
```

`make cara` deja en `pruebas_host/salida/` la hoja con todos los estados (`estados_cara.png`) y un video de 56 s (`simulacion_cara.mp4`), dibujados con el código del firmware.

## 7. Lo que falta (firmware v0.2)

- Modelo propio de comandos de voz en la ESP32 (CNN pequeña, int8, entrenada con su dataset).
- Frases pregrabadas en WAV en lugar de tonos.
- Wi-Fi: punto de acceso «DESOFI-xxxx» y WebSocket con el mismo protocolo.
- App de visión en la PC: reemplaza `desofi_pc_sim.py` y usa `pc/desofi_enlace.py` para hablar con el dispositivo.

## Protocolo (resumen)

JSON, un mensaje por línea, igual por USB y por Wi-Fi.

| Sentido | Mensaje | Ejemplo |
|---|---|---|
| PC → ESP32 | estado | `{"t":"estado","nivel":63,"estado":"alerta","perclos":0.21,"bostezos":3,"sesion":2700}` |
| PC → ESP32 | rostro | `{"t":"rostro","presente":false}` |
| PC → ESP32 | config | `{"t":"config","calibrado":true}` |
| Ambos | latido | `{"t":"latido"}` cada 2 s; sin latido 6 s = «sin conexión» |
| ESP32 → PC | hola | `{"t":"hola","fw":"0.1","sim":1}` |
| ESP32 → PC | boton | `{"t":"boton","id":"hablar","gesto":"doble"}` |
| ESP32 → PC | comando | `{"t":"comando","cmd":"pausa","conf":0.94}` |
| ESP32 → PC | pausa | `{"t":"pausa","seg":300}` (0 = terminó) |
| ESP32 → PC | calibrar | `{"t":"calibrar","seg":30}` |

Las líneas que empiezan con `#` son registro para personas y la PC las ignora.
