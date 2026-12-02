"""Dowód bit w bit NA PŁYTCE: dane z ILA (Vivado) wobec modelu bitowego.

Słowo wyjściowe filtra niesie w bitach [15:0] własną próbkę wejściową
(pętla zwrotna CH2), więc wystarczy przechwycić sam strumień wyjściowy:
  x = słowo[15:2]  (próbka wejściowa, 14 bitów ze znakiem),
  y = słowo[31:18] (wynik filtra, 14 bitów ze znakiem).
Model bitowy liczony na przechwyconych x musi dać te same y, poczynając od
K-tej próbki (wcześniejsze zależą od próbek sprzed początku zapisu).

Użycie:
  python scripts/ila_compare.py ila.csv --coef q15   (v0-v2; q11 dla v3, v4)

Plik: Vivado Hardware Manager -> okno ILA -> Export ILA Data -> CSV.
Sonda: magistrala out_TDATA[31:0] bloku fir (i opcjonalnie out_TVALID).
Licencja BASIC nie ma System ILA: wtedy zwykłe ILA (IP „ila”) z dwiema
sondami: probe0 = out_TDATA[31:0], probe1 = out_TVALID. Gdy kolumny w CSV
nazywają się inaczej, podaj ich fragment: --dane probe0 --valid probe1.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import spec  # noqa: E402
from model.design import coefficients  # noqa: E402
from model.fir_model import fir_bit  # noqa: E402


def s14(v):
    v &= 0x3FFF
    return v - 0x4000 if v & 0x2000 else v


def _col(head, frag, defaults):
    """Indeks kolumny: z podanego fragmentu nazwy albo z listy domyślnych."""
    for want in ([frag] if frag else defaults):
        for i, h in enumerate(head):
            if want.lower() in h.lower():
                return i
    return None


def read_ila(path, dane=None, valid=None):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    head = [h.strip() for h in rows[0]]
    radix = {}
    body = rows[1:]
    if body and body[0] and body[0][0].strip().lower().startswith("radix"):
        for h, r in zip(head, body[0]):
            radix[h] = r.split("-")[-1].strip().upper()
        body = body[1:]
    col_d = _col(head, dane, ["out_TDATA", "[31:0]", "probe0"])
    if col_d is None:
        raise SystemExit("nie znalazłem kolumny ze słowem wyjściowym; kolumny w pliku: "
                         + ", ".join(head) + "\npodaj ją: --dane <fragment nazwy>")
    col_v = _col(head, valid, ["out_TVALID", "probe1"])
    if col_v == col_d:
        col_v = None
    print(f"dane: {head[col_d]}" + (f", ważność: {head[col_v]}" if col_v is not None
                                     else ", bez kolumny ważności"))
    base = 16 if radix.get(head[col_d], "HEX") == "HEX" else 10
    words = []
    for r in body:
        if not r or len(r) <= col_d:
            continue
        if col_v is not None and int(r[col_v], 16 if radix.get(head[col_v], "HEX") == "HEX" else 10) == 0:
            continue
        words.append(int(r[col_d], base))
    return words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--coef", default="q15", choices=list(coefficients()))
    ap.add_argument("--dane", help="fragment nazwy kolumny ze słowem out_TDATA[31:0]")
    ap.add_argument("--valid", help="fragment nazwy kolumny out_TVALID")
    a = ap.parse_args()
    words = read_ila(a.csv, a.dane, a.valid)
    if len(words) <= spec.K:
        print(f"za mało próbek z ważnym wyjściem: {len(words)}")
        return 1
    x = [s14(w >> 2) for w in words]
    y = [s14(w >> 18) for w in words]
    q, _, frac = coefficients()[a.coef]
    ref = fir_bit(x, q, frac)
    n = len(words) - (spec.K - 1)
    bad = [i for i in range(spec.K - 1, len(words)) if y[i] != ref[i]]
    calib = sum(1 for w in words if (w >> 16) & 0x3)
    print(f"próbki: {len(words)}, porównane: {n} (od {spec.K}. próbki), "
          f"różnice: {len(bad)}, słowa z niezerowymi bitami [17:16]: {calib}")
    for i in bad[:10]:
        print(f"  [{i}] układ {y[i]}, model {ref[i]}")
    ok = not bad and calib == 0
    print(("PASS" if ok else "FAIL") + f": płytka wobec modelu bitowego ({a.coef}), "
          f"{n} próbek")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
