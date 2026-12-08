// DESOFÍ · firmware v0.1 (banco de pruebas)
// Configuración general y mapa de pines. Los pines son los mismos en la
// simulación (Wokwi) y en el hardware real, para que el diagrama del
// simulador sirva también como guía de conexiones en la protoboard.
#pragma once

// 1 = simulación en Wokwi (pantalla ILI9341, buzzer, botón en lugar del toque)
// 0 = hardware real (pantalla GC9A01A, micrófono INMP441, MAX98357A, toque)
#ifndef DESOFI_SIM
#define DESOFI_SIM 1
#endif

#define DESOFI_FW_VERSION "0.1"

// ---------- Micrófono INMP441 (I2S0, entrada) ----------
#define PIN_MIC_SCK 4    // J1-4
#define PIN_MIC_WS 5     // J1-5
#define PIN_MIC_SD 6     // J1-6

// ---------- Amplificador MAX98357A (I2S1, salida) ----------
#define PIN_AMP_DIN 7    // J1-7
#define PIN_AMP_BCLK 15  // J1-8
#define PIN_AMP_LRC 16   // J1-9
#define PIN_AMP_SD 8     // J1-12  alto = encendido, canal izquierdo

// ---------- Pantalla redonda GC9A01 (SPI) ----------
#define PIN_TFT_MOSI 11  // J1-17  (DIN)
#define PIN_TFT_SCK 12   // J1-18  (CLK)
#define PIN_TFT_CS 10    // J1-16
#define PIN_TFT_DC 9     // J1-15
#define PIN_TFT_RST 14   // J1-20
#define PIN_TFT_BL 21    // J3-18  brillo por PWM

// ---------- Entradas ----------
#define PIN_TOQUE 13          // J1-19  TOUCH13 (en Wokwi es un botón)
#define PIN_BTN_HABLAR 1      // J3-4
#define PIN_BTN_SILENCIAR 2   // J3-5
#define PIN_BTN_VOLMENOS 40   // J3-8
#define PIN_BTN_VOLMAS 39     // J3-9

// ---------- Halo ----------
#define PIN_HALO 18      // J1-11  por R1 de 330 Ω en el hardware real
#define HALO_LEDS 16

// ---------- Solo simulación ----------
#define PIN_BUZZER_SIM 17  // GPIO libre; en el hardware real no se usa

// ---------- Varios ----------
#define SERIAL_BAUD 115200
#define CARA_LADO 240        // la cara se dibuja en un lienzo de 240 x 240
#define CARA_FPS_MS 50       // como máximo 20 cuadros por segundo
#define TOQUE_MARGEN_PCT 6   // % sobre la lectura en reposo para detectar el toque
