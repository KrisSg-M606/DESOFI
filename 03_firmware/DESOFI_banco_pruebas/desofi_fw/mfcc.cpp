// DESOFÍ · MFCC del modelo de voz. Debe dar lo mismo que voz_mfcc.py (ver prueba_host.cpp).
#include "mfcc.h"

#include <math.h>
#include <string.h>

static float hann_[MFCC_VENTANA];
static float mel_[MFCC_NMEL][MFCC_NBINS];
static float dct_[MFCC_NMFCC][MFCC_NMEL];
static float re_[MFCC_NFFT], im_[MFCC_NFFT];
static float cosT_[MFCC_NFFT / 2], sinT_[MFCC_NFFT / 2];
static uint16_t rev_[MFCC_NFFT];
static bool listo_ = false;

static double hzAMel(double f) { return 2595.0 * log10(1.0 + f / 700.0); }
static double melAHz(double m) { return 700.0 * (pow(10.0, m / 2595.0) - 1.0); }

void mfccIniciar() {
  if (listo_) return;
  for (int n = 0; n < MFCC_VENTANA; n++) hann_[n] = (float)(0.5 - 0.5 * cos(2.0 * M_PI * n / MFCC_VENTANA));
  double mmin = hzAMel(20.0), mmax = hzAMel(7600.0), hz[MFCC_NMEL + 2];
  for (int i = 0; i < MFCC_NMEL + 2; i++) hz[i] = melAHz(mmin + (mmax - mmin) * i / (MFCC_NMEL + 1));
  for (int m = 0; m < MFCC_NMEL; m++)
    for (int k = 0; k < MFCC_NBINS; k++) {
      double f = (double)k * MFCC_SR / MFCC_NFFT;
      double sube = (f - hz[m]) / (hz[m + 1] - hz[m]), baja = (hz[m + 2] - f) / (hz[m + 2] - hz[m + 1]);
      double v = sube < baja ? sube : baja;
      mel_[m][k] = (float)(v > 0 ? v : 0);
    }
  for (int k = 0; k < MFCC_NMFCC; k++)
    for (int n = 0; n < MFCC_NMEL; n++) {
      double d = cos(M_PI * k * (2 * n + 1) / (2.0 * MFCC_NMEL)) * sqrt(2.0 / MFCC_NMEL);
      if (k == 0) d /= sqrt(2.0);
      dct_[k][n] = (float)d;
    }
  for (int i = 0; i < MFCC_NFFT / 2; i++) {
    cosT_[i] = (float)cos(2.0 * M_PI * i / MFCC_NFFT);
    sinT_[i] = (float)-sin(2.0 * M_PI * i / MFCC_NFFT);
  }
  int bits = 0;
  while ((1 << bits) < MFCC_NFFT) bits++;
  for (int i = 0; i < MFCC_NFFT; i++) {
    int r = 0;
    for (int b = 0; b < bits; b++)
      if (i & (1 << b)) r |= 1 << (bits - 1 - b);
    rev_[i] = (uint16_t)r;
  }
  listo_ = true;
}

static void fft() {  // radix-2 iterativa, en el lugar
  for (int i = 0; i < MFCC_NFFT; i++)
    if (rev_[i] > i) {
      float t = re_[i]; re_[i] = re_[rev_[i]]; re_[rev_[i]] = t;
      t = im_[i]; im_[i] = im_[rev_[i]]; im_[rev_[i]] = t;
    }
  for (int largo = 2; largo <= MFCC_NFFT; largo <<= 1) {
    int mitad = largo / 2, paso = MFCC_NFFT / largo;
    for (int i = 0; i < MFCC_NFFT; i += largo)
      for (int j = 0; j < mitad; j++) {
        float wr = cosT_[j * paso], wi = sinT_[j * paso];
        int a = i + j, b = a + mitad;
        float tr = re_[b] * wr - im_[b] * wi, ti = re_[b] * wi + im_[b] * wr;
        re_[b] = re_[a] - tr; im_[b] = im_[a] - ti;
        re_[a] += tr; im_[a] += ti;
      }
  }
}

void mfccCalcular(const int16_t *audio, float *salida) {
  if (!listo_) mfccIniciar();
  float pot[MFCC_NBINS], lmel[MFCC_NMEL];
  for (int c = 0; c < MFCC_CUADROS; c++) {
    const int16_t *x = audio + c * MFCC_SALTO;
    for (int n = 0; n < MFCC_NFFT; n++) {
      re_[n] = n < MFCC_VENTANA ? (x[n] / 32768.0f) * hann_[n] : 0.0f;
      im_[n] = 0.0f;
    }
    fft();
    for (int k = 0; k < MFCC_NBINS; k++) pot[k] = re_[k] * re_[k] + im_[k] * im_[k];
    for (int m = 0; m < MFCC_NMEL; m++) {
      float e = 0;
      for (int k = 0; k < MFCC_NBINS; k++) e += mel_[m][k] * pot[k];
      lmel[m] = logf(e + 1e-6f);
    }
    for (int k = 0; k < MFCC_NMFCC; k++) {
      float s = 0;
      for (int m = 0; m < MFCC_NMEL; m++) s += dct_[k][m] * lmel[m];
      salida[c * MFCC_NMFCC + k] = s;
    }
  }
}

size_t mfccInicioMejorSegundo(const int16_t *audio, size_t n) {
  if (n <= MFCC_MUESTRAS) return 0;
  const size_t V = 1600;  // 100 ms
  double e = 0, mejor = -1;
  size_t imejor = 0;
  for (size_t i = 0; i < V; i++) e += (double)audio[i] * audio[i];
  for (size_t i = 0;; i++) {
    if (e > mejor) { mejor = e; imejor = i; }
    if (i + V >= n) break;
    e += (double)audio[i + V] * audio[i + V] - (double)audio[i] * audio[i];
  }
  long centro = (long)imejor + 800, ini = centro - MFCC_MUESTRAS / 2;
  if (ini < 0) ini = 0;
  if (ini > (long)(n - MFCC_MUESTRAS)) ini = (long)(n - MFCC_MUESTRAS);
  return (size_t)ini;
}
