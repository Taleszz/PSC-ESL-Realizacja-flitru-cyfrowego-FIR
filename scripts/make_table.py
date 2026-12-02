"""Tabela wariantów (§5.3) z wyników i przewidywań -> results/variants.{md,csv},
wstawiana też do docs/raport.md między znacznikami <!-- TABELA:START/END -->.

Źródła (każda liczba ma pochodzenie):
  * results/logs/csim_v<N>.log  — wynik testu C-sim (make csim),
  * results/hls_measured.csv    — Vitis: synteza, kosymulacja, implementacja (make hls),
  * results/predictions.csv     — prototyp wirtualny (make vp), używany, gdy brak syntezy,
  * results/accuracy.csv        — tłumienie i błąd wobec float (scripts/measure.py),
  * results/power.csv           — opcjonalnie: moc z report_power w Vivado [W].
Wartość z przewidywania jest oznaczona „≈” i przypisem.
"""
import csv
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
F_BOARD_MHZ = 40.0


def rows(name):
    p = RES / name
    if not p.exists():
        return {}
    with open(p) as f:
        return {int(r["wariant"]): r for r in csv.DictReader(f)}


def commit_of(v):
    try:
        r = subprocess.run(["git", "log", "-1", "--format=%h", "--",
                            f"hw/src/fir_v{v}.cpp"], cwd=ROOT, capture_output=True,
                           text=True)
    except OSError:          # brak gita (np. Windows bez Git for Windows)
        return "—"
    return r.stdout.strip() or "—"


def csim_result(v):
    log = RES / "logs" / f"csim_v{v}.log"
    if not log.exists():
        return "—"
    txt = log.read_text()
    m = re.search(r"wyniki: (\d+) z (\d+)", txt)
    ok = "PASS:" in txt
    n = f"{int(m.group(1)):,}".replace(",", "\u00a0") if m else "?"
    return f"{'bit w bit' if ok else 'BŁĄD'}, {n} słów"


def pl(x, nd=2):
    return f"{x:.{nd}f}".replace(".", ",")


def g(d, k):
    return (d or {}).get(k, "") or ""


def vp_vs_hls(pred, meas):
    """Przewidywanie prototypu wirtualnego obok raportu syntezy (L01: przewidzieć, porównać)."""
    lines = ["| wariant | takty/próbkę: przewidziane | z syntezy | DSP: przewidziane | "
             "z syntezy | ocena |", "|---|---|---|---|---|---|"]
    for v in sorted(pred):
        p, m = pred[v], meas.get(v, {})
        ii, dsp = g(m, "csynth_ii"), g(m, "impl_dsp") or g(m, "csynth_dsp")
        if not ii:
            verdict = "brak raportu — uruchomcie make hls"
        else:
            d_ii = abs(float(ii) - float(p["ii_pred"])) / float(p["ii_pred"])
            ok_dsp = dsp == "" or int(dsp) == int(p["dsp_pred"])
            verdict = ("zgodne" if d_ii <= 0.15 and ok_dsp else
                       "rozbieżność, wyjaśniona w części 4")
        lines.append(f"| v{v} | {p['ii_pred']} | {ii or '—'} | {p['dsp_pred']} | "
                     f"{dsp or '—'} | {verdict} |")
    return "\n".join(lines) + "\n"


