"""Kompilacja symulacji C (g++) niezależna od systemu: Linux i Windows.

Na Windows g++ pochodzi zwykle z MSYS2 (C:\\msys64\\ucrt64\\bin). Pliki
wykonywalne dostają rozszerzenie .exe i są linkowane statycznie, więc nie
potrzebują bibliotek DLL kompilatora w PATH.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "hw" / "src"
TB = ROOT / "hw" / "tb" / "tb_fir.cpp"
CSIM_DIR = ROOT / "build" / "csim"
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""

_GXX_CANDIDATES = [r"C:\msys64\ucrt64\bin\g++.exe", r"C:\msys64\mingw64\bin\g++.exe"]


def find_gxx():
    """g++: zmienna CXX, PATH, a na Windows także typowe miejsca MSYS2."""
    for name in (os.environ.get("CXX"), "g++"):
        if name:
            p = shutil.which(name)
            if p:
                return p
    if WINDOWS:
        for c in _GXX_CANDIDATES:
            if Path(c).exists():
                return c
    raise FileNotFoundError(
        "nie znaleziono g++. Windows: zainstaluj MSYS2 i pakiet "
        "mingw-w64-ucrt-x86_64-toolchain, dodaj C:\\msys64\\ucrt64\\bin do PATH. "
        "Linux: sudo apt install g++")


def variants():
    return sorted(int(p.stem[5:]) for p in SRC.glob("fir_v*.cpp"))


def is_q11(src: Path):
    return re.search(r'#include "coeffs_q11\.h"', src.read_text(encoding="utf-8")) is not None


def flags(src: Path, inc_src: Path = SRC):
    f = ["-std=c++14", "-O2", "-w", f"-I{inc_src}", f"-I{ROOT / 'third_party' / 'ap_types'}",
         f"-I{ROOT / 'hw' / 'tb' / 'shim'}"]
    if is_q11(src):
        f.append("-DCOEF_Q11")
    if WINDOWS:
        f.append("-static")
    return f


def compile_tb(src: Path, out: Path, inc_src: Path = SRC, gxx=None):
    """Testbench + źródło wariantu -> plik wykonywalny (out bez rozszerzenia)."""
    exe = out.with_name(out.name + EXE)
    cmd = [gxx or find_gxx(), *flags(src, inc_src), str(TB), str(src), "-o", str(exe)]
    subprocess.run(cmd, check=True)
    return exe


def csim_exe(v):
    return CSIM_DIR / f"tb_v{v}{EXE}"


def build_csim(verbose=False):
    """Kompiluje testbenche wszystkich wariantów, gdy źródła są nowsze."""
    CSIM_DIR.mkdir(parents=True, exist_ok=True)
    gxx = None
    deps = [SRC / "fir.h", TB, *SRC.glob("coeffs_*.h")]
    for v in variants():
        src = SRC / f"fir_v{v}.cpp"
        exe = csim_exe(v)
        newest = max(p.stat().st_mtime for p in [src, *deps] if p.exists())
        if exe.exists() and exe.stat().st_mtime >= newest:
            continue
        gxx = gxx or find_gxx()
        if verbose:
            print(f"g++ -> {exe.relative_to(ROOT)}", flush=True)
        compile_tb(src, CSIM_DIR / f"tb_v{v}", gxx=gxx)
    return {v: csim_exe(v) for v in variants()}
