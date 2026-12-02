"""Implementacje filtra jako parametr testu (L03: „ten sam test na każdym piętrze”).

Każda implementacja to funkcja: lista próbek Q1.13 -> lista wyników Q1.13,
zaczynająca od stanu po resecie. Piętra:
  * model bitowy w Pythonie (wzorzec),
  * symulacja C kodu HLS wariantu v0..v4 (g++ z nagłówkami ap_int),
  * kosymulacji RTL tu nie ma — uruchamia ją Vitis tym samym testbenchem
    i tymi samymi danymi (make hls), porównując bit w bit z tym samym wzorcem.
"""
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from model import toolchain
from model.design import coefficients
from model.fir_model import fir_bit

ROOT = Path(__file__).resolve().parents[1]
CSIM_DIR = toolchain.CSIM_DIR



def variant_coefs():
    """wariant -> format współczynników, odczytany z #include w źródle."""
    out = {}
    for src in sorted((ROOT / "hw" / "src").glob("fir_v*.cpp")):
        m = re.search(r'#include "coeffs_(q\d+)\.h"', src.read_text(encoding="utf-8"))
        out[int(src.stem[5:])] = m.group(1)
    return out


@dataclass(frozen=True)
class Impl:
    name: str
    coef: str            # "q15" albo "q11"
    run: object          # callable(list[int]) -> list[int]

    def __repr__(self):
        return self.name


def _model(coef):
    q, _, frac = coefficients()[coef]
    return lambda x: fir_bit(x, q, frac)


def build_csim():
    """Kompiluje testbenche wszystkich wariantów (g++, Linux i Windows)."""
    toolchain.build_csim()


def _csim(variant):
    exe = toolchain.csim_exe(variant)

    def run(x):
        with tempfile.TemporaryDirectory() as d:
            fin, fout = Path(d) / "in.txt", Path(d) / "out.txt"
            fin.write_text("".join(f"{v}\n" for v in x))
            r = subprocess.run([str(exe), str(fin), str(fout)])
            if r.returncode != 0:
                raise RuntimeError(f"tb_v{variant}: kod wyjścia {r.returncode} "
                                   "(3 = błąd pakowania słowa wyjściowego)")
            return [int(s) for s in fout.read_text().split()]
    return run


def implementations():
    impls = [Impl("model_bitowy_q15", "q15", _model("q15")),
             Impl("model_bitowy_q11", "q11", _model("q11"))]
    impls += [Impl(f"csim_v{v}", c, _csim(v)) for v, c in variant_coefs().items()]
    return impls
