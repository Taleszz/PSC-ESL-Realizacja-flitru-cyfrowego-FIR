// WYGENEROWANO przez model/design.py — nie edytować ręcznie.
// Format współczynników: Q1.11 (12 bitów ze znakiem), suma = 2^11.
// Filtr: K = 32, fs = 40 MHz, odcięcie 4 MHz, okno hamming.
#pragma once
#include "fir.h"

constexpr int COEF_W = 12;
constexpr int COEF_F = 11;
typedef ap_int<COEF_W> coef_t;

static const coef_t H[K] = {
        -1,      1,      5,      8,     10,      6,     -8,    -29,
       -49,    -53,    -27,     37,    134,    245,    344,    401,
       401,    344,    245,    134,     37,    -27,    -53,    -49,
       -29,     -8,      6,     10,      8,      5,      1,     -1
};
