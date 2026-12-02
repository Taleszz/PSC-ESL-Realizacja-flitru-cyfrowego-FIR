"""Zbiera wyniki Vitis HLS (make hls) do results/hls_measured.csv.

Szuka raportów w build/hls/fir_v<N>/ (struktura katalogów zależy od wersji
Vitis, więc wyszukiwanie jest rekurencyjne):
  * csynth.xml            — szacunek po syntezie HLS: II, opóźnienie, zasoby, zegar,
  * *cosim.rpt            — kosymulacja RTL: Pass/Fail, zmierzone II i opóźnienie,
  * raport eksportu impl  — zasoby i osiągnięty zegar po implementacji w Vivado,
  * results/logs/hls_v<N>.log — ile razy nasz testbench wypisał PASS (csim + cosim).
Kopie raportów trafiają do results/hls/v<N>/, żeby były w repozytorium.

Jeśli jakiejś liczby nie uda się odczytać, wpiszcie ją ręcznie do
results/hls_measured.csv — make table bierze ją stamtąd.
"""
import csv
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "hls"
OUT = ROOT / "results"

FIELDS = ["wariant", "csynth_ii", "csynth_lat_min", "csynth_lat_max",
          "csynth_clk_ns", "csynth_lut", "csynth_ff", "csynth_dsp", "csynth_bram",
          "cosim_status", "cosim_ii_avg", "cosim_lat_avg", "tb_pass_count",
          "impl_lut", "impl_ff", "impl_dsp", "impl_bram", "impl_clk_ns"]


def first(root, *tags):
    """Pierwszy element o jednej z nazw (w dowolnym miejscu drzewa XML)."""
    for tag in tags:
        el = root.find(f".//{tag}")
        if el is not None and el.text and el.text.strip():
            return el.text.strip()
    return ""


def parse_csynth(path):
    r = ET.parse(path).getroot()
    lat = r.find(".//SummaryOfOverallLatency")
    res = r.find(".//AreaEstimates/Resources")
    out = {
        "csynth_clk_ns": first(r, "EstimatedClockPeriod"),
        "csynth_lat_min": first(lat, "Best-caseLatency") if lat is not None else "",
        "csynth_lat_max": first(lat, "Worst-caseLatency") if lat is not None else "",
        "csynth_ii": first(lat, "Interval-min") if lat is not None else "",
    }
    if res is not None:
        out.update(csynth_lut=first(res, "LUT"), csynth_ff=first(res, "FF"),
                   csynth_dsp=first(res, "DSP", "DSP48E"),
                   csynth_bram=first(res, "BRAM_18K"))
    return out


def parse_cosim(path):
    txt = path.read_text(errors="replace")
    m = re.search(r"\|\s*Verilog\s*\|\s*(\w+)\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|\s*(\S+)"
                  r"\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|", txt)
    if not m:
        return {}
    return {"cosim_status": m.group(1), "cosim_lat_avg": m.group(3),
            "cosim_ii_avg": m.group(6)}


def parse_impl(paths):
    out = {}
    for p in paths:
        if p.suffix == ".xml":
            try:
                r = ET.parse(p).getroot()
            except ET.ParseError:
                continue
            area = r.find(".//AreaReport/Resources")
            if area is not None:
                out.setdefault("impl_lut", first(area, "LUT"))
                out.setdefault("impl_ff", first(area, "FF"))
                out.setdefault("impl_dsp", first(area, "DSP", "DSP48E"))
                out.setdefault("impl_bram", first(area, "BRAM"))
            clk = first(r, "AchievedClockPeriod", "CP_FINAL")
            if clk:
                out.setdefault("impl_clk_ns", clk)
        else:
            txt = p.read_text(errors="replace")
            m = re.search(r"CP achieved post-implementation\s+([\d.]+)", txt)
            if m:
                out.setdefault("impl_clk_ns", m.group(1))
            for key, pat in [("impl_lut", r"^\s*LUT\s+(\d+)"), ("impl_ff", r"^\s*FF\s+(\d+)"),
                             ("impl_dsp", r"^\s*DSP\w*\s+(\d+)"),
                             ("impl_bram", r"^\s*BRAM\s+(\d+)")]:
                m = re.search(pat, txt, re.M)
                if m:
                    out.setdefault(key, m.group(1))
    return out


def main():
    if not BUILD.exists():
        print("brak build/hls — najpierw make hls (wymaga Vitis 2026.1)")
        return 1
    rows = []
    for comp in sorted(BUILD.glob("fir_v*")):
        v = int(comp.name[5:])
        row = {k: "" for k in FIELDS}
        row["wariant"] = v
        dest = OUT / "hls" / f"v{v}"
        dest.mkdir(parents=True, exist_ok=True)
        for p in comp.rglob("csynth.xml"):
            if "syn/report" in p.as_posix():
                row.update(parse_csynth(p))
                shutil.copy(p, dest / "csynth.xml")
                rpt = p.with_name("csynth.rpt")
                if rpt.exists():
                    shutil.copy(rpt, dest / "csynth.rpt")
                break
        for p in comp.rglob("*cosim*.rpt"):
            row.update(parse_cosim(p))
            shutil.copy(p, dest / p.name)
            break
        impl = [p for p in comp.rglob("*") if "impl/report" in p.as_posix()
                and p.suffix in (".xml", ".rpt") and "export" in p.name.lower()]
        row.update({k: v_ for k, v_ in parse_impl(impl).items() if v_})
        for p in impl:
            shutil.copy(p, dest / p.name)
        log = OUT / "logs" / f"hls_v{v}.log"
        if log.exists():
            row["tb_pass_count"] = log.read_text(errors="replace").count(
                "PASS: bit w bit")
        rows.append(row)
        print(f"v{v}: " + ", ".join(f"{k}={row[k]}" for k in FIELDS[1:] if row[k] != ""))
    with open(OUT / "hls_measured.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"zapisano results/hls_measured.csv ({len(rows)} wariantów)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
