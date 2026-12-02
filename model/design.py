"""Projekt współczynników filtra i ich kwantyzacja.

Jeden skrypt generuje współczynniki dla modelu w Pythonie i nagłówki C++
dla HLS, więc obie strony nie mogą się rozjechać (karta C1, „Pułapki”).

Uruchomienie:  python -m model.design   (z katalogu głównego repozytorium)
"""
from pathlib import Path

import numpy as np
from scipy import signal

from model import spec

ROOT = Path(__file__).resolve().parents[1]
HDR_DIR = ROOT / "hw" / "src"


def design_float():
    """Współczynniki float z metody okien; suma = 1 (wzmocnienie DC = 1)."""
    return signal.firwin(spec.K, spec.F_CUTOFF_HZ, fs=spec.FS_HZ,
                         window=spec.WINDOW)


def quantize(h, bits, frac):
    """Zaokrąglenie do siatki 2^-frac z wymuszoną sumą 2^frac.

    Suma współczynników równa dokładnie 2^frac daje wzmocnienie DC równe 1,
    więc stała na wejściu przechodzi na wyjście bez zmiany (test ręczny).
    Poprawkę dzielimy na środkową parę, więc symetria zostaje zachowana.
    """
    q = np.round(h * 2 ** frac).astype(np.int64)
    r = (1 << frac) - int(q.sum())
    assert r % 2 == 0, "suma symetrycznych współczynników typu II jest parzysta"
    mid = len(q) // 2
    q[mid - 1] += r // 2
    q[mid] += r // 2
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    assert q.min() >= lo and q.max() <= hi, "współczynnik poza formatem"
    assert np.array_equal(q, q[::-1]), "symetria utracona"
    return q


def coefficients():
    """Słownik: nazwa formatu -> (q: int64[K], bits, frac)."""
    h = design_float()
    return {name: (quantize(h, b, f), b, f)
            for name, (b, f) in spec.COEF_FORMATS.items()}


def header_text(name, q, bits, frac):
    vals = ",\n    ".join(", ".join(f"{int(v):6d}" for v in q[i:i + 8])
                          for i in range(0, len(q), 8))
    return f"""// WYGENEROWANO przez model/design.py — nie edytować ręcznie.
// Format współczynników: Q1.{frac} ({bits} bitów ze znakiem), suma = 2^{frac}.
// Filtr: K = {spec.K}, fs = {spec.FS_HZ/1e6:g} MHz, odcięcie {spec.F_CUTOFF_HZ/1e6:g} MHz, okno {spec.WINDOW}.
#pragma once
#include "fir.h"

constexpr int COEF_W = {bits};
constexpr int COEF_F = {frac};
typedef ap_int<COEF_W> coef_t;

static const coef_t H[K] = {{
    {vals}
}};
"""


def write_headers():
    """Zapisuje nagłówki tylko przy zmianie treści (bez zbędnej rekompilacji)."""
    for name, (q, b, f) in coefficients().items():
        p = HDR_DIR / f"coeffs_{name}.h"
        text = header_text(name, q, b, f)
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            p.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write_headers()
    for name, (q, b, f) in coefficients().items():
        print(f"{name}: Q1.{f}, suma = {q.sum()}, max = {q.max()}, "
              f"suma |q| / 2^{f} = {np.abs(q).sum() / 2**f:.4f}")
