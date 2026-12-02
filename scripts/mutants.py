"""Testy mutacyjne: czy testbench wykrywa celowo wprowadzone błędy?

Test, który przeszedł, jest dowodem tylko na tyle, na ile umie nie przejść.
Każdy mutant to jedna zmiana w kodzie HLS; testbench (tryb samosprawdzający,
ten sam co w Vitis) musi go odrzucić. Zapisujemy też, które wektory wykryły
błąd — to pokazuje, po co są wektory brzegowe obok losowych.

Wynik: results/mutanty.md
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "hw" / "tb" / "data"
sys.path.insert(0, str(ROOT))
from model import toolchain  # noqa: E402

# (opis, wariant, plik, stary tekst, nowy tekst, oczekiwanie)
MUTANTS = [
    ("obcięcie zamiast zaokrąglenia", 2, "fir.h",
     "    r += ap_int<AW + 1>(1) << (F - 1);\n", "", "wykryty"),
    ("remis zaokrąglany w dół", 2, "fir.h",
     "    r += ap_int<AW + 1>(1) << (F - 1);\n",
     "    r += (ap_int<AW + 1>(1) << (F - 1)) - 1;\n", "wykryty"),
    ("brak nasycenia (zawinięcie)", 2, "fir.h",
     "    if (t > hi) return sample_t(hi);\n    if (t < lo) return sample_t(lo);\n",
     "", "wykryty"),
    ("akumulator 29 bitów (o 1 za wąski wobec najgorszego przypadku)", 2, "fir_v2.cpp",
     "constexpr int ACC_W = XW + COEF_W + LOG2K;", "constexpr int ACC_W = 29;",
     "wykryty"),
    ("akumulator 30 bitów (ciasna granica z rachunku)", 2, "fir_v2.cpp",
     "constexpr int ACC_W = XW + COEF_W + LOG2K;", "constexpr int ACC_W = 30;",
     "przeżywa (30 bitów wystarcza)"),
    ("współczynniki przesunięte o jeden", 0, "fir_v0.cpp",
     "acc += shift_reg[k] * H[k];", "acc += shift_reg[k] * H[(k + 1) % K];",
     "wykryty"),
    ("symetria: pominięta środkowa para", 1, "fir_v1.cpp",
     "for (int k = 0; k < K / 2; k++) {", "for (int k = 0; k < K / 2 - 1; k++) {",
     "wykryty"),
    ("symetria: zła para próbek", 2, "fir_v2.cpp",
     "pre_t(shift_reg[K - 1 - k])", "pre_t(shift_reg[(K - 2 - k + K) % K])",
     "wykryty"),
    ("stan filtra nie jest static (reset co próbkę)", 2, "fir_v2.cpp",
     "    static sample_t shift_reg[K];", "    sample_t shift_reg[K] = {};",
     "wykryty"),
    ("CH1 z bitów [29:16] zamiast [31:18]", 2, "fir.h",
     "x.range(XW - 1, 0) = w.range(31, 32 - XW);",
     "x.range(XW - 1, 0) = w.range(29, 30 - XW);", "wykryty"),
    ("brak pętli zwrotnej CH2", 2, "fir.h",
     "    w.range(15, 0) = in_word.range(31, 16);     // pętla zwrotna wejścia CH1\n",
     "", "wykryty"),
    ("v3 ze współczynnikami Q1.15 przy wzorcu Q1.11", 3, "fir_v3.cpp",
     '#include "coeffs_q11.h"', '#include "coeffs_q15.h"', "wykryty"),
]


def run_mutant(desc, variant, fname, old, new):
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "src"
        shutil.copytree(ROOT / "hw" / "src", src)
        p = src / fname
        text = p.read_text(encoding="utf-8")
        assert text.count(old) == 1, f"mutant '{desc}': wzorzec nie występuje dokładnie raz"
        p.write_text(text.replace(old, new), encoding="utf-8")
        # wzorzec z oryginalnego źródła (mutant nie może zmienić oczekiwań):
        # flagi (-DCOEF_Q11) bierzemy z oryginału, nagłówki z kopii z mutantem
        orig = ROOT / "hw" / "src" / f"fir_v{variant}.cpp"
        exe = Path(d) / ("tb" + toolchain.EXE)
        cmd = [toolchain.find_gxx(), *toolchain.flags(orig, inc_src=src),
               str(toolchain.TB), str(src / f"fir_v{variant}.cpp"), "-o", str(exe)]
        subprocess.run(cmd, check=True)
        r = subprocess.run([str(exe)], cwd=DATA, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        caught = [m.group(1) for m in
                  re.finditer(r"^\s+(\S+)\s+\d+ próbek\s+BŁĄD", r.stdout, re.M)]
        pack = re.search(r"błędy pakowania słowa: (\d+)", r.stdout)
        if pack and int(pack.group(1)) > 0:
            caught.append(f"pakowanie słowa ({pack.group(1)} słów)")
        return r.returncode != 0, caught


def main():
    rows, ok = [], True
    for desc, v, f, old, new, expect in MUTANTS:
        if not (ROOT / "hw" / "src" / f"fir_v{v}.cpp").exists():
            continue
        detected, caught = run_mutant(desc, v, f, old, new)
        as_expected = detected == (expect == "wykryty")
        ok &= as_expected
        status = "wykryty" if detected else "przeżył"
        shown = ", ".join(caught[:6]) + (f" (+{len(caught)-6})" if len(caught) > 6 else "")
        rows.append(f"| {desc} | v{v} | {status} | {expect} | {shown or '—'} |")
        print(f"{'OK ' if as_expected else 'NIE'} v{v} {status:8s} {desc}")
    out = ROOT / "results" / "mutanty.md"
    out.write_text(
        "# Testy mutacyjne testbenchu\n\n"
        "Wygenerowano: `make mutants` (scripts/mutants.py). Każdy wiersz to jedna "
        "celowa zmiana w kodzie HLS i wynik testbencha samosprawdzającego "
        "(tego samego, którego używa Vitis w csim i cosim).\n\n"
        "| mutant | wariant | wynik | oczekiwane | wektory, które wykryły błąd |\n"
        "|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    print(f"zapisano {out.relative_to(ROOT)}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
