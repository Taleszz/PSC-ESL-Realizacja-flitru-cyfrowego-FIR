"""Wykresy do raportu (§5.4): osie z jednostkami, tytuł = wniosek, punkty
tylko tam, gdzie mierzono, krzywa z modelu z punktami na niej.

Wejście: results/sweep.csv, results/predictions.csv, opcjonalnie
results/hls_measured.csv. Wyjście: results/figures/*.png
"""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy import signal  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import spec  # noqa: E402
from model.design import coefficients, design_float, quantize  # noqa: E402
from model.impls import implementations  # noqa: E402
from model.vectors import vectors  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "results" / "figures"

# Paleta kategoryczna (stała kolejność), tekst i siatka
C1, C2, C3 = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"

plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": INK2, "axes.labelcolor": INK2, "text.color": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
    "axes.spines.right": False, "font.size": 10, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left",
    "legend.frameon": False, "lines.linewidth": 1.6, "figure.dpi": 150,
})


def takty(n):
    """Odmiana: 1 takt, 2-4 takty, 5+ taktów (12-14 taktów)."""
    if n == 1:
        return "takt"
    return "takty" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "taktów"


def pl(v, nd=1):
    return f"{v:.{nd}f}".replace(".", ",")


def read_csv(name):
    p = ROOT / "results" / name
    if not p.exists():
        return []
    with open(p) as f:
        return list(csv.DictReader(f))


def response_db(q, frac):
    w, H = signal.freqz(np.asarray(q, float) / 2 ** frac, worN=4096, fs=spec.FS_HZ)
    return w / 1e6, 20 * np.log10(np.abs(H) + 1e-12)


