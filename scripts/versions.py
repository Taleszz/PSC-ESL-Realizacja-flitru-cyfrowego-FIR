"""Wersje kodu i narzędzi, od których zależą wyniki (§5.5 powtarzalność)."""
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import spec  # noqa: E402


def sh(cmd):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                           timeout=60)
        return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else "?"
    except Exception:
        return "brak"


def main():
    import numpy, scipy, matplotlib  # noqa: E401
    dirty = sh("git status --porcelain")
    print(f"commit        {sh('git rev-parse --short HEAD')}"
          f"{' (niezatwierdzone zmiany)' if dirty not in ('?', 'brak', '') and 'fatal' not in dirty else ''}")
    print(f"python        {platform.python_version()}")
    print(f"numpy         {numpy.__version__}")
    print(f"scipy         {scipy.__version__}")
    print(f"matplotlib    {matplotlib.__version__}")
    try:
        from model.toolchain import find_gxx
        gxx = f'"{find_gxx()}"'
    except FileNotFoundError:
        gxx = "g++"
    print(f"g++           {sh(gxx + ' --version')}")
    vit = shutil.which("vitis-run")
    print(f"vitis-run     {sh('vitis-run --version') if vit else 'brak w PATH (synteza nie uruchomiona tutaj)'}")
    print(f"ziarno        {spec.SEED}")
    print(f"układ         xc7z020clg484-1 (Eclypse Z7)")
    print(f"zegar HLS     {spec.F_CLK_HLS_HZ/1e6:g} MHz, zegar płytki {spec.F_CLK_BOARD_HZ/1e6:g} MHz")


if __name__ == "__main__":
    main()
