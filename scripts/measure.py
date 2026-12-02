"""Pomiary dokładności na symulacji C wariantów (te same binaria co w testach).

  * charakterystyka zmierzona: sinusy 0,25-19,75 MHz (amplituda 0,9) przez
    tb_v<N> w trybie filtra; amplituda wyjścia z dopasowania metodą najmniejszych
    kwadratów do sinusa i kosinusa o znanej częstotliwości -> results/sweep.csv,
  * błąd wobec projektu float (niezaokrąglone współczynniki, bez nasycenia)
    na wektorze losowe_w_zakresie -> results/accuracy.csv.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import spec  # noqa: E402
from model.design import coefficients, design_float  # noqa: E402
from model.fir_model import fir_float  # noqa: E402
from model.impls import implementations  # noqa: E402
from model.vectors import vectors  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FREQS = np.arange(0.25e6, 20e6, 0.5e6)
N_TONE = 2000
AMP = 0.9


def tone_gain_db(run, f):
    n = np.arange(N_TONE)
    x = np.round(AMP * spec.X_MAX * np.sin(2 * np.pi * f * n / spec.FS_HZ)).astype(int)
    y = np.asarray(run(x.tolist()), float)[spec.K:]
    nn = n[spec.K:]
    A = np.column_stack([np.sin(2 * np.pi * f * nn / spec.FS_HZ),
                         np.cos(2 * np.pi * f * nn / spec.FS_HZ)])
    ay = np.hypot(*np.linalg.lstsq(A, y, rcond=None)[0])
    ax = np.hypot(*np.linalg.lstsq(A, x[spec.K:].astype(float), rcond=None)[0])
    return 20 * np.log10(max(ay, 1e-12) / ax)


def main():
    impls = [i for i in implementations() if i.name.startswith("csim")]
    h = design_float()
    x = vectors()["losowe_w_zakresie"]
    yf = np.asarray(fir_float(x, h))
    sweep_rows, acc_rows = [], []
    for im in impls:
        gains = [tone_gain_db(im.run, f) for f in FREQS]
        for f, g in zip(FREQS, gains):
            sweep_rows.append({"impl": im.name, "f_mhz": f / 1e6, "gain_db": round(g, 3)})
        q, b, frac = coefficients()[im.coef]
        w, H = signal.freqz(q / 2 ** frac, worN=16384, fs=spec.FS_HZ)
        att_model = -20 * np.log10(np.abs(H[w >= spec.STOPBAND_EDGE_HZ]).max())
        sb = [g for f, g in zip(FREQS, gains) if f >= spec.STOPBAND_EDGE_HZ]
        err = np.asarray(im.run(x), float) - yf
        acc_rows.append({
            "wariant": int(im.name.split("v")[1]), "format": f"Q1.{frac}",
            "tlumienie_model_db": round(float(att_model), 1),
            "tlumienie_zmierzone_db": round(float(-max(sb)), 1),
            "max_blad_lsb": round(float(np.abs(err).max()), 2),
            "rms_blad_lsb": round(float(np.sqrt(np.mean(err ** 2))), 3),
        })
        print(acc_rows[-1])
    out = ROOT / "results"
    for name, rows in [("sweep.csv", sweep_rows), ("accuracy.csv", acc_rows)]:
        with open(out / name, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