def fig_response():
    sweep = read_csv("sweep.csv")
    c = coefficients()
    fig, ax = plt.subplots(figsize=(8, 4.6))
    # maska
    ax.fill_between([spec.STOPBAND_EDGE_HZ / 1e6, 20], -spec.STOPBAND_ATT_DB, 5,
                    color=INK2, alpha=0.08, lw=0)
    ax.hlines(-spec.STOPBAND_ATT_DB, spec.STOPBAND_EDGE_HZ / 1e6, 20, colors=INK2,
              linestyles="--", lw=1)
    ax.text(19.8, -spec.STOPBAND_ATT_DB + 1.5, "maska: ≥ 50 dB tłumienia od 7 MHz",
            ha="right", color=INK2, fontsize=9)
    for name, col, impl, lab in [("q15", C1, "csim_v2", "Q1.15 (v0–v2)"),
                                 ("q11", C2, "csim_v3", "Q1.11 (v3, v4)")]:
        q, _, frac = c[name]
        f, hdb = response_db(q, frac)
        ax.plot(f, hdb, color=col, label=f"{lab}: model")
        pts = [(float(r["f_mhz"]), float(r["gain_db"])) for r in sweep if r["impl"] == impl]
        if pts:
            ax.plot(*zip(*pts), "o", ms=4.5, color=col, mec=SURF, mew=1,
                    label=f"{lab}: zmierzone na C-sim {impl[-2:]}")
    # pomiar na płytce: stosunek AWG CH1 (wyjście) do CH2 (pętla zwrotna wejścia)
    board = []
    p = ROOT / "results" / "plytka_pomiary.csv"
    if p.exists():
        with open(p) as fh:
            for r in csv.DictReader(fh):
                if r.get("vpp_wyjscie_ch1") and r.get("vpp_wejscie_ch2"):
                    board.append((float(r["f_mhz"]), 20 * np.log10(
                        float(r["vpp_wyjscie_ch1"]) / float(r["vpp_wejscie_ch2"]))))
    if board:
        ax.plot(*zip(*board), "s", ms=6, color=C3, mec=SURF, mew=1,
                label="zmierzone na płytce (AWG CH1 / CH2)")
    ax.set_xlim(0, 20)
    ax.set_ylim(-90, 5)
    ax.set_xlabel("częstotliwość [MHz]  (fs = 40 MS/s)")
    ax.set_ylabel("wzmocnienie [dB]")
    ax.set_title("Oba formaty współczynników trzymają maskę; Q1.11 z zapasem 1,7 dB")
    ax.legend(loc="lower left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG / "charakterystyka.png")
    plt.close(fig)


def fig_coef_width():
    h = design_float()
    bits = list(range(8, 17))
    att = []
    for b in bits:
        q = quantize(h, b, b - 1)
        f, hdb = response_db(q, b - 1)
        att.append(-hdb[f >= spec.STOPBAND_EDGE_HZ / 1e6].max())
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.axhline(spec.STOPBAND_ATT_DB, color=INK2, ls="--", lw=1)
    ax.text(8.1, spec.STOPBAND_ATT_DB + 1, "wymaganie 50 dB", color=INK2, fontsize=9)
    ok = [a >= spec.STOPBAND_ATT_DB for a in att]
    ax.plot([b for b, o in zip(bits, ok) if o], [a for a, o in zip(att, ok) if o], "o",
            ms=7, color=C1, mec=SURF, mew=1)
    ax.plot([b for b, o in zip(bits, ok) if not o], [a for a, o in zip(att, ok) if not o],
            "o", ms=7, mfc=SURF, mec=C1, mew=1.6)
    for b, a in zip(bits, att):
        if b in (11, 12, 16):
            ax.annotate(f"Q1.{b-1}: {pl(a)} dB", (b, a), textcoords="offset points",
                        xytext=(0, 9 if b != 11 else -15), ha="center", fontsize=9,
                        color=INK)
    ax.set_xticks(bits)
    ax.set_xlabel("szerokość współczynników [bity], format Q1.(b−1)")
    ax.set_ylabel("tłumienie od 7 MHz [dB]")
    ax.set_ylim(20, 65)
    ax.set_title("12 bitów to najmniej, przy którym współczynniki trzymają 50 dB")
    fig.tight_layout()
    fig.savefig(FIG / "szerokosc_wspolczynnikow.png")
    plt.close(fig)


def fig_throughput():
    pred = read_csv("predictions.csv")
    meas = {int(r["wariant"]): r for r in read_csv("hls_measured.csv")}
    fig, ax = plt.subplots(figsize=(7, 4))
    xs = [int(r["wariant"]) for r in pred]
    ax.axhline(spec.REQ_THROUGHPUT_SPS / 1e6, color=INK2, ls="--", lw=1)
    ax.text(-0.35, spec.REQ_THROUGHPUT_SPS / 1e6 * 1.12, "wymaganie: 40 MS/s (ADC)",
            color=INK2, fontsize=9)
    ax.plot(xs, [float(r["msps40_pred"]) for r in pred], "o", ms=8, color=C1,
            mec=SURF, mew=1, label="przewidywanie (prototyp wirtualny)")
    mx = [(v, spec.F_CLK_BOARD_HZ / 1e6 / float(m["csynth_ii"]))
          for v, m in meas.items() if m.get("csynth_ii")]
    if mx:
        ax.plot(*zip(*mx), "D", ms=7, color=C2, mec=SURF, mew=1,
                label="raport syntezy HLS (II)")
    for r in pred:
        ii = int(r["ii_pred"])
        m_ii = meas.get(int(r["wariant"]), {}).get("csynth_ii")
        lab = f"{ii} {takty(ii)}/próbkę"
        if m_ii and int(float(m_ii)) != ii:
            lab = f"{int(float(m_ii))} {takty(int(float(m_ii)))}/próbkę\n(przewidziano {ii})"
        ax.annotate(lab,
                    (int(r["wariant"]), float(r["msps40_pred"])),
                    textcoords="offset points", xytext=(0, -16 if ii == 1 else 9),
                    ha="center", fontsize=8.5, color=INK2)
    ax.set_yscale("log")
    ax.set_ylim(0.5, 100)
    ax.set_xticks(xs, [f"v{v}" for v in xs])
    ax.set_xlim(-0.5, max(xs) + 0.6)
    ax.set_xlabel("wariant")
    ax.set_ylabel("przepustowość przy 40 MHz [MS/s] (skala log.)")
    ax.set_title("Tylko warianty z II = 1 nadążają za ADC 40 MS/s")
    ax.legend(loc="lower right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG / "przepustowosc.png")
    plt.close(fig)


def fig_signal():
    impl = {i.name: i for i in implementations()}["csim_v2"]
    x = vectors()["sinus_1MHz_plus_10MHz"]
    y = impl.run(x)
    n0, n1 = 60, 180
    t = np.arange(n0, n1) / spec.FS_HZ * 1e6
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.plot(t, np.asarray(x[n0:n1]) / 2 ** 13, color=C1, lw=1.2,
            label="wejście: 1 MHz + 10 MHz")
    ax.plot(t, np.asarray(y[n0:n1]) / 2 ** 13, color=C2, lw=2,
            label="wyjście C-sim v2")
    ax.set_xlabel("czas [µs]")
    ax.set_ylabel("amplituda [pełna skala, Q1.13]")
    ax.set_ylim(-1.05, 1.4)
    ax.set_title("Zakłócenie 10 MHz znika; 1 MHz przechodzi, opóźnione o 15,5 próbki")
    ax.legend(loc="upper right", fontsize=8.5, ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "sygnal.png")
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    fig_response()
    fig_coef_width()
    fig_throughput()
    fig_signal()
    print("zapisano:", ", ".join(p.name for p in sorted(FIG.glob("*.png"))))


if __name__ == "__main__":
    main()
