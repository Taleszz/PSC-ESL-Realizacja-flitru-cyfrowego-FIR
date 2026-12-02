"""Charakterystyka filtra na płytce z pomiaru NanoVNA (pliki Touchstone .s2p).

Pomiar (szczegóły: docs/integracja_eclypse.md, część 5b):
  port 1 (CH0 NanoVNA) -> wejście CH1 Zmod Scope,
  port 2 (CH1 NanoVNA) -> wyjście CH1 Zmod AWG (wyjście filtra)  -> plik ch1.s2p,
  port 2 (CH1 NanoVNA) -> wyjście CH2 Zmod AWG (próbka bez filtru) -> plik ch2.s2p,
  opcjonalnie port 2 bez kabla (tło szumu)                          -> plik tlo.s2p.

Filtr = S21(ch1) / S21(ch2). W ilorazie znika wszystko, co oba pomiary mają
wspólne: ADC, DAC z opadaniem sinc, pasmo modułów Zmod, kable i niedopasowanie
wejścia Scope (1 MΩ zamiast 50 Ω). Oba kanały AWG wychodzą z tej samej próbki
z tym samym opóźnieniem potoku, więc różnica faz to opóźnienie samego filtra:
(K-1)/2 = 15,5 próbki = 387,5 ns przy 40 MS/s.

Użycie:
  py scripts/vna_compare.py ch1.s2p ch2.s2p                 (wariant 2, Q1.15)
  py scripts/vna_compare.py ch1.s2p ch2.s2p --wariant 3 --tlo tlo.s2p
Wyjście: results/figures/charakterystyka_vna.png, results/vna_pomiar.csv
"""
import argparse
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy import signal  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model import spec, toolchain  # noqa: E402
from model.design import coefficients  # noqa: E402

FIG = ROOT / "results" / "figures"
C1, C3 = "#2a78d6", "#1baf7a"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
UNITS = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}


def read_s2p(path):
    """Touchstone 1.x, 2 porty: (f [Hz], S21 zespolone). Formaty RI, MA, DB."""
    unit, fmt = 1e9, "MA"            # domyślne wartości standardu Touchstone
    nums = []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("!", 1)[0].strip()
        if not line:
            continue
        if line.startswith("#"):
            opts = line[1:].upper().split()
            for o in opts:
                if o in UNITS:
                    unit = UNITS[o]
                elif o in ("RI", "MA", "DB"):
                    fmt = o
            continue
        nums.extend(float(t) for t in line.split())
    if len(nums) % 9:
        raise ValueError(f"{path}: to nie wygląda na plik 2-portowy .s2p "
                         f"({len(nums)} liczb, oczekiwano wielokrotności 9)")
    d = np.array(nums).reshape(-1, 9)
    f = d[:, 0] * unit
    a, b = d[:, 3], d[:, 4]          # kolejność: S11, S21, S12, S22
    if fmt == "RI":
        s21 = a + 1j * b
    elif fmt == "MA":
        s21 = a * np.exp(1j * np.radians(b))
    else:
        s21 = 10 ** (a / 20) * np.exp(1j * np.radians(b))
    return f, s21


def on_grid(f_src, s_src, f):
    """Przeniesienie S21 na siatkę f (gdy pomiary mają różne punkty)."""
    if len(f_src) == len(f) and np.allclose(f_src, f):
        return s_src
    return np.interp(f, f_src, s_src.real) + 1j * np.interp(f, f_src, s_src.imag)


