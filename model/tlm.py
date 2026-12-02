"""Prototyp wirtualny: model kosztu hosta, transferów i akceleratora (jak FilterTLM, L07).

Zadanie modelu: PRZED syntezą przewidzieć takty na próbkę i przepustowość
każdego wariantu, a potem porównać to z raportem HLS (make table).

Dwa scenariusze:
  A. Płytka: strumień z Zmod Scope, 1 słowo na takt przy 40 MHz, bez hosta.
     Układ musi przyjąć każdą próbkę, inaczej FIFO kontrolera się przepełni.
  B. Host z blokami N próbek przez DMA (1 słowo na takt w każdą stronę),
     transfer i obliczenia po kolei albo z nakładaniem (podwójny bufor).
     Pytanie z karty A2: czy wąskim gardłem jest transfer, czy obliczenia?

Uruchomienie: python -m model.tlm  ->  results/predictions.csv, results/tlm.md
"""
import csv
import heapq
from dataclasses import dataclass
from pathlib import Path

from model import spec

ROOT = Path(__file__).resolve().parents[1]

# Narzut na próbkę w wariantach bez potoku funkcji (przewidywanie z L05):
# odczyt strumienia 1, przesunięcie rejestru 1, głębokość potoku pętli MAC
# (odczyt + mnożenie + dodawanie) ok. 4, zaokrąglenie i nasycenie 1, zapis 1.
OVERHEAD = 8
TREE_LATENCY = 4  # potok funkcji: odczyt, sumator wstępny, mnożenie, wyjście


@dataclass
class Variant:
    v: int
    change: str
    macs: int          # jednostki MAC pracujące równolegle
    trips: int         # mnożenia na próbkę (K albo K/2 przy symetrii)
    pipelined: bool    # potok całej funkcji (II = 1)
    dsp: int           # przewidywana liczba DSP
    note: str = ""

    @property
    def ii(self):
        """Takty na próbkę (odstęp inicjacji funkcji)."""
        return 1 if self.pipelined else self.trips // self.macs + OVERHEAD

    @property
    def latency(self):
        if self.pipelined:
            return TREE_LATENCY + (self.trips - 1).bit_length()   # + drzewo log2
        return self.ii - 1


