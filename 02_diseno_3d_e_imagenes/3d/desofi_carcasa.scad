// =====================================================================
//  DESOFÍ — Detector Embebido de Somnolencia con Observación Facial
//           e Interacción por voz
//  Carcasa paramétrica tipo "puck" (inspirada en altavoces inteligentes)
//  Unidades: milímetros. Abrir en OpenSCAD 2021+ (F5 vista, F6 render).
//  Cambia PIEZA para exportar cada parte a STL por separado.
// =====================================================================

PIEZA = "ensamble";   // "ensamble" | "carcasa" | "tapa" | "difusor" | "base"

// ---------- Parámetros generales ----------
R_OUT   = 50;     // radio exterior (Ø100)
WALL    = 2.4;    // espesor de pared
H_SHELL = 43;     // altura de la carcasa
T_LID   = 3;      // espesor de la tapa
T_BASE  = 3;      // espesor de la base
TOL     = 0.3;    // holgura de impresión entre piezas
R_IN    = R_OUT - WALL;

// ---------- Tapa: pantalla, anillo de luz, botones y micrófono ----------
R_WIN      = 17;     // ventana para pantalla redonda GC9A01 1.28" (área activa ≈ Ø32.4)
R_RING_IN  = 28;     // ranura del difusor sobre el anillo WS2812 de 24 LED
R_RING_OUT = 32;
R_BTN      = 41;     // radio donde van los botones
D_BTN      = 7;      // diámetro del botón (pulsador 6x6 con capuchón)
ANG_BTN    = [215, 325];   // "Hablar" y "Silenciar"
D_MIC      = 2;      // puerto acústico del INMP441 (ángulo 90°, al frente)

// ---------- Perforación lateral (salida de sonido) ----------
FILAS_Z   = [8, 12.5, 17];
HOYOS_FIL = 64;
D_HOYO    = 2.5;

// ---------- USB-C trasero (conector de panel con extensión corta a la DevKitC) ----------
USB_W = 13; USB_H = 7; USB_Z = 10;

$fn = 96;

module carcasa() {
    difference() {
        cylinder(r = R_OUT, h = H_SHELL);
        translate([0, 0, -1]) cylinder(r = R_IN, h = H_SHELL + 2);
        // perforación lateral escalonada (se omite junto al USB-C)
        for (f = [0 : len(FILAS_Z) - 1])
            for (k = [0 : HOYOS_FIL - 1]) {
                a = 360 * (k + 0.5 * (f % 2)) / HOYOS_FIL;
                if (abs(((a - 270 + 180) % 360) - 180) >= 12)
                    rotate([0, 0, a]) translate([R_OUT, 0, FILAS_Z[f]])
                        rotate([0, 90, 0]) cylinder(d = D_HOYO, h = 8, center = true, $fn = 12);
            }
        // recorte USB-C (parte trasera = -Y)
        translate([0, -R_OUT, USB_Z]) cube([USB_W, 8, USB_H], center = true);
    }
}

module tapa() {
    difference() {
        union() {
            translate([0, 0, H_SHELL]) cylinder(r = R_OUT, h = T_LID);
            // pestaña interior que encaja a presión en la carcasa
            translate([0, 0, H_SHELL - 4]) difference() {
                cylinder(r = R_IN - TOL, h = 4);
                translate([0, 0, -1]) cylinder(r = R_IN - 2, h = 6);
            }
        }
        translate([0, 0, H_SHELL - 1]) cylinder(r = R_WIN, h = T_LID + 2);
        translate([0, 0, H_SHELL - 1]) difference() {
            cylinder(r = R_RING_OUT, h = T_LID + 2);
            translate([0, 0, -1]) cylinder(r = R_RING_IN, h = T_LID + 4);
        }
        for (g = ANG_BTN)
            translate([R_BTN * cos(g), R_BTN * sin(g), H_SHELL - 1]) cylinder(d = D_BTN, h = T_LID + 2, $fn = 32);
        translate([0, R_BTN, H_SHELL - 1]) cylinder(d = D_MIC, h = T_LID + 2, $fn = 16);
    }
}

// Imprimir en PLA/PETG blanco o natural para que difunda la luz del anillo
module difusor() {
    translate([0, 0, H_SHELL]) difference() {
        cylinder(r = R_RING_OUT - 0.15, h = T_LID);
        translate([0, 0, -1]) cylinder(r = R_RING_IN + 0.15, h = T_LID + 2);
    }
}

module base() {
    difference() {
        cylinder(r = R_IN - TOL, h = T_BASE);
        // rejilla para la bocina de 40 mm (dispara hacia abajo)
        for (x = [-15 : 5 : 15]) for (y = [-15 : 5 : 15])
            if (x * x + y * y <= 16 * 16)
                translate([x, y - 18, -1]) cylinder(d = 2.8, h = T_BASE + 2, $fn = 12);
    }
    // patas (pegar fieltro o goma)
    for (a = [45, 135, 225, 315])
        translate([34 * cos(a), 34 * sin(a), -3]) cylinder(r = 5, h = 3, $fn = 32);
    // postes de 18 mm para la placa perforada 5x7 cm (tornillo M2.5/M3 autorroscante)
    // La bocina (≈15 mm de alto) queda debajo de la placa.
    for (p = [[-32.5, -22.5], [32.5, -22.5], [-32.5, 22.5], [32.5, 22.5]])
        translate([p[0], p[1], T_BASE]) difference() {
            cylinder(r = 3.2, h = 18, $fn = 24);
            cylinder(r = 1.2, h = 19, $fn = 16);
        }
}

if (PIEZA == "carcasa") carcasa();
else if (PIEZA == "tapa") tapa();
else if (PIEZA == "difusor") difusor();
else if (PIEZA == "base") base();
else {
    color("#c3c7cf") carcasa();
    color("#e4e6eb") tapa();
    color("#8b6bff") difusor();
    color("#8d939e") base();
}
