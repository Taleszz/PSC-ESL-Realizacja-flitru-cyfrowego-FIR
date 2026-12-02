"""Wektory testowe i pliki danych dla testbenchu C++.

Rodzaje wektorów (L03, lista kontrolna §4.2):
  * policzony ręcznie: skok 0,5 (4096) — wartości wpisane w teście z kartki,
  * brzegowe: impulsy, skoki do maksimum i minimum (nasycenie w przeregulowaniu),
    najgorszy przypadek akumulatora, Nyquist, zera, długi ciąg, drobne wartości,
  * losowe z ziarnem: w zakresie bez nasycenia (porównanie z float)
    i w pełnym zakresie (porównanie bit w bit z modelem bitowym),
  * sinusy w paśmie przepustowym i zaporowym.

Pliki dla testbenchu (hw/tb/data/):
  stimulus.dat   — słowa 32-bitowe AXI4-Stream (hex), jak z Zmod Scope:
                   CH1 = [31:16] (próbka 14-bitowa w [31:18] + 2 bity kalibracji),
                   CH2 = [15:0] (losowe, układ ma je zignorować);
                   każdy wektor poprzedza K-1 zer, po których stan filtra jest
                   taki sam jak po resecie,
  index.dat      — nazwa, przesunięcie i długość każdego wektora,
  golden_<f>.dat — oczekiwane wyjście (Q1.13) z modelu bitowego dla formatu <f>.

Uruchomienie:  python -m model.vectors
"""
import math
import random
from pathlib import Path

from model import spec
from model.design import coefficients
from model.fir_model import fir_bit

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "hw" / "tb" / "data"

HAND_STEP = 4096  # 0,5 w Q1.13


def _sine(f_hz, amp, n):
    return [round(amp * spec.X_MAX * math.sin(2 * math.pi * f_hz * i / spec.FS_HZ))
            for i in range(n)]


def random_bound():
    """Największa amplituda, przy której wynik float mieści się w formacie.

    |y| <= A * sum|h| <= X_MAX  =>  A = floor(X_MAX / max sum|h|)
    """
    worst = max(sum(abs(int(c)) for c in q) / 2 ** f
                for q, _, f in coefficients().values())
    return math.floor(spec.X_MAX / worst)


def vectors():
    """Uporządkowany słownik: nazwa -> lista próbek Q1.13 (int)."""
    q15 = coefficients()["q15"][0]
    sign = [spec.X_MAX if c >= 0 else spec.X_MIN for c in q15]
    # x[n-k] = znak(h[k]) * max w chwili n = K-1  =>  x[j] = znak(h[K-1-j]) * max
    worst_pos = list(reversed(sign))
    worst_neg = [spec.X_MIN if v == spec.X_MAX else spec.X_MAX for v in worst_pos]

    rng = random.Random(spec.SEED)
    a = random_bound()
    v = {
        "reczny_skok_0.5": [HAND_STEP] * 40,
        "impuls_max": [spec.X_MAX] + [0] * 40,
        "impuls_min": [spec.X_MIN] + [0] * 40,
        "skok_max": [spec.X_MAX] * 64,
        "skok_min": [spec.X_MIN] * 64,
        "najgorszy_dodatni": worst_pos + [0] * 8,
        "najgorszy_ujemny": worst_neg + [0] * 8,
        "nyquist": [spec.X_MAX if i % 2 == 0 else -spec.X_MAX for i in range(64)],
        "zera": [0] * 100,
        "male_lsb": [rng.randint(-4, 4) for _ in range(500)],
        "dlugi_max": [spec.X_MAX] * 2000,
        "sinus_1MHz": _sine(1e6, 0.5, 400),
        "sinus_10MHz": _sine(10e6, 0.5, 400),
        "sinus_1MHz_plus_10MHz": [p + s for p, s in zip(_sine(1e6, 0.45, 800),
                                                         _sine(10e6, 0.45, 800))],
        "losowe_w_zakresie": [rng.randint(-a, a) for _ in range(spec.N_RANDOM)],
        "losowe_pelny_zakres": [rng.randint(spec.X_MIN, spec.X_MAX)
                                for _ in range(spec.N_RANDOM)],
    }
    return v


def stream():
    """Strumień jak w testbenchu: (x, słowo32, indeks wektorów)."""
    rng = random.Random(spec.SEED + 1)
    xs, words, index = [], [], []
    for name, vec in vectors().items():
        seq = [0] * (spec.K - 1) + vec
        index.append((name, len(xs) + spec.K - 1, len(vec)))
        for x in seq:
            ch1 = ((x & 0x3FFF) << 2) | rng.randint(0, 3)   # 2 bity kalibracji
            ch2 = rng.randint(0, 0xFFFF)
            xs.append(x)
            words.append((ch1 << 16) | ch2)
    return xs, words, index


def write_tb_data():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    xs, words, index = stream()
    (DATA_DIR / "stimulus.dat").write_text("".join(f"{w:08x}\n" for w in words))
    (DATA_DIR / "index.dat").write_text(
        "".join(f"{n} {o} {l}\n" for n, o, l in index))
    for name, (q, _, f) in coefficients().items():
        y = fir_bit(xs, q, f)
        (DATA_DIR / f"golden_{name}.dat").write_text("".join(f"{v}\n" for v in y))
    return len(xs), len(index)


if __name__ == "__main__":
    n, m = write_tb_data()
    print(f"zapisano {m} wektorów, {n} słów strumienia, ziarno {spec.SEED}, "
          f"amplituda losowych w zakresie: ±{random_bound()}")
