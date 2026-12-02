// WYGENEROWANO przez model/design.py — nie edytować ręcznie.
// Format współczynników: Q1.15 (16 bitów ze znakiem), suma = 2^15.
// Filtr: K = 32, fs = 40 MHz, odcięcie 4 MHz, okno hamming.
#pragma once
#include "fir.h"

constexpr int COEF_W = 16;
constexpr int COEF_F = 15;
typedef ap_int<COEF_W> coef_t;

static const coef_t H[K] = {
       -17,     20,     73,    135,    164,     91,   -129,   -466,
      -783,   -850,   -435,    588,   2141,   3927,   5501,   6424,
      6424,   5501,   3927,   2141,    588,   -435,   -850,   -783,
      -466,   -129,     91,    164,    135,     73,     20,    -17
};