def main():
    pred, meas, acc, pwr = (rows("predictions.csv"), rows("hls_measured.csv"),
                            rows("accuracy.csv"), rows("power.csv"))
    out_rows, md = [], []
    head = ["wariant", "jedna zmiana", "C-sim", "RTL (kosym.)", "commit", "LUT", "FF",
            "DSP", "BRAM", "fclk [MHz]", "takty/próbkę", "MS/s przy 40 MHz",
            "opóźnienie [takty]", "energia/próbkę [nJ]", "tłumienie [dB]",
            "max błąd wobec float [LSB]"]
    any_pred = False
    for v in sorted(pred):
        p, m, a = pred[v], meas.get(v, {}), acc.get(v, {})
        # zasoby: po implementacji, inaczej szacunek syntezy HLS, inaczej przewidywanie
        res = {}
        for key in ("lut", "ff", "dsp", "bram"):
            res[key] = g(m, f"impl_{key}") or g(m, f"csynth_{key}")
        if not res["dsp"]:
            res["dsp"] = f"≈{p['dsp_pred']}"
            any_pred = True
        clk_ns = g(m, "impl_clk_ns") or g(m, "csynth_clk_ns")
        fclk = pl(1000 / float(clk_ns), 0) if clk_ns else "—"
        ii = g(m, "cosim_ii_avg") or g(m, "csynth_ii")
        lat = g(m, "cosim_lat_avg") or g(m, "csynth_lat_max")
        if ii and ii not in ("NA", "-"):
            ii_s, ii_f, approx = ii, float(ii), ""
        else:
            ii_s, ii_f, any_pred = f"≈{p['ii_pred']}", float(p["ii_pred"]), True
            approx = "≈"
        if not lat or lat in ("NA", "-"):
            lat, any_pred = f"≈{p['lat_pred']}", True
        msps = approx + pl(F_BOARD_MHZ / ii_f)
        energy = "—"
        if v in pwr and pwr[v].get("moc_w"):
            energy = pl(float(pwr[v]["moc_w"]) * ii_f / F_BOARD_MHZ * 1e3, 2)
        cos = g(m, "cosim_status") or "—"
        if cos != "—" and g(m, "tb_pass_count"):
            cos += f" (PASS×{m['tb_pass_count']})"
        r = [f"v{v}" + (" (odn.)" if v == 0 else ""), p["zmiana"], csim_result(v), cos,
             commit_of(v), res["lut"] or "—", res["ff"] or "—", res["dsp"],
             res["bram"] or "—", fclk, ii_s, msps, lat, energy,
             g(a, "tlumienie_zmierzone_db").replace(".", ",") or "—",
             g(a, "max_blad_lsb").replace(".", ",") or "—"]
        out_rows.append(dict(zip(head, r)))
        md.append("| " + " | ".join(r) + " |")

    table = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + md
    # Do raportu: bez kolumn, w których nie ma żadnej liczby, i bez commitu
    # (commity są w części 4); pełna tabela zostaje w results/variants.md.
    keep = [h for h in head if h != "commit"
            and any(row[h] not in ("—", "") for row in out_rows)]
    dropped = [h for h in head if h not in keep and h != "commit"]
    short = (["| " + " | ".join(keep) + " |", "|" + "---|" * len(keep)]
             + ["| " + " | ".join(row[h] for h in keep) + " |" for row in out_rows])
    notes = [
        "",
        "Źródła: C-sim — `make csim` (g++, wzorzec z modelu bitowego); RTL, zasoby, "
        "fclk, takty i opóźnienie — `make hls` (Vitis 2026.1: kosymulacja, a zasoby "
        "i zegar po implementacji, jeśli eksport impl się wykonał, inaczej szacunek "
        "syntezy HLS); tłumienie i błąd — `scripts/measure.py` na C-sim "
        "(tłumienie: najgorszy z 26 tonów od 7 MHz; błąd: 10 000 próbek losowych, "
        "wobec filtra float z niezaokrąglonymi współczynnikami).",
    ]
    if any_pred:
        notes.append("„≈” = przewidywanie prototypu wirtualnego (`make vp`) tam, "
                     "gdzie w results/hls_measured.csv nie ma liczby z Vitis; "
                     "„—” = brak pomiaru.")
    notes.append("Energia/próbkę = moc z `report_power` × takty/próbkę / 40 MHz "
                 "(szacunek); „—”, dopóki nie ma results/power.csv.")
    text = "\n".join(table) + "\n" + "\n\n".join(notes) + "\n"
    notes_rap = [n for n in notes if not (n.startswith("Energia")
                                          and "energia/próbkę [nJ]" in dropped)]
    if dropped:
        notes_rap.append("Pominięte kolumny bez żadnego pomiaru: " + ", ".join(dropped)
                         + "; pełna tabela: `results/variants.md`.")
    text_rap = "\n".join(short) + "\n" + "\n\n".join(notes_rap) + "\n"
    (RES / "variants.md").write_text("# Tabela wariantów\n\n" + text)
    with open(RES / "variants.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head)
        w.writeheader()
        w.writerows(out_rows)

    vp = vp_vs_hls(pred, meas)
    (RES / "vp_vs_hls.md").write_text("# Prototyp wirtualny wobec syntezy\n\n" + vp)

    rap = ROOT / "docs" / "raport.md"
    if rap.exists():
        t = rap.read_text()
        new = re.sub(r"(<!-- TABELA:START -->\n).*?(<!-- TABELA:END -->)",
                     lambda mm: mm.group(1) + text_rap + mm.group(2), t, flags=re.S)
        new = re.sub(r"(<!-- VP:START -->\n).*?(<!-- VP:END -->)",
                     lambda mm: mm.group(1) + vp + mm.group(2), new, flags=re.S)
        if new != t:
            rap.write_text(new)
            print("zaktualizowano tabelę w docs/raport.md")
    print(text)


if __name__ == "__main__":
    main()
