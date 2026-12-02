"""Testy filtra FIR. Uruchomienie: make test  (albo: python -m pytest model)

Komparatory (L03, jedna definicja „tego samego” w jednym miejscu):
  * model bitowy wobec float: |y_bit - y_float| <= eps = Δout/2 = 2^-14,
    gdy wejścia i współczynniki leżą na siatkach swoich formatów, a wynik
    mieści się w formacie (zostaje tylko zaokrąglenie wyjścia),
  * implementacja (C-sim, w Vitis także RTL) wobec modelu bitowego: bit w bit.
"""
import math

import numpy as np
import pytest
from scipy import signal

from model import spec
from model.design import coefficients, design_float, header_text, HDR_DIR
from model.fir_model import fir_bit, fir_float
from model.impls import build_csim, implementations
from model.vectors import vectors

VECTORS = vectors()
IMPLS = implementations()
COEFS = coefficients()
EPS_LSB = 0.5                      # Δout/2 wyrażone w LSB wyjścia Q1.13


@pytest.fixture(scope="session", autouse=True)
def _csim_binaries():
    build_csim()


def _ref(coef, x):
    q, _, frac = COEFS[coef]
    return fir_bit(x, q, frac)


def _response_db(q_or_h, scale=1.0):
    w, H = signal.freqz(np.asarray(q_or_h, float) * scale, worN=16384,
                        fs=spec.FS_HZ)
    return w, 20 * np.log10(np.abs(H) + 1e-300)


def _mask(w, hdb):
    pb, sb = w <= spec.PASSBAND_EDGE_HZ, w >= spec.STOPBAND_EDGE_HZ
    return hdb[pb].max() - hdb[pb].min(), -hdb[sb].max()


# ---------------------------------------------------------------- specyfikacja

def test_float_spelnia_maske():
    ripple, att = _mask(*_response_db(design_float()))
    assert ripple <= spec.PASSBAND_RIPPLE_DB and att >= spec.STOPBAND_ATT_DB


@pytest.mark.parametrize("coef", list(COEFS))
def test_skwantowane_spelniaja_maske(coef):
    q, _, frac = COEFS[coef]
    ripple, att = _mask(*_response_db(q, 2.0 ** -frac))
    assert ripple <= spec.PASSBAND_RIPPLE_DB, f"zafalowania {ripple:.3f} dB"
    assert att >= spec.STOPBAND_ATT_DB, f"tłumienie {att:.1f} dB"


@pytest.mark.parametrize("coef", list(COEFS))
def test_wspolczynniki_symetryczne_i_dc_rowne_1(coef):
    q, _, frac = COEFS[coef]
    assert list(q) == list(q[::-1])          # założenie wariantów v1-v4
    assert int(q.sum()) == 1 << frac         # wzmocnienie DC = 1


@pytest.mark.parametrize("coef", list(COEFS))
def test_naglowki_cpp_aktualne(coef):
    """Nagłówki HLS są wygenerowane z tych samych współczynników co model."""
    q, b, f = COEFS[coef]
    assert (HDR_DIR / f"coeffs_{coef}.h").read_text() == header_text(coef, q, b, f)


# ------------------------------------------------- model bitowy wobec float

IN_RANGE = ["losowe_w_zakresie", "sinus_1MHz", "sinus_10MHz",
            "sinus_1MHz_plus_10MHz", "male_lsb", "reczny_skok_0.5"]


@pytest.mark.parametrize("coef", list(COEFS))
@pytest.mark.parametrize("vec", IN_RANGE)
def test_model_bitowy_wobec_float(coef, vec):
    """Współczynniki float = skwantowane (na siatce): zostaje tylko zaokrąglenie."""
    q, _, frac = COEFS[coef]
    x = VECTORS[vec]
    yb = fir_bit(x, q, frac)
    yf = fir_float(x, [c / 2 ** frac for c in q])
    assert max(abs(v) for v in yf) <= spec.X_MAX + 0.5   # wynik mieści się w formacie
    err = max(abs(b - f) for b, f in zip(yb, yf))
    assert len(yb) == len(x) and err <= EPS_LSB, f"błąd {err} LSB > {EPS_LSB}"


