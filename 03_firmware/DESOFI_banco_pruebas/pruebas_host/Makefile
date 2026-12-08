# DESOFÍ · Pruebas en la computadora (Linux, macOS o Windows con MSYS2/MinGW)
#   make libs      descarga Adafruit GFX y ArduinoJson (una sola vez, requiere git)
#   make pruebas   compila y corre las pruebas de la lógica
#   make cara      dibuja todas las expresiones en salida/ (archivos .ppm)
#   make revisar   compila el firmware completo contra stubs (SIM=1 y SIM=0)
#   make enlace    prueba de punta a punta: firmware en la PC ↔ pc/desofi_enlace.py (Linux/macOS)
#   make grabadora prueba de punta a punta de la grabadora del dataset (Linux/macOS)
#   make todo      todo lo anterior + revisión del diagrama de Wokwi
FW   = ../desofi_fw
GFX  = $(if $(wildcard libs/Adafruit-GFX-Library/src/Adafruit_GFX.h),libs/Adafruit-GFX-Library/src,libs/Adafruit-GFX-Library)
AJ   = libs/ArduinoJson/src
CXX ?= g++
FLAGS = -std=gnu++17 -O1 -Wall -Wextra -Wno-unused-parameter -I$(FW)
ARD   = -DARDUINO=200 -Istubs -I$(GFX)
JSON  = -I$(AJ)
LOGICA = $(FW)/gestos.cpp $(FW)/app.cpp $(FW)/sonido.cpp $(FW)/halo.cpp $(FW)/mfcc.cpp $(FW)/red_voz.cpp

all: pruebas

libs:
	mkdir -p libs
	test -d $(GFX) || git clone --depth 1 https://github.com/adafruit/Adafruit-GFX-Library $(GFX)
	test -d libs/ArduinoJson || git clone --depth 1 https://github.com/bblanchon/ArduinoJson libs/ArduinoJson

build/protocolo.o: $(FW)/protocolo.cpp $(FW)/protocolo.h
	mkdir -p build
	$(CXX) $(FLAGS) $(JSON) -c $< -o $@

build/gfx.o: $(GFX)/Adafruit_GFX.cpp
	mkdir -p build
	$(CXX) -std=gnu++17 -O1 -w $(ARD) -c $< -o $@

build/cara.o: $(FW)/cara.cpp $(FW)/cara.h
	mkdir -p build
	$(CXX) $(FLAGS) $(ARD) -c $< -o $@

build/stubs.o: stubs/stubs.cpp
	mkdir -p build
	$(CXX) $(FLAGS) $(ARD) -c $< -o $@

build/test_logica: test_logica.cpp $(LOGICA) build/protocolo.o build/cara.o build/gfx.o build/stubs.o
	$(CXX) $(FLAGS) $(ARD) test_logica.cpp $(LOGICA) build/protocolo.o build/cara.o build/gfx.o build/stubs.o -o $@

pruebas: build/test_logica
	./build/test_logica

build/render_cara: render_cara.cpp $(LOGICA) build/protocolo.o build/cara.o build/gfx.o build/stubs.o
	$(CXX) $(FLAGS) $(ARD) render_cara.cpp $(LOGICA) build/protocolo.o build/cara.o build/gfx.o build/stubs.o -o $@

cara: build/render_cara
	mkdir -p salida
	./build/render_cara salida
	python3 vista_previa.py salida || echo "(para la imagen y el video: pip install pillow numpy, y ffmpeg)"

revisar: build/protocolo.o build/cara.o build/gfx.o build/stubs.o
	for s in 1 0; do \
	  $(CXX) $(FLAGS) $(ARD) $(JSON) -DDESOFI_SIM=$$s -x c++ $(FW)/desofi_fw.ino -x none $(LOGICA) build/protocolo.o build/cara.o build/gfx.o build/stubs.o stubs/main_ino.cpp -o build/fw_sim$$s || exit 1; \
	  echo "firmware DESOFI_SIM=$$s: compila"; \
	done
	for d in ../pruebas_modulo/*/; do \
	  n=$$(basename $$d); \
	  $(CXX) $(FLAGS) $(ARD) -include Arduino.h -x c++ $$d$$n.ino -x none build/gfx.o build/stubs.o stubs/main_ino.cpp -o build/$$n || exit 1; \
	  echo "$$n: compila"; \
	done

build/fw_vivo: $(LOGICA) build/protocolo.o build/cara.o build/gfx.o $(FW)/desofi_fw.ino stubs/stubs.cpp stubs/main_vivo.cpp
	$(CXX) $(FLAGS) $(ARD) $(JSON) -DSTUB_VIVO -DDESOFI_SIM=1 -x c++ $(FW)/desofi_fw.ino -x none $(LOGICA) build/protocolo.o build/cara.o build/gfx.o stubs/stubs.cpp stubs/main_vivo.cpp -o $@

enlace: build/fw_vivo
	python3 prueba_enlace.py

build/mic_vivo: ../pruebas_modulo/04_microfono/04_microfono.ino stubs/stubs.cpp stubs/main_vivo.cpp stubs/ESP_I2S.h
	mkdir -p build
	$(CXX) $(FLAGS) $(ARD) -DSTUB_VIVO -include Arduino.h -x c++ $< -x none stubs/stubs.cpp stubs/main_vivo.cpp -o $@

grabadora: build/mic_vivo
	python3 prueba_grabadora.py

todo: pruebas revisar enlace grabadora cara
	python3 revisar_diagrama.py

clean:
	rm -rf build salida

.PHONY: all libs pruebas cara revisar enlace grabadora todo clean