K = spec.K
VARIANTS = [
    Variant(0, "1 MAC, potok po współczynnikach (odniesienie)", 1, K, False, 1),
    Variant(1, "symetria: K/2 mnożeń", 1, K // 2, False, 1,
            "sumator przed mnożarką w DSP48E1"),
    Variant(2, "potok funkcji II = 1", K // 2, K // 2, True, K // 2),
    Variant(3, "współczynniki Q1.11 zamiast Q1.15", K // 2, K // 2, True, K // 2,
            "15x12 bitów nadal mieści się w DSP48E1 25x18 -> DSP bez zmian, "
            "mniej FF/LUT w sumatorach"),
    Variant(4, "mnożenia w logice (BIND_OP fabric)", K // 2, K // 2, True, 0,
            "ok. +1000-2000 LUT wobec v3"),
]


# --------------------------------------------------------------- scenariusz A
def board_stream(var, f_clk=spec.F_CLK_BOARD_HZ, fs=spec.FS_HZ):
    """Przepustowość przy strumieniu z ADC (1 słowo/takt, bez hosta)."""
    sps = f_clk / max(var.ii, 1)
    return {"sps": sps, "ok": sps >= spec.REQ_THROUGHPUT_SPS,
            "lost": max(0.0, 1 - sps / fs)}


# --------------------------------------------------------------- scenariusz B
def host_blocks(var, n=1024, blocks=64, overlap=False):
    """Model transakcyjny: DMA wejście -> akcelerator -> DMA wyjście.

    Każdy etap to zasób zajęty przez czas transakcji. Bez nakładania blok
    przechodzi przez wszystkie etapy, zanim ruszy następny; z nakładaniem
    (podwójne bufory) etapy pracują na różnych blokach naraz.
    Zwraca: takty na próbkę i udział czasu każdego etapu.
    """
    t = {"dma_in": n, "acc": n * var.ii + var.latency, "dma_out": n}
    stages = ["dma_in", "acc", "dma_out"]
    free = {s: 0 for s in stages}              # chwila zwolnienia zasobu
    done_prev = 0
    events = []                                # (koniec, blok, etap)
    for b in range(blocks):
        ready = 0 if overlap else done_prev
        for s in stages:
            start = max(ready, free[s])
            end = start + t[s]
            free[s] = end
            heapq.heappush(events, (end, b, s))
            ready = end
        done_prev = ready
    total = max(free.values())
    busy = {s: blocks * t[s] / total for s in stages}
    t_xfer = max(t["dma_in"], t["dma_out"])
    if t["acc"] > 1.05 * t_xfer:
        bottleneck = "obliczenia"
    elif t_xfer > 1.05 * t["acc"]:
        bottleneck = "transfer"
    else:
        bottleneck = "remis: transfer = obliczenia (1 słowo/takt)"
    return {"cyc_per_sample": total / (blocks * n), "busy": busy,
            "bottleneck": bottleneck, "t": t}


def main():
    rows, md = [], []
    md.append("# Prototyp wirtualny — przewidywania przed syntezą\n")
    md.append(f"Model: `model/tlm.py`. Narzut wariantów bez potoku funkcji: "
              f"{OVERHEAD} taktów; K = {K}.\n")
    md.append("## A. Strumień z Zmod Scope (40 MHz, 1 słowo na takt)\n")
    md.append("| wariant | zmiana | takty/próbkę | opóźnienie [takty] | DSP | "
              "MS/s przy 40 MHz | wymaganie 40 MS/s | utracone próbki |")
    md.append("|---|---|---|---|---|---|---|---|")
    for var in VARIANTS:
        a = board_stream(var)
        a100 = board_stream(var, f_clk=spec.F_CLK_HLS_HZ)
        rows.append({"wariant": var.v, "zmiana": var.change, "ii_pred": var.ii,
                     "lat_pred": var.latency, "dsp_pred": var.dsp,
                     "msps40_pred": round(a["sps"] / 1e6, 3),
                     "msps100_pred": round(a100["sps"] / 1e6, 3),
                     "uwagi": var.note})
        md.append(f"| v{var.v} | {var.change} | {var.ii} | {var.latency} | {var.dsp} | "
                  f"{a['sps']/1e6:.2f} | {'tak' if a['ok'] else 'nie'} | "
                  f"{a['lost']*100:.0f} % |")

    md.append("\nW demo Digilent filtr dostaje co 40. próbkę (1 MS/s): w takim "
              "układzie zmieściłby się nawet v0 "
              f"({VARIANTS[0].ii} taktów, jeśli narzut nie przekroczy przewidywania), "
              "ale nie przy pełnych 40 MS/s.\n")

    md.append("## B. Host, bloki N = 1024 próbek przez DMA (1 słowo na takt)\n")
    md.append("| wariant | bez nakładania [takty/próbkę] | z nakładaniem [takty/próbkę] | "
              "wąskie gardło | udział akceleratora (bez nakładania) |")
    md.append("|---|---|---|---|---|")
    for var in VARIANTS:
        s = host_blocks(var, overlap=False)
        o = host_blocks(var, overlap=True)
        md.append(f"| v{var.v} | {s['cyc_per_sample']:.2f} | {o['cyc_per_sample']:.2f} | "
                  f"{o['bottleneck']} | {s['busy']['acc']*100:.0f} % |")
    md.append("\nWniosek: dla v0 i v1 o czasie decydują obliczenia; od v2 "
              "akcelerator liczy próbkę w takcie, więc przy transferze po kolei "
              "2 z 3 taktów to DMA, a z nakładaniem wąskim gardłem staje się "
              "magistrala (1 słowo na takt) — dalsze zrównoleglanie filtra "
              "nic nie da bez szerszego transferu.\n")

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    with open(out / "predictions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (out / "tlm.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
