"""Model referencyjny filtra FIR: wersja zmiennoprzecinkowa i bitowa.

Oba modele są celowo zapisane wprost z definicji (L03: „prosty, oczywiście
poprawny i wykonywalny”):

    y[n] = sum_{k=0}^{K-1} h[k] * x[n-k],   x[n] = 0 dla n < 0 (stan po resecie)

Model bitowy liczy na liczbach całkowitych Pythona (bez przepełnień),
a potem robi to samo co sprzęt:
    1. akumulator = suma iloczynów próbek Q1.13 i współczynników Q1.F,
    2. zaokrąglenie „połówka w górę”: (acc + 2^(F-1)) >> F  (przesunięcie = floor),
    3. nasycenie do 14 bitów: [-8192, 8191].
"""
from model import spec


def round_half_up_shift(acc, frac):
    """Zaokrąglenie do najbliższej, remis w stronę +nieskończoności."""
    return (acc + (1 << (frac - 1))) >> frac


def saturate(v, bits=spec.X_BITS):
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return hi if v > hi else lo if v < lo else v


def fir_bit(x, q, frac):
    """Model bitowy. x: liczby całkowite Q1.13, q: współczynniki Q1.frac.

    Zwraca listę liczb całkowitych Q1.13 tej samej długości co x.
    """
    q = [int(c) for c in q]
    state = [0] * len(q)                  # state[k] = x[n-k]
    y = []
    for xn in x:
        state = [int(xn)] + state[:-1]
        acc = sum(c * s for c, s in zip(q, state))
        y.append(saturate(round_half_up_shift(acc, frac)))
    return y


def fir_float(x, h):
    """Model zmiennoprzecinkowy (float64), bez kwantyzacji i nasycenia."""
    state = [0.0] * len(h)
    y = []
    for xn in x:
        state = [float(xn)] + state[:-1]
        y.append(sum(float(c) * s for c, s in zip(h, state)))
    return y


def accumulator_bits(q, coef_bits, x_bits=spec.X_BITS):
    """Szerokość akumulatora: z ogólnego wzoru i z najgorszego przypadku.

    Ogólnie (L03): x_bits + coef_bits + ceil(log2 K).
    Najgorszy przypadek: |acc| <= sum|q| * 2^(x_bits-1); +1 bit znaku.
    Zwraca (ogólna, ciasna, najgorsza wartość |acc|).
    """
    import math
    general = x_bits + coef_bits + math.ceil(math.log2(len(q)))
    worst = sum(abs(int(c)) for c in q) * (1 << (x_bits - 1))
    tight = worst.bit_length() + 1
    return general, tight, worst
