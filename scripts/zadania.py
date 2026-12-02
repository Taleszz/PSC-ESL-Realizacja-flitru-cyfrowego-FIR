"""Zadania projektu bez make i basha: działa tak samo na Windows i Linuksie.

Użycie (z głównego folderu projektu):
  py scripts/zadania.py <zadanie> [opcje]      Windows
  python3 scripts/zadania.py <zadanie> [opcje] Linux

Zadania (te same co w Makefile):
  all       dane, testy, C-sim, mutanty, prototyp wirtualny, wykresy, tabela
  data      współczynniki (nagłówki C++) i wektory testowe
  test      testy pytest: model i C-sim wszystkich wariantów
  csim      C-sim samosprawdzający wszystkich wariantów (g++)
  mutants   testy mutacyjne
  vp        prototyp wirtualny
  figures   pomiary C-sim i wykresy
  table     tabela wariantów -> results/ i docs/raport.md
  slides    prezentacja na szablonie AGH -> docs/prezentacja-A2.pptx
  pdf       sprawozdanie z docs/raport.md -> docs/sprawozdanie-A2.pdf
  hls       Vitis HLS 2026.1: csim, synteza, kosymulacja, eksport IP
            --warianty 2 3   tylko wybrane warianty (domyślnie wszystkie)
            --kroki "csim csynth"   tylko wybrane kroki
            --vitis C:\\...\\Vitis   folder Vitis, gdy nie ma go w PATH
  versions  wersje narzędzi -> results/logs/versions.txt
  clean     usuwa build/csim i wygenerowane dane
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "results" / "logs"
DATA = ROOT / "hw" / "tb" / "data"

# Polskie znaki w plikach i komunikatach: Python w trybie UTF-8 (na Windows
# domyślne kodowanie to cp1250). Uruchamiamy się ponownie z -X utf8.
if not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))

sys.path.insert(0, str(ROOT))
from model import toolchain  # noqa: E402

ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


class Fail(Exception):
    pass


def step(title):
    print(f"\n== {title}", flush=True)


def py(*args, log=None, cwd=ROOT):
    """Uruchamia Pythona (moduł albo skrypt); log: zapis wyjścia do pliku."""
    cmd = [sys.executable, "-X", "utf8", *args]
    if log is None:
        r = subprocess.run(cmd, cwd=cwd, env=ENV)
    else:
        LOGS.mkdir(parents=True, exist_ok=True)
        with subprocess.Popen(cmd, cwd=cwd, env=ENV, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace") as p, \
                open(log, "w", encoding="utf-8") as f:
            for line in p.stdout:
                print(line, end="", flush=True)
                f.write(line)
        r = p
    if r.returncode != 0:
        raise Fail(f"{' '.join(str(a) for a in args)}: kod wyjścia {r.returncode}")


def py_to_file(args, out):
    """Wyjście Pythona tylko do pliku (jak `> plik` w Makefile)."""
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        r = subprocess.run([sys.executable, "-X", "utf8", *args], cwd=ROOT, env=ENV,
                           stdout=f, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise Fail(f"{' '.join(args)}: kod wyjścia {r.returncode}, zob. {out}")


# ---------------------------------------------------------------- zadania

def versions(a):
    step("wersje narzędzi")
    py_to_file(["scripts/versions.py"], LOGS / "versions.txt")
    print((LOGS / "versions.txt").read_text(encoding="utf-8"), end="")


def data(a):
    step("współczynniki i wektory testowe")
    py("-m", "model.design")
    py("-m", "model.vectors")


def csim_bin(a):
    step("kompilacja C-sim (g++)")
    toolchain.build_csim(verbose=True)


def csim(a):
    data(a)
    csim_bin(a)
    LOGS.mkdir(parents=True, exist_ok=True)
    bad = []
    for v, exe in toolchain.build_csim().items():
        step(f"C-sim v{v}")
        r = subprocess.run([str(exe)], cwd=DATA, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        (LOGS / f"csim_v{v}.log").write_text(r.stdout + r.stderr, encoding="utf-8")
        lines = r.stdout.strip().splitlines()
        print(lines[-1] if lines else "(brak wyjścia)")
        if r.returncode != 0:
            bad.append(v)
    if bad:
        raise Fail(f"C-sim nie przeszedł: v{', v'.join(map(str, bad))} "
                   "(szczegóły w results/logs/csim_v<N>.log)")


def test(a):
    data(a)
    csim_bin(a)
    step("testy pytest")
    py("-m", "pytest", "model", "-q", "-p", "no:cacheprovider", log=LOGS / "pytest.log")


def mutants(a):
    data(a)
    step("testy mutacyjne")
    py("scripts/mutants.py", log=LOGS / "mutants.log")


def vp(a):
    step("prototyp wirtualny")
    py_to_file(["-m", "model.tlm"], LOGS / "tlm.log")


def measure(a):
    data(a)
    csim_bin(a)
    step("pomiary C-sim")
    py_to_file(["scripts/measure.py"], LOGS / "measure.log")


def figures(a):
    measure(a)
    vp(a)
    step("wykresy")
    py("scripts/figures.py")


def table(a):
    csim(a)
    measure(a)
    vp(a)
    step("tabela wariantów")
    py("scripts/make_table.py")


def slides(a):
    step("prezentacja")
    py("scripts/prezentacja.py")


def pdf(a):
    step("sprawozdanie PDF")
    py("scripts/plytka_podsumowanie.py")
    py("scripts/sprawozdanie.py")


def find_vitis_run(vitis_dir=None):
    """vitis-run: z --vitis, z PATH albo z typowych folderów instalacji AMD."""
    name = "vitis-run.bat" if toolchain.WINDOWS else "vitis-run"
    if vitis_dir:
        p = Path(vitis_dir)
        for c in (p / "bin" / name, p / name):
            if c.exists():
                return str(c)
        raise Fail(f"w {vitis_dir} nie ma bin\\{name}")
    p = shutil.which("vitis-run")
    if p:
        return p
    roots = ([Path(d + ":/") for d in "CDE"] if toolchain.WINDOWS
             else [Path("/tools"), Path("/opt")])
    pats = ["AMDDesignTools/*/Vitis/bin/", "Xilinx/Vitis/*/bin/", "Xilinx/*/Vitis/bin/",
            "Xilinx/Vitis/*/bin/", "AMD/*/Vitis/bin/"]
    found = sorted({c for r in roots for pat in pats for c in r.glob(pat + name)})
    if not found:
        raise Fail("nie znaleziono vitis-run. Podaj folder Vitis, np.\n"
                   "  py scripts/zadania.py hls --vitis \"<folder instalacji>\\2026.1\\Vitis\"\n"
                   "(folder, w którym jest bin\\vitis-run.bat)")
    pick = [c for c in found if "2026.1" in str(c)] or found
    if len(pick) > 1:
        print("znaleziono kilka instalacji Vitis, biorę:", pick[-1])
    return str(pick[-1])


def hls(a):
    data(a)
    exe = find_vitis_run(a.vitis)
    step(f"Vitis HLS: {exe}")
    build = ROOT / "build" / "hls"
    build.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    tcl = (ROOT / "hw" / "run_hls.tcl").as_posix()
    vs = a.warianty or toolchain.variants()
    for v in vs:
        step(f"Vitis HLS v{v} (log: results/logs/hls_v{v}.log)")
        env = dict(ENV, FIR_VARIANT=str(v))
        if a.kroki:
            env["FIR_STEPS"] = a.kroki
        log = LOGS / f"hls_v{v}.log"
        with open(log, "w", encoding="utf-8", errors="replace") as f, \
                subprocess.Popen([exe, "--mode", "hls", "--tcl", tcl], cwd=build, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace") as p:
            for line in p.stdout:
                f.write(line)
                if any(k in line for k in ("ERROR", "CRITICAL WARNING", "*** C/RTL",
                                           "Finished", "PASS", "FAIL")):
                    print("  " + line.rstrip(), flush=True)
        if p.returncode != 0:
            raise Fail(f"Vitis HLS v{v}: kod wyjścia {p.returncode}, zob. {log}")
    step("odczyt raportów Vitis")
    py("scripts/parse_hls.py")


def all_(a):
    for f in (versions, data, test, csim, mutants, vp, figures, table):
        f(a)


def clean(a):
    shutil.rmtree(ROOT / "build" / "csim", ignore_errors=True)
    for p in DATA.glob("*.dat"):
        p.unlink()
    print("usunięto build/csim i hw/tb/data/*.dat")


TASKS = {"all": all_, "data": data, "test": test, "csim": csim, "mutants": mutants,
         "vp": vp, "measure": measure, "figures": figures, "table": table,
         "slides": slides, "pdf": pdf, "hls": hls, "versions": versions, "clean": clean}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zadanie", choices=TASKS)
    ap.add_argument("--warianty", type=int, nargs="+", help="hls: np. --warianty 2 3")
    ap.add_argument("--kroki", help='hls: np. --kroki "csim csynth"')
    ap.add_argument("--vitis", help="hls: folder Vitis z bin\\vitis-run.bat")
    a = ap.parse_args()
    try:
        TASKS[a.zadanie](a)
    except Fail as e:
        print(f"\nBŁĄD: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"\nBŁĄD: {e}", file=sys.stderr)
        return 1
    print(f"\ngotowe: {a.zadanie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
