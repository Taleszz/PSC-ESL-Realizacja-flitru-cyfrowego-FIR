"""Liczby do raportu z pomiaru na płytce (results/plytka_picoscope.csv).

Wejście: tabela z scripts/picoscope_wideo.py (przedziały 0,25 MHz, |H| = A − B).
Wyjście: results/plytka_picoscope.md (i wydruk) — każda liczba z raportu
o płytce pochodzi stąd.

* pasmo przepustowe (≤ 2 MHz) i zbocze (2–4,75 MHz): odchyłka pomiaru od modelu,
* częstotliwości −3 dB i −6 dB (interpolacja liniowa między przedziałami),
* tło powyżej 5 MHz (mediana 5–6,25 MHz) i sprawdzenie, czy tło tłumaczy
  odchyłki na końcu zbocza: suma mocy modelu i tła wobec pomiaru.
"""
import csv
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "plytka_picoscope.csv"
OUT = ROOT / "results" / "plytka_picoscope.md"


def pl(x, nd=2):
    return f"{x:.{nd}f}".replace(".", ",").replace("-", "−")


def crossing(f, h, level):
    """Pierwsze przejście h(f) przez level (h maleje), interpolacja liniowa."""
    for i in range(1, len(f)):
        if h[i - 1] > level >= h[i]:
            return f[i - 1] + (f[i] - f[i - 1]) * (h[i - 1] - level) / (h[i - 1] - h[i])
    return float("nan")


def main():
    with open(SRC, encoding="utf-8") as fh:
        r = list(csv.DictReader(fh))
    f = np.array([float(x["f_mhz"]) for x in r])
    hm = np.array([float(x["h_db_pomiar"]) for x in r])
    ho = np.array([float(x["h_db_model"]) for x in r])
    b = np.array([float(x["b_wejscie_dbu"]) for x in r])
    d = hm - ho

    pas = f <= 2.0
    zb = (f > 2.0) & (f < 4.75)
    tlo_m = (f > 5.0) & (f < 6.25)
    zap = f >= 7.0
    tlo = float(np.median(hm[tlo_m]))
    koniec = (f > 4.25) & (f < 5.0)
    suma = 10 * np.log10(10 ** (ho / 10) + 10 ** (tlo / 10))

    lines = [
        "# Pomiar na płytce: liczby do raportu",
        "",
        f"Źródło: `{SRC.relative_to(ROOT).as_posix()}` (PicoScope 5204, tryb widma, "
        "przemiatanie 1 Hz – 15 MHz, odczyt z klatek nagrania; wariant v2, Q1.15).",
        "",
        "| wielkość | płytka | model | uwagi |",
        "|---|---|---|---|",
        f"| \\|H\\| w paśmie 0,75–2 MHz | {pl(hm[pas].min())} … {pl(hm[pas].max())} dB | "
        f"{pl(ho[pas].min())} … {pl(ho[pas].max())} dB | 1 piksel = 0,11 dB |",
        f"| największa odchyłka od modelu, 0,75–2 MHz | {pl(np.abs(d[pas]).max())} dB | — | |",
        f"| największa odchyłka od modelu, 2–4,75 MHz | {pl(np.abs(d[zb]).max())} dB | — | "
        f"średnio {pl(d[zb].mean())} dB |",
        f"| częstotliwość −3 dB | {pl(crossing(f, hm, -3.0))} MHz | "
        f"{pl(crossing(f, ho, -3.0))} MHz | interpolacja między przedziałami 0,25 MHz |",
        f"| częstotliwość −6 dB | {pl(crossing(f, hm, -6.0))} MHz | "
        f"{pl(crossing(f, ho, -6.0))} MHz | jw. |",
        f"| tło powyżej 5 MHz (mediana 5–6,25 MHz) | {pl(tlo, 1)} dB | — | "
        "przenik, nie filtr |",
        f"| \\|H\\| od 7 MHz | {pl(hm[zap][0], 1)} dB przy {pl(f[zap][0], 1)} MHz, "
        f"{pl(hm[zap][-1], 1)} dB przy {pl(f[zap][-1], 1)} MHz (mediana {pl(np.median(hm[zap]), 1)}) | "
        f"≤ {pl(ho[zap].max(), 1)} dB | rośnie z częstotliwością: przenik, nie filtr |",
        f"| wejście B (CH2) | {pl(b[0], 1)} dBu przy {pl(f[0], 1)} MHz, {pl(b[-1], 1)} dBu "
        f"przy {pl(f[-1], 1)} MHz | — | spada z częstotliwością; iloraz A/B to znosi |",
        "",
        "Koniec zbocza: model, model z tłem (suma mocy) i pomiar [dB]:",
        "",
        "| f [MHz] | model | model ⊕ tło | płytka |",
        "|---|---|---|---|",
    ]
    for fi, o, s, m in zip(f[koniec], ho[koniec], suma[koniec], hm[koniec]):
        lines.append(f"| {pl(fi, 3)} | {pl(o)} | {pl(s)} | {pl(m)} |")
    text = "\n".join(lines) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