def smooth(x, n):
    if n <= 1:
        return x
    k = np.ones(n) / n
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), mode="edge"), k, mode="valid")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ch1", help="S21 do wyjścia CH1 Zmod AWG (filtr)")
    ap.add_argument("ch2", help="S21 do wyjścia CH2 Zmod AWG (bez filtru)")
    ap.add_argument("--wariant", type=int, default=2, help="wgrany wariant (domyślnie 2)")
    ap.add_argument("--tlo", help="S21 z portem 2 bez kabla (tło szumu NanoVNA)")
    ap.add_argument("--fmax", type=float, default=19.5e6,
                    help="górna granica w Hz (powyżej fs/2 = 20 MHz pomiar nie ma sensu)")
    ap.add_argument("--wygladzanie", type=int, default=5,
                    help="liczba punktów uśredniania opóźnienia grupowego")
    a = ap.parse_args()

    src = ROOT / "hw" / "src" / f"fir_v{a.wariant}.cpp"
    coef = "q11" if toolchain.is_q11(src) else "q15"
    q, _, frac = coefficients()[coef]
    h = np.asarray(q, float) / 2 ** frac
    fs = spec.FS_HZ

    f1, s1 = read_s2p(a.ch1)
    f2, s2 = read_s2p(a.ch2)
    keep = (f1 > 0) & (f1 <= a.fmax)
    f = f1[keep]
    if f.size < 10:
        sys.exit("za mało punktów poniżej --fmax; przemiataj np. od 50 kHz do 19,5 MHz")
    H = s1[keep] / on_grid(f2, s2, f)
    _, Hm = signal.freqz(h, worN=f, fs=fs)
    meas_db = 20 * np.log10(np.abs(H))
    model_db = 20 * np.log10(np.maximum(np.abs(Hm), 1e-12))

    # Różnica wzmocnień dwóch kanałów AWG: średnia w 0,1–1 MHz wobec modelu.
    ref = (f >= 0.1e6) & (f <= 1e6)
    if not ref.any():
        ref = f <= 1e6
    offset = float(np.mean(meas_db[ref] - model_db[ref]))
    meas_n = meas_db - offset

    # Opóźnienie grupowe z fazy ilorazu
    phase = np.unwrap(np.angle(H))
    tau = -np.gradient(phase, 2 * np.pi * f)
    tau_s = smooth(tau, a.wygladzanie)
    tau_model = (len(h) - 1) / 2 / fs

    floor_db = None
    if a.tlo:
        ft, st = read_s2p(a.tlo)
        floor_db = (20 * np.log10(np.maximum(np.abs(on_grid(ft, st, f)), 1e-12))
                    - 20 * np.log10(np.abs(on_grid(f2, s2, f))) - offset)

    pas = (f <= spec.PASSBAND_EDGE_HZ) & (f >= 0.1e6)
    stop = f >= spec.STOPBAND_EDGE_HZ
    out = FIG.parent / "vna_pomiar.csv"
    with open(out, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(["f_mhz", "h_db_pomiar", "h_db_model", "opoznienie_ns", "tlo_db"])
        for i in range(f.size):
            w.writerow([f"{f[i] / 1e6:.4f}", f"{meas_n[i]:.3f}", f"{model_db[i]:.3f}",
                        f"{tau_s[i] * 1e9:.1f}",
                        "" if floor_db is None else f"{floor_db[i]:.2f}"])

    print(f"wariant v{a.wariant}, współczynniki {coef}, {f.size} punktów "
          f"od {f[0] / 1e6:.3f} do {f[-1] / 1e6:.3f} MHz")
    print(f"różnica kanałów AWG (CH1 - CH2 wobec modelu w 0,1-1 MHz): {offset:+.2f} dB "
          "(odjęta na wykresie)")
    if pas.any():
        dev = np.abs(meas_n[pas] - model_db[pas]).max()
        rip = meas_n[pas].max() - meas_n[pas].min()
        print(f"pasmo 0,1-2 MHz: zafalowania {rip:.3f} dB (model "
              f"{model_db[pas].max() - model_db[pas].min():.3f} dB, wymaganie "
              f"<= {spec.PASSBAND_RIPPLE_DB} dB), największa odchyłka od modelu {dev:.3f} dB")
        tp = tau_s[pas] * 1e9
        print(f"opóźnienie grupowe w paśmie: {tp.mean():.1f} ns ± {tp.std():.1f} ns "
              f"(model {tau_model * 1e9:.1f} ns = {(len(h) - 1) / 2} próbki)")
    if stop.any():
        att = -meas_n[stop].max()
        fa = f[stop][np.argmax(meas_n[stop])] / 1e6
        print(f"tłumienie od 7 MHz: najmniej {att:.1f} dB przy {fa:.2f} MHz "
              f"(model {-model_db[stop].max():.1f} dB, wymaganie >= "
              f"{spec.STOPBAND_ATT_DB} dB)")
        if floor_db is not None:
            close = stop & (meas_n - floor_db < 6)
            if close.any():
                print(f"uwaga: {close.sum()} punktów pasma zaporowego jest mniej niż 6 dB "
                      "nad tłem szumu: tam pomiar pokazuje szum, nie filtr")
    print(f"zapisano {out.relative_to(ROOT)}")

    plt.rcParams.update({
        "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
        "axes.edgecolor": INK2, "axes.labelcolor": INK2, "text.color": INK,
        "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
        "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "legend.frameon": False, "lines.linewidth": 1.6, "figure.dpi": 150,
    })
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(8, 6.4), height_ratios=[2.2, 1],
                                  constrained_layout=True)
    ax.plot(f / 1e6, model_db, color=INK2, lw=1.2, label=f"model ({coef})")
    ax.plot(f / 1e6, meas_n, color=C1, label="NanoVNA: S21(CH1) / S21(CH2)")
    if floor_db is not None:
        ax.plot(f / 1e6, floor_db, color=INK2, ls=":", lw=1, label="tło szumu NanoVNA")
    ax.hlines(-spec.STOPBAND_ATT_DB, spec.STOPBAND_EDGE_HZ / 1e6, f[-1] / 1e6,
              colors="#c0392b", linestyles="--", lw=1.2, label="maska: -50 dB od 7 MHz")
    lo = min(-90.0, float(np.nanmin(meas_n)) - 5)
    ax.set_ylim(lo, 5)
    ax.set_xlim(0, f[-1] / 1e6)
    ax.set_ylabel("|H| [dB]")
    att_txt = f"{-meas_n[stop].max():.0f} dB" if stop.any() else "—"
    noisy = floor_db is not None and stop.any() and bool(
        (meas_n[stop] - floor_db[stop] < 6).any())
    ax.set_title(f"Na płytce filtr tłumi od 7 MHz co najmniej {att_txt} (v{a.wariant})"
                 + ("; niżej mierzy już szum NanoVNA" if noisy else ""))
    ax.legend(loc="upper right", fontsize=9)
    ps = f <= 5e6
    ax2.plot(f[ps] / 1e6, tau_s[ps] * 1e9, color=C3, label="pomiar")
    ax2.axhline(tau_model * 1e9, color=INK2, ls="--", lw=1,
                label=f"model: {tau_model * 1e9:.1f} ns")
    ax2.set_xlim(0, 5)
    ax2.set_ylim(tau_model * 1e9 - 100, tau_model * 1e9 + 100)
    ax2.set_title("Opóźnienie grupowe stałe w paśmie: faza liniowa", fontsize=10.5)
    ax2.set_xlabel("częstotliwość [MHz]")
    ax2.set_ylabel("opóźnienie [ns]")
    ax2.legend(loc="upper right", fontsize=9)
    FIG.mkdir(parents=True, exist_ok=True)
    png = FIG / "charakterystyka_vna.png"
    fig.savefig(png)
    print(f"zapisano {png.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
