"""Charakterystyka filtra na płytce odczytana z nagrania ekranu PicoScope 7.

Pomiar (30.11.2026): generator PicoScope przemiata sinus 1 Hz – 15 MHz
(200 Hz co 20 µs) na wejście CH1 Zmod Scope; PicoScope w trybie widma,
kanał A = wyjście CH1 Zmod AWG (filtr), kanał B = wyjście CH2 (próbka bez
filtru). Na nagraniu jest fragment z samym kanałem A i fragment z samym B.

Metoda: z każdej klatki (15 kl./s) odczytujemy górną obwiednię śladu każdego
kanału (kolor piksela), przeliczamy położenie na MHz i dBu ze skali osi,
odejmujemy stałe prążki (mediana po klatkach) i bierzemy najwyższy nadmiar
jako aktualny ton generatora. W przedziałach po 0,25 MHz bierzemy maksimum
(jak „peak hold”). H(f) = A − B [dB].

Kalibracja osi dla nagrania 1920×1080 z tego pomiaru: 0 MHz przy x = 509,
82,06 px/MHz; +10 dBu przy y = 95, 8,738 px/dB. Inne nagranie = nowa kalibracja.

Użycie: python scripts/picoscope_wideo.py nagranie.mp4
Wyjście: results/plytka_picoscope.csv, results/figures/charakterystyka_picoscope.png
"""
import csv
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy import signal  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model import spec  # noqa: E402
from model.design import coefficients  # noqa: E402

W, H = 1920, 1080
X0, X1, Y0, Y1 = 509, 1832, 95, 1012
PX_MHZ, PX_DB, TOP_DBU = 82.06, 8.738, 10.0
FPS = 15
LEAK_MHZ = 5.0          # powyżej: odczyt ograniczony przenikiem, nie filtrem


def envelopes(video):
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={FPS}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    eA, eB = [], []
    while True:
        buf = p.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        im = np.frombuffer(buf, np.uint8).reshape(H, W, 3)[Y0:Y1, X0:X1].astype(np.int16)
        r, g, b = im[..., 0], im[..., 1], im[..., 2]
        blue = (b > r + 25) & (b > 80) & (g > 50)
        red = (r > b + 20) & (r > 55) & (g < 45)
        for mask, out in ((blue, eA), (red, eB)):
            top = np.argmax(mask, 0).astype(float)
            top[~mask.any(0)] = np.nan
            out.append(TOP_DBU - top / PX_DB)
    return np.array(eA), np.array(eB)


def visible(L):
    return np.isfinite(L).mean(1) > 0.5


def tones(L, vis):
    """(f, poziom) aktualnego tonu w klatkach vis (tylko ten kanał na ekranie:
    przy dwóch śladach jeden zasłania szczyty drugiego)."""
    L = L.copy()
    L[L > TOP_DBU - 2] = np.nan          # znaczniki osi przy górnej krawędzi
    M = L.copy()
    for s in (-2, -1, 1, 2):
        M = np.fmax(M, np.roll(L, s, 1))
    M = M[vis]
    base = np.nanmedian(M, 0)
    lo, hi = int(0.3 * PX_MHZ), int(15.2 * PX_MHZ)
    out = []
    for row in M:
        ex = (row - base)[lo:hi]
        if np.all(np.isnan(ex)):
            continue
        i = int(np.nanargmax(ex)) + lo
        if ex[i - lo] > 25:
            out.append((i / PX_MHZ, row[i]))
    return np.array(out)


def main():
    video = sys.argv[1]
    LA, LB = envelopes(video)
    vA, vB = visible(LA), visible(LB)
    visA, visB = vA & ~vB, vB & ~vA
    A = tones(LA, visA)
    B = tones(LB, visB)
    q, _, frac = coefficients()["q15"]
    h = np.asarray(q, float) / 2 ** frac
    rows = []
    for b0 in np.arange(0.75, 15.0, 0.25):
        ma = (A[:, 0] >= b0) & (A[:, 0] < b0 + 0.25)
        mb = (B[:, 0] >= b0) & (B[:, 0] < b0 + 0.25)
        if ma.sum() < 2 or mb.sum() < 2:
            continue
        fc = b0 + 0.125
        _, Hm = signal.freqz(h, worN=[fc * 1e6], fs=spec.FS_HZ)
        rows.append((fc, A[ma, 1].max(), B[mb, 1].max(), 20 * np.log10(abs(Hm[0]))))
    rows = np.array(rows)
    out = ROOT / "results" / "plytka_picoscope.csv"
    with open(out, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(["f_mhz", "a_wyjscie_dbu", "b_wejscie_dbu", "h_db_pomiar", "h_db_model",
                    "uwagi"])
        for f, a, b, m in rows:
            w.writerow([f"{f:.3f}", f"{a:.2f}", f"{b:.2f}", f"{a - b:.2f}", f"{m:.2f}",
                        "przenik, nie filtr" if f > LEAK_MHZ else ""])
    print(f"klatki: A {visA.sum()}, B {visB.sum()}; tony: A {len(A)}, B {len(B)}; "
          f"zapisano {out.relative_to(ROOT)}")

    f = np.linspace(0, 15.5, 800)
    _, Hm = signal.freqz(h, worN=f * 1e6, fs=spec.FS_HZ)
    fig, ax = plt.subplots(figsize=(8, 4.8), constrained_layout=True)
    ax.plot(f, 20 * np.log10(np.maximum(abs(Hm), 1e-6)), color="#52514e", lw=1.2,
            label="model (Q1.15, v2)")
    ok = rows[:, 0] <= LEAK_MHZ
    ax.plot(rows[ok, 0], rows[ok, 1] - rows[ok, 2], "o", ms=4.5, color="#2a78d6",
            label="płytka: PicoScope A − B")
    ax.plot(rows[~ok, 0], rows[~ok, 1] - rows[~ok, 2], "o", ms=4, mfc="none",
            color="#9a9893", label="płytka: odczyt ograniczony przenikiem")
    ax.hlines(-spec.STOPBAND_ATT_DB, 7, 15.5, colors="#c0392b", linestyles="--", lw=1.2,
              label="maska: −50 dB od 7 MHz")
    ax.set_xlim(0, 15.5)
    ax.set_ylim(-90, 5)
    ax.set_xlabel("częstotliwość [MHz]")
    ax.set_ylabel("|H| [dB]")
    ax.grid(color="#e4e3df")
    ax.set_title("Na płytce pasmo i zbocze filtra zgadzają się z modelem do ok. 5 MHz (v2)",
                 loc="left", fontweight="bold", fontsize=11)
    ax.legend(loc="lower left", fontsize=8.5, frameon=False)
    png = ROOT / "results" / "figures" / "charakterystyka_picoscope.png"
    fig.savefig(png, dpi=150)
    print(f"zapisano {png.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