@pytest.mark.parametrize("coef", list(COEFS))
def test_wobec_projektu_float_z_tolerancja_z_formatu(coef):
    """Błąd wobec filtra float z niezaokrąglonymi współczynnikami.

    Ograniczenie z formatu: |Δy| <= Δout/2 + max|x| * sum|h - q/2^F|  (w LSB).
    """
    q, _, frac = COEFS[coef]
    h = design_float()
    x = VECTORS["losowe_w_zakresie"]
    bound = EPS_LSB + max(abs(v) for v in x) * sum(
        abs(a - c / 2 ** frac) for a, c in zip(h, q))
    yb, yf = fir_bit(x, q, frac), fir_float(x, h)
    err = max(abs(b - f) for b, f in zip(yb, yf))
    assert err <= bound, f"błąd {err:.2f} LSB > ograniczenie {bound:.2f} LSB"


# -------------------------------------- implementacje wobec modelu bitowego

CSIM_IMPLS = [i for i in IMPLS if i.name.startswith("csim")]


@pytest.mark.parametrize("impl", CSIM_IMPLS, ids=repr)
@pytest.mark.parametrize("vec", list(VECTORS))
def test_bit_w_bit(impl, vec):
    x = VECTORS[vec]
    y = impl.run(x)
    assert len(y) == len(x) > 0, "liczba wyników różna od liczby próbek"
    exp = _ref(impl.coef, x)
    bad = [i for i, (a, b) in enumerate(zip(y, exp)) if a != b]
    assert not bad, f"{len(bad)} różnic, pierwsza [{bad[0]}]: {y[bad[0]]} != {exp[bad[0]]}"


Q15_IMPLS = [i for i in IMPLS if i.coef == "q15"]


@pytest.mark.parametrize("impl", Q15_IMPLS, ids=repr)
def test_policzony_recznie(impl):
    """Skok 0,5 (4096). Liczone ręcznie z tabeli współczynników Q1.15:
    y[n] = round(4096 * S_n / 32768) = round(S_n / 8), S_n = h[0] + ... + h[n]:
      S_0 = -17  -> -2,125 -> -2
      S_1 =   3  ->  0,375 ->  0
      S_2 =  76  ->  9,5   -> 10   (remis: zaokrąglenie w górę)
      S_3 = 211  -> 26,375 -> 26
      S_4 = 375  -> 46,875 -> 47
      S_n = 32768 dla n >= 31 -> 4096 (suma współczynników = 2^15)
    """
    y = impl.run(VECTORS["reczny_skok_0.5"])
    assert y[:5] == [-2, 0, 10, 26, 47]
    assert y[31:] == [4096] * (40 - 31)


@pytest.mark.parametrize("impl", IMPLS, ids=repr)
def test_brzegowe_wlasnosci(impl):
    """Własności z analizy, niezależne od wzorca bit w bit."""
    q, _, frac = COEFS[impl.coef]
    # impuls: odpowiedź to współczynniki (kolejność!), przeskalowane i zaokrąglone
    y = impl.run(VECTORS["impuls_max"])
    assert y[:spec.K] == [math.floor(spec.X_MAX * int(c) / 2 ** frac + 0.5) for c in q]
    # najgorszy przypadek akumulatora: sum|h| > 1, więc nasycenie
    assert impl.run(VECTORS["najgorszy_dodatni"])[spec.K - 1] == spec.X_MAX
    assert impl.run(VECTORS["najgorszy_ujemny"])[spec.K - 1] == spec.X_MIN
    # przeregulowanie odpowiedzi skokowej do maksimum: nasycenie, nie zawinięcie
    assert min(impl.run(VECTORS["skok_max"])[spec.K:]) == spec.X_MAX
    assert max(impl.run(VECTORS["skok_min"])[spec.K:]) == spec.X_MIN
    # typ II (K parzyste, symetria): zero w fs/2
    assert impl.run(VECTORS["nyquist"])[spec.K - 1:] == [0] * (64 - spec.K + 1)
    assert impl.run(VECTORS["zera"]) == [0] * 100


@pytest.mark.parametrize("impl", IMPLS, ids=repr)
def test_sinusy_tlumienie(impl):
    """1 MHz przechodzi (|H| ~ 0 dB), 10 MHz stłumione co najmniej 50 dB."""
    def amp(y):
        y = np.asarray(y[spec.K:], float)
        return np.sqrt(2) * np.sqrt(np.mean(y ** 2))
    a_in = 0.5 * spec.X_MAX
    g_pass = 20 * np.log10(amp(impl.run(VECTORS["sinus_1MHz"])) / a_in)
    a_stop = amp(impl.run(VECTORS["sinus_10MHz"]))
    assert abs(g_pass) < 0.1
    # granica: 50 dB poniżej wejścia albo poziom kilku LSB (szum zaokrąglenia)
    assert a_stop <= max(a_in * 10 ** (-spec.STOPBAND_ATT_DB / 20), 2.0)
