"""Prezentacja projektu na szablonie AGH (python-pptx).

Wejście:  docs/prezentacja/szablon_AGH_2_pl.pptx (szablon AGH, wersja polska)
          docs/prezentacja/ikony/*.png (ikony toru sygnałowego)
          results/predictions.csv, results/accuracy.csv (wyniki z `make`)
          results/hls_measured.csv (Vitis), results/plytka_picoscope.csv (płytka)
Wyjście:  docs/prezentacja-A2.pptx

Uruchomienie:  python scripts/prezentacja.py
"""
import csv
import re
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (XL_AXIS_CROSSES, XL_CHART_TYPE, XL_LABEL_POSITION,
                            XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_MARK)
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from scipy import signal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model import spec  # noqa: E402
from model.design import coefficients, design_float, quantize  # noqa: E402

TEMPLATE = ROOT / "docs" / "prezentacja" / "szablon_AGH_2_pl.pptx"
OUT = ROOT / "docs" / "prezentacja-A2.pptx"

# Kolory z szablonu AGH
DG = "166837"     # ciemna zieleń: tytuły, akcenty
LG = "4CA549"     # jasna zieleń: seria 1, numery
DR = "AC172B"     # ciemna czerwień: seria 2, ostrzeżenia
TXT = "262626"
MUT = "595959"
GRAY = "A6A6A6"
LINE = "D9D9D9"
TINT = "F1F6F2"   # tło kart
TINT_R = "F8EBED"
FONT = "Arial"
MONO = "Courier New"

X0, XW = 0.75, 13.2          # obszar treści: od 0,75" do 13,95"


_NB_WORD = re.compile(r"(?<!\S)([aiouwzAIOUWZ]) ")
_NB_NUM = re.compile(r"(?<=\d) (?=[\d%A-Za-ząćęłńóśźżĄĆĘŁŃÓŚŹŻ×])")
_NB_SYM = re.compile(r"([≤≥]) ")


def nb(t):
    """Twarde spacje: jednoliterowe spójniki i liczby z jednostką nie kończą wiersza."""
    t = _NB_WORD.sub("\\1\u00a0", t)
    t = _NB_NUM.sub("\u00a0", t)
    return _NB_SYM.sub("\\1\u00a0", t)


def In(v):
    return Emu(int(round(v * 914400)))


def rgb(h):
    return RGBColor.from_string(h)


# ---------------------------------------------------------------- pomocnicze

def text(slide, x, y, w, h, paras, size=16, color=TXT, bold=False, align="l",
         anchor="t", after=0, spacing=None, font=FONT, italic=False, name=None,
         bullets=False):
    """Pole tekstowe. paras: str (\\n = akapit) albo lista akapitów;
    akapit: str, (str, opcje) albo lista przebiegów [(str, opcje), ...]."""
    box = slide.shapes.add_textbox(In(x), In(y), In(w), In(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE,
                          "b": MSO_ANCHOR.BOTTOM}[anchor]
    if isinstance(paras, str):
        paras = paras.split("\n")
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER,
                          "r": PP_ALIGN.RIGHT}[align]
        if spacing:
            para.line_spacing = spacing
        if after and i < len(paras) - 1:
            para.space_after = Pt(after)
        if isinstance(p, str):
            runs = [(p, {})]
        elif isinstance(p, tuple):
            runs = [p]
        else:
            runs = p
        for t, o in runs:
            r = para.add_run()
            r.text = t if o.get("font", font) == MONO else nb(t)
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", italic)
            f.color.rgb = rgb(o.get("color", color))
            if o.get("spc"):
                r._r.get_or_add_rPr().set("spc", str(o["spc"]))
        if bullets:
            pPr = para._p.get_or_add_pPr()
            pPr.set("marL", str(In(0.28)))
            pPr.set("indent", str(-In(0.28)))
            clr = etree.SubElement(pPr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr")).set("val", bullets if isinstance(bullets, str) else LG)
            etree.SubElement(pPr, qn("a:buFont")).set("typeface", FONT)
            etree.SubElement(pPr, qn("a:buChar")).set("char", "•")
    return box


def rect(slide, x, y, w, h, fill=None, line=None, lw=1.0, shape=MSO_SHAPE.RECTANGLE,
         name=None):
    s = slide.shapes.add_shape(shape, In(x), In(y), In(w), In(h))
    if name:
        s.name = name
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    return s


def shape_text(s, t, size=14, color=TXT, bold=False, font=FONT):
    tf = s.text_frame
    tf.margin_left = tf.margin_right = In(0.05)
    tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = nb(t)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = font
    r.font.color.rgb = rgb(color)


def circle_num(slide, x, y, d, n, fill=LG, size=14):
    s = rect(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL, name=f"Numer {n}")
    shape_text(s, str(n), size=size, color="FFFFFF", bold=True)
    return s


def line(slide, x1, y1, x2, y2, color=GRAY, w=1.5, arrow=False, dash=False, name=None):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, In(x1), In(y1), In(x2), In(y2))
    if name:
        c.name = name
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(w)
    if dash:
        c.line.dash_style = MSO_LINE.DASH
    if arrow:
        ln = c.line._get_or_add_ln()
        t = etree.SubElement(ln, qn("a:tailEnd"))
        t.set("type", "triangle")
        t.set("w", "med")
        t.set("len", "med")
    return c


def header(slide, overline, title):
    text(slide, X0, 1.1, 11.2, 0.3, [(overline, {"spc": 150})], size=12, bold=True,
         color=LG, name="Nadtytuł")
    text(slide, X0, 1.38, XW, 0.62, title, size=26, bold=True, color=DG, anchor="m",
         name="Tytuł")


def footnote(slide, x, y, w, h, t):
    return text(slide, x, y, w, h, t, size=11, color=MUT, name="Przypis")


def slide_number(slide, n):
    text(slide, 13.35, 7.86, 0.95, 0.3, str(n), size=12, bold=True, color="FFFFFF",
         align="r", anchor="m", name="Numer slajdu")


def notes(slide, t):
    slide.notes_slide.notes_text_frame.text = t


def stat(slide, x, y, w, big, small, color=DG, big_size=40, small_size=14, h_big=0.75,
         h_small=0.9, name=None):
    text(slide, x, y, w, h_big, big, size=big_size, bold=True, color=color, anchor="b",
         name=name or f"Liczba {big}")
    text(slide, x, y + h_big + 0.08, w, h_small, small, size=small_size, color=TXT,
         name=f"Opis {big}")


def chart_frame_off(chart):
    """Bez tła i ramki obszaru wykresu (tło slajdu prześwituje)."""
    cs = chart._chartSpace
    ch = cs.find(qn("c:chart"))
    spPr = cs.find(qn("c:spPr"))
    if spPr is None:
        spPr = etree.Element(qn("c:spPr"))
        ch.addnext(spPr)
    for el in list(spPr):
        spPr.remove(el)
    etree.SubElement(spPr, qn("a:noFill"))
    ln = etree.SubElement(spPr, qn("a:ln"))
    etree.SubElement(ln, qn("a:noFill"))


def style_axis(ax, size=12, color=MUT, line_color="BFBFBF"):
    ax.tick_labels.font.size = Pt(size)
    ax.tick_labels.font.color.rgb = rgb(color)
    ax.tick_labels.font.name = FONT
    ax.major_tick_mark = XL_TICK_MARK.NONE
    ax.minor_tick_mark = XL_TICK_MARK.NONE
    ax.format.line.color.rgb = rgb(line_color)
    ax.format.line.width = Pt(0.75)


def axis_title(ax, t, size=12, color=MUT):
    ax.has_title = True
    tf = ax.axis_title.text_frame
    tf.text = t
    r = tf.paragraphs[0].runs[0]
    r.font.size = Pt(size)
    r.font.bold = False
    r.font.color.rgb = rgb(color)
    r.font.name = FONT


def point_label(pt, t, size=13, color=TXT, bold=True, pos=XL_LABEL_POSITION.OUTSIDE_END):
    dl = pt.data_label
    dl.has_text_frame = True
    dl.text_frame.text = nb(t)
    dl.position = pos
    r = dl.text_frame.paragraphs[0].runs[0]
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = FONT
    r.font.color.rgb = rgb(color)


def bar_chart(slide, x, y, w, h, cats, vals, colors, labels, horizontal=False,
              vmax=None, cat_size=13, label_size=13, gap=60, name=None):
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("wartość", vals)
    kind = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(kind, In(x), In(y), In(w), In(h), cd)
    if name:
        gf.name = name
    ch = gf.chart
    chart_frame_off(ch)
    ch.has_title = False
    ch.has_legend = False
    ch.font.name = FONT
    ch.font.size = Pt(12)
    plot = ch.plots[0]
    plot.gap_width = gap
    plot.vary_by_categories = False
    ser = plot.series[0]
    for i, (c, t) in enumerate(zip(colors, labels)):
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(c)
        pt.format.line.fill.background()
        point_label(pt, t, size=label_size, color=TXT)
    va = ch.value_axis
    va.visible = False
    va.has_major_gridlines = False
    va.minimum_scale = 0
    va.maximum_scale = vmax or max(vals) * 1.22
    ca = ch.category_axis
    style_axis(ca, size=cat_size, color=TXT)
    return gf


def cell_borders(cell, bottom=LINE, w=0.75):
    tcPr = cell._tc.get_or_add_tcPr()
    for side in ("lnL", "lnR", "lnT", "lnB"):
        old = tcPr.find(qn(f"a:{side}"))
        if old is not None:
            tcPr.remove(old)
    for side in ("lnL", "lnR", "lnT", "lnB"):
        ln = etree.Element(qn(f"a:{side}"))
        if side == "lnB" and bottom:
            ln.set("w", str(Pt(w)))
            sf = etree.SubElement(ln, qn("a:solidFill"))
            etree.SubElement(sf, qn("a:srgbClr")).set("val", bottom)
        else:
            ln.set("w", "0")
            etree.SubElement(ln, qn("a:noFill"))
        tcPr.append(ln)


def set_cell(cell, t, size=13, color=TXT, bold=False, align="l", fill=None,
             bottom=LINE, font=FONT):
    cell_borders(cell, bottom=bottom)
    if fill:
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(fill)
    else:
        cell.fill.background()
    cell.margin_left = cell.margin_right = In(0.1)
    cell.margin_top = cell.margin_bottom = In(0.04)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
    r = p.add_run()
    r.text = nb(t)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = font
    r.font.color.rgb = rgb(color)


# ---------------------------------------------------------------- dane

ICONS = ROOT / "docs" / "prezentacja" / "ikony"


def load_csv(name):
    with open(ROOT / "results" / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def freq_response():
    h = design_float()
    f = np.linspace(0, 20e6, 321)
    out = {}
    for name, bits, frac in (("q15", 16, 15), ("q11", 12, 11), ("q10", 11, 10)):
        q = quantize(h, bits, frac) / 2 ** frac
        _, H = signal.freqz(q, worN=f, fs=spec.FS_HZ)
        db = 20 * np.log10(np.maximum(np.abs(H), 1e-12))
        fs_ = np.linspace(spec.STOPBAND_EDGE_HZ, spec.FS_HZ / 2, 2601)
        _, Hs = signal.freqz(q, worN=fs_, fs=spec.FS_HZ)
        att = -20 * np.log10(np.abs(Hs).max())
        out[name] = (f / 1e6, np.maximum(db, -100.0), att)
    return out


def pl(v, nd=1):
    return f"{v:.{nd}f}".replace(".", ",")


def ms(v):
    """MS/s do wyświetlenia: 40, 1,0, 1,67."""
    if v >= 40:
        return "40"
    return pl(v, 1 if abs(v - round(v, 1)) < 1e-9 else 2)


def icon_circle(slide, xc, yc, d, icon, fill, label):
    rect(slide, xc - d / 2, yc - d / 2, d, d, fill=fill, shape=MSO_SHAPE.OVAL,
         name=f"Koło {label}")
    s = d * 0.52
    pic = slide.shapes.add_picture(str(ICONS / f"{icon}.png"), In(xc - s / 2),
                                   In(yc - s / 2), In(s), In(s))
    pic.name = f"Ikona {label}"
    pic._element.nvPicPr.cNvPr.set("descr", f"Ikona: {label}")
    return pic


def chips(slide, x, y, w, names, size=12, gap=0.12, row_h=0.4):
    """Etykiety wektorów testowych w wierszach (zawijanie po szerokości w)."""
    cx, cy = x, y
    for n in names:
        cw = len(n) * size / 72 * 0.6 + 0.3
        if cx + cw > x + w:
            cx, cy = x, cy + row_h + 0.1
        b = rect(slide, cx, cy, cw, row_h, fill="FFFFFF", line=LG, lw=1.0,
                 shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Wektor {n}")
        b.adjustments[0] = 0.3
        shape_text(b, n, size=size, color=DG, font=MONO)
        cx += cw + gap
    return cy + row_h


# ---------------------------------------------------------------- budowa

def build():
    pred = {int(r["wariant"]): r for r in load_csv("predictions.csv")}
    acc = {int(r["wariant"]): r for r in load_csv("accuracy.csv")}
    fr = freq_response()
    att15, att11, att10 = fr["q15"][2], fr["q11"][2], fr["q10"][2]
    ii = {v: float(pred[v]["ii_pred"]) for v in pred}
    dsp = {v: pred[v]["dsp_pred"] for v in pred}
    lut, ff = {}, {}
    # Wyniki Vitis (scripts/zadania.py hls -> results/hls_measured.csv), gdy już są
    meas = {}
    if (ROOT / "results" / "hls_measured.csv").exists():
        meas = {int(r["wariant"]): r for r in load_csv("hls_measured.csv")}

    def mval(v, *keys):
        for k in keys:
            val = (meas.get(v, {}).get(k) or "").strip()
            try:
                float(val)
                return val
            except ValueError:
                continue
        return ""

    have = all(mval(v, "csynth_ii") for v in pred)
    cosim_ok = have and all("pass" in (meas[v].get("cosim_status") or "").lower()
                            for v in pred)
    if have:
        for v in pred:
            ii[v] = float(mval(v, "cosim_ii_avg", "csynth_ii"))
            dsp[v] = mval(v, "impl_dsp", "csynth_dsp") or "—"
            lut[v] = mval(v, "impl_lut", "csynth_lut") or "—"
            ff[v] = mval(v, "impl_ff", "csynth_ff") or "—"
    have_cosim = have and all(mval(v, "cosim_ii_avg") for v in pred)
    have_lut = have and any(lut[v] != "—" for v in pred)
    msps = {v: min(40.0, 40.0 / ii[v]) for v in pred}
    lost = {v: round(100 * (1 - msps[v] / 40)) for v in pred}

    def takty(v):
        return str(int(ii[v])) if ii[v] == int(ii[v]) else pl(ii[v], 1)

    prs = Presentation(TEMPLATE)
    layout = prs.slide_layouts[0]
    title_slide = prs.slides[0]
    content_tpl = prs.slides[1]

    # Odnośnik agh.edu.pl ze slajdu treści szablonu (przezroczysty prostokąt)
    link_sp = None
    link_url = "http://www.agh.edu.pl/"
    for sp in content_tpl.shapes:
        if sp.name == "Prostokąt 2":
            link_sp = deepcopy(sp._element)
            rid = sp._element.find(".//" + qn("a:hlinkClick")).get(qn("r:id"))
            link_url = content_tpl.part.rels[rid].target_ref

    # usuń slajd-wzór treści z szablonu: nowe slajdy biorą tło z wzorca
    sld_ids = prs.slides._sldIdLst
    sid = sld_ids[1]
    prs.part.drop_rel(sid.rId)
    sld_ids.remove(sid)

    def new_slide(n, overline, title):
        s = prs.slides.add_slide(layout)
        if link_sp is not None:
            el = deepcopy(link_sp)
            rid = s.part.relate_to(link_url, RT.HYPERLINK, is_external=True)
            el.find(".//" + qn("a:hlinkClick")).set(qn("r:id"), rid)
            s.shapes._spTree.append(el)
        header(s, overline, title)
        slide_number(s, n)
        return s

    # ============================================================ 1. tytuł
    s = title_slide
    cx = 7.545   # środek pól tekstowych szablonu
    for sp in s.shapes:
        if sp.name == "Rectangle 1":
            sp.left, sp.width = In(cx - 6.0), In(12.0)
            sp.top, sp.height = In(2.5), In(0.7)
            tf = sp.text_frame
            tf.word_wrap = True
            r = tf.paragraphs[0].runs[0]
            r.text = "Filtr FIR w HLS na Eclypse Z7"
            r.font.bold = True
            r.font.color.rgb = rgb(DG)
        elif sp.name == "Rectangle 2":
            sp.left, sp.width = In(cx - 2.0), In(4.0)
            tf = sp.text_frame
            tf.word_wrap = True
            tf.paragraphs[0].runs[0].text = "Kraków, listopad 2026"
            for p in tf.paragraphs:
                p.alignment = PP_ALIGN.CENTER
    text(s, cx - 6.0, 3.28, 12.0, 0.4,
         "Projekt A2 z ESL · Zmod Scope → FPGA → Zmod AWG, 40 MS/s",
         size=18, color=MUT, align="c", name="Podtytuł")
    text(s, cx - 6.0, 3.85, 12.0, 0.4, "Mateusz Polek · Jakub Sędłak · Wiktor Baran",
         size=18, bold=True, color=TXT, align="c", name="Autorzy")
    text(s, cx - 6.0, 5.5, 12.0, 0.35, "prowadzący projekt: Szymon Mazurek",
         size=13, color=MUT, align="c", name="Prowadzący")
    notes(s,
          "Projekt A2: filtr dolnoprzepustowy FIR opisany w Vitis HLS, który wstawiamy w tor "
          "analogowy płytki Eclypse Z7, między przetwornik ADC (Zmod Scope) a DAC (Zmod AWG). "
          "Powiem, co filtr ma robić, jak weryfikujemy go piętrami, jakie warianty zbadaliśmy, "
          "jak przewidywania wypadły wobec syntezy i co pokazał pomiar na płytce.")

    # ============================================================ 2. specyfikacja
    s = new_slide(2, "SPECYFIKACJA", "Filtr ma nadążyć za ADC i tłumić od 7 MHz")
    cards = [
        ("40 MS/s", "każda próbka z ADC, czyli jeden takt na próbkę przy zegarze 40 MHz"),
        ("≥ 50 dB", "tłumienia od 7 MHz; pasmo 0–2 MHz z zafalowaniami ≤ 0,1 dB"),
        ("K = 32", "symetryczne współczynniki z metody okien (Hamming)"),
        ("14 bitów", "próbka Q1.13 na wejściu i wyjściu, jak w ADC i DAC"),
    ]
    cw = (XW - 3 * 0.25) / 4
    for i, (big, small) in enumerate(cards):
        x = X0 + i * (cw + 0.25)
        rect(s, x, 2.3, cw, 1.95, fill=TINT, name=f"Karta {big}")
        stat(s, x + 0.25, 2.42, cw - 0.5, big, small, big_size=36, small_size=14, h_big=0.7,
             h_small=1.0)
    text(s, X0, 4.65, 6.2, 0.35, "Kryteria w kolejności ważności", size=16, bold=True,
         color=DG, name="Kryteria nagłówek")
    crit = [("Poprawność: ", "bit w bit z modelem, maska spełniona"),
            ("Przepustowość: ", "40 MS/s"),
            ("Zasoby: ", "DSP, LUT, FF"),
            ("Opóźnienie ", "w taktach")]
    for i, (a, b) in enumerate(crit):
        y = 5.17 + i * 0.5
        circle_num(s, X0, y, 0.36, i + 1, size=13)
        text(s, X0 + 0.55, y, 5.6, 0.36, [[(a, {"bold": True}), (b, {})]], size=15,
             anchor="m", name=f"Kryterium {i + 1}")
    rect(s, 7.35, 4.65, 6.6, 2.45, fill=TINT, name="Ramka sprzęt")
    text(s, 7.65, 4.85, 6.0, 0.35, "Sprzęt i narzędzia", size=16, bold=True,
         color=DG, name="Sprzęt nagłówek")
    text(s, 7.65, 5.3, 6.0, 1.7, [
        "Digilent Eclypse Z7 z modułami Zmod Scope (ADC) i Zmod AWG (DAC).",
        "Filtr w C++ dla Vitis HLS 2026.1, integracja z torem w Vivado 2026.1. "
        "Ten sam testbench C++ służy do symulacji C i kosymulacji RTL.",
    ], size=14, color=TXT, spacing=1.05, after=8, name="Sprzęt opis")
    notes(s,
          "Cztery liczby definiują zadanie. Przepustowość: Zmod Scope daje 40 milionów "
          "próbek na sekundę, zegar bloku na płytce to 40 MHz, więc układ musi przyjmować "
          "próbkę w każdym takcie. Dokładność: pasmo przepustowe do 2 MHz, od 7 MHz co "
          "najmniej 50 dB tłumienia. Filtr ma 32 symetryczne współczynniki, próbki są "
          "14-bitowe w formacie Q1.13, bo tyle mają przetworniki. Kryteria są ułożone według "
          "ważności: najpierw poprawność, potem przepustowość, dopiero potem zasoby "
          "i opóźnienie.")

    # ============================================================ 3. architektura
    s = new_slide(3, "ARCHITEKTURA", "Nasz blok zastępuje filtr w demo Digilent")
    chain = [("generator", "Generator", "PicoScope: sinus\n1 Hz – 15 MHz", "7F7F7F"),
             ("adc", "Zmod Scope", "ADC 14 b, 40 MS/s,\nAXI4-Stream 32 b", "7F7F7F"),
             ("fpga", "fir (HLS)", "40 MHz, II = 1,\nwynik w bitach [31:18]", LG),
             ("dac", "Zmod AWG", "DAC 14 b; CH1 = wynik,\nCH2 = wejście", "7F7F7F"),
             ("scope", "Analizator", "PicoScope: widmo\nCH1 wobec CH2", "7F7F7F")]
    colw = XW / 5
    d = 1.0
    yc = 2.95
    for i in range(4):
        x1 = X0 + colw * (i + 0.5) + d / 2 + 0.08
        x2 = X0 + colw * (i + 1.5) - d / 2 - 0.08
        line(s, x1, yc, x2, yc, color=GRAY, w=1.75, arrow=True, name="Strzałka toru")
    for i, (icon, name, desc, fill) in enumerate(chain):
        xc = X0 + colw * (i + 0.5)
        icon_circle(s, xc, yc, d, icon, fill, name)
        ours = fill == LG
        if ours:
            text(s, xc - colw / 2, 2.15, colw, 0.3, "NASZ BLOK", size=11, bold=True,
                 color=LG, align="c", name="Nasz blok etykieta")
        text(s, xc - colw / 2 + 0.05, 3.6, colw - 0.1, 0.4, name, size=16, bold=True,
             color=DG if ours else TXT, align="c", name=f"Element {name}")
        text(s, xc - colw / 2 + 0.1, 4.02, colw - 0.2, 0.75, desc, size=13, color=TXT,
             align="c", name=f"Element opis {name}")
    cw2 = (XW - 0.25) / 2
    for k, (head, big, small, color, fill) in enumerate([
            ("Demo Digilent", "1 MS/s",
             "filtr dostaje co 40. próbkę, bez filtru antyaliasingowego", "7F7F7F", "F2F2F2"),
            ("Nasz blok", "40 MS/s", "każda próbka, jeden takt na próbkę", LG, TINT)]):
        x = X0 + k * (cw2 + 0.25)
        rect(s, x, 5.0, cw2, 2.1, fill=fill, name=f"Porównanie {head}")
        text(s, x + 0.3, 5.18, cw2 - 0.6, 0.35, head, size=16, bold=True, color=DG,
             name=f"Porównanie nagłówek {head}")
        text(s, x + 0.3, 5.6, 2.6, 0.8, big, size=36, bold=True, color=color, anchor="m",
             name=f"Porównanie liczba {head}")
        text(s, x + 3.0, 5.6, cw2 - 3.3, 0.8, small, size=14, color=TXT, anchor="m",
             name=f"Porównanie opis {head}")
        if k == 0:
            text(s, x + 0.3, 6.5, cw2 - 0.6, 0.45,
                 "zmieściłby się w nim nawet v0" if ii[0] <= 40 else
                 f"v0 ({takty(0)} taktów) nie zmieściłby się nawet tu",
                 size=13, color=MUT, name="Demo uwaga")
        else:
            text(s, x + 0.3, 6.5, cw2 - 0.6, 0.45, "ten warunek decyduje o wyborze wariantu",
                 size=13, color=MUT, name="Nasz blok uwaga")
    notes(s,
          "Tor pochodzi z demo Digilent „Low-Level Low-Pass Filter”. Formaty sprawdziliśmy "
          "w źródłach: słowo AXI4-Stream ma 32 bity, kanał 1 w górnej połowie, 14-bitowa "
          "próbka w bitach 31–18. Nasz blok zastępuje ich filtr. Na wyjściu kanał 1 to wynik "
          "filtra, a kanał 2 to próbka wejściowa przepuszczona bez zmian, więc analizator "
          "widma PicoScope widzi wejście i wyjście tym samym torem DAC, a różnica poziomów "
          "daje charakterystykę. Ważna różnica: w oryginale filtr przetwarza co 40. próbkę, my "
          "każdą. To wymaganie decyduje o wyborze wariantu.")

    # ============================================================ 4. metoda
    s = new_slide(4, "METODA", "Ten sam test na każdym piętrze weryfikacji")
    # stan: True = gotowe, "part" = częściowo, False = do zrobienia
    steps = [("Model float", "scipy: maska\ni charakterystyka", True, "gotowe"),
             ("Model bitowy", "Python, wprost z definicji\ny[n] = Σ h[k]·x[n−k]", True,
              "gotowe"),
             ("C-sim kodu HLS", "g++ i nagłówki ap_int,\npięć wariantów", True, "gotowe"),
             ("Kosymulacja RTL", "Vitis 2026.1, przed\neksportem IP", "part",
              "raport poza repo"),
             ("Płytka", "PicoScope: |H| = A − B\nwobec modelu", "part", "pasmo i zbocze")]
    colw = XW / 5
    d = 0.8
    yc = 2.35
    xs = [X0 + colw * (i + 0.5) for i in range(5)]
    line(s, xs[0], yc + d / 2, xs[2], yc + d / 2, color=LG, w=2.5, name="Oś: gotowe")
    line(s, xs[2], yc + d / 2, xs[4], yc + d / 2, color=LG, w=2.0, dash=True,
         name="Oś: częściowo")
    for i, (name, desc, done, state) in enumerate(steps):
        xc = xs[i]
        if done is True:
            circle_num(s, xc - d / 2, yc, d, i + 1, size=22)
        else:
            c = rect(s, xc - d / 2, yc, d, d, fill="FFFFFF", line=LG, lw=2.25,
                     shape=MSO_SHAPE.OVAL, name=f"Numer {i + 1}")
            shape_text(c, str(i + 1), size=22, color=LG, bold=True)
        text(s, xc - colw / 2 + 0.05, 3.35, colw - 0.1, 0.4, name, size=17, bold=True,
             color=DG, align="c", name=f"Etap {name}")
        text(s, xc - colw / 2 + 0.05, 3.8, colw - 0.1, 0.65, desc, size=13, color=TXT,
             align="c", name=f"Etap opis {name}")
        text(s, xc - colw / 2 + 0.05, 4.47, colw - 0.1, 0.3, state, size=12, bold=True,
             color=LG if done is True else DG, align="c", name=f"Etap stan {name}")
    rect(s, X0, 5.0, XW, 1.9, fill=TINT, name="Ramka komparatory")
    text(s, X0 + 0.3, 5.18, 8.6, 0.35, "Komparatory", size=16, bold=True, color=DG,
         name="Komparatory nagłówek")
    text(s, X0 + 0.3, 5.65, 8.6, 1.4, [
        [("model bitowy ↔ float: ", {"bold": True}),
         ("|Δy| ≤ 0,5 LSB, zostaje tylko zaokrąglenie wyjścia", {})],
        [("implementacja ↔ model bitowy: ", {"bold": True}),
         ("bit w bit, na tych samych 25 090 słowach", {})],
        [("płytka ↔ model: ", {"bold": True}),
         ("|H| z ilorazu kanałów AWG, w granicach odczytu", {})],
    ], size=15, after=6, spacing=1.0, name="Komparatory treść")
    line(s, 9.95, 5.25, 9.95, 6.65, color="C9D8CC", w=1.0, name="Separator")
    text(s, 10.25, 5.2, 3.5, 0.6, "A − B", size=28, bold=True, color=DG,
         name="Iloraz kanałów")
    text(s, 10.25, 5.85, 3.5, 1.0, "tor analogowy jest wspólny dla CH1 i CH2, więc "
         "w różnicy zostaje sam filtr", size=14, color=TXT, name="Iloraz opis")
    notes(s,
          "Weryfikujemy piętrami. Model zmiennoprzecinkowy sprawdza maskę. Model bitowy "
          "liczy dokładnie to, co sprzęt: akumulator, zaokrąglenie połówki w górę, nasycenie "
          "do 14 bitów. Każde wyższe piętro porównujemy z modelem bitowym bit w bit. Ten sam "
          "testbench w C++ służy do symulacji C i do kosymulacji RTL w Vitis; skrypt robi "
          "kosymulację przed eksportem IP, ale raportów kosymulacji nie mamy w repozytorium, "
          "więc to piętro oznaczamy jako częściowe. Na płytce mierzyliśmy charakterystykę "
          "PicoScope: kanał A to wyjście filtra, kanał B to ta sama próbka bez filtru. "
          "Różnica w decybelach usuwa wszystko, co wspólne dla obu kanałów: wzmocnienie, "
          "przetwornik DAC, przewody. Zostaje sam filtr.")

    # ============================================================ 5. współczynniki
    s = new_slide(5, "WSPÓŁCZYNNIKI", "Oba formaty współczynników trzymają maskę")
    cd = XyChartData()
    for key, label in (("q15", "Q1.15 · v0–v2"), ("q11", "Q1.11 · v3, v4")):
        ser = cd.add_series(label)
        for fx, a in zip(fr[key][0], fr[key][1]):
            ser.add_data_point(round(float(fx), 4), round(float(a), 2))
    m = cd.add_series("maska: −50 dB od 7 MHz")
    m.add_data_point(7.0, -50.0)
    m.add_data_point(20.0, -50.0)
    gf = s.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS, In(0.55), In(2.15),
                            In(8.8), In(5.15), cd)
    gf.name = "Charakterystyka amplitudowa"
    ch = gf.chart
    chart_frame_off(ch)
    ch.has_title = False
    ch.font.name = FONT
    ch.font.size = Pt(12)
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.TOP
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(13)
    ch.legend.font.color.rgb = rgb(TXT)
    for ser, color, width, dash in zip(ch.plots[0].series, (LG, DR, "7F7F7F"),
                                       (2.5, 2.5, 2.0), (False, False, True)):
        ser.smooth = False
        ser.marker.style = XL_MARKER_STYLE.NONE
        ser.format.line.color.rgb = rgb(color)
        ser.format.line.width = Pt(width)
        if dash:
            ser.format.line.dash_style = MSO_LINE.DASH
    xa_ = ch.category_axis
    ya_ = ch.value_axis
    xa_.minimum_scale, xa_.maximum_scale, xa_.major_unit = 0, 20, 2
    ya_.minimum_scale, ya_.maximum_scale, ya_.major_unit = -100, 10, 10
    ya_.crosses = XL_AXIS_CROSSES.MINIMUM
    xa_.crosses = XL_AXIS_CROSSES.MINIMUM
    for ax in (xa_, ya_):
        style_axis(ax)
        ax.tick_labels.number_format = "0"
        ax.tick_labels.number_format_is_linked = False
    xa_.has_major_gridlines = False
    ya_.has_major_gridlines = True
    ya_.major_gridlines.format.line.color.rgb = rgb("E6E6E6")
    ya_.major_gridlines.format.line.width = Pt(0.75)
    axis_title(xa_, "częstotliwość [MHz]")
    axis_title(ya_, "|H| [dB]")
    px = 9.75
    stat(s, px, 2.3, 4.2, f"{pl(att15)} dB", "Q1.15 · 16 bitów · v0–v2", color=LG,
         big_size=36, h_big=0.7, h_small=0.4)
    stat(s, px, 3.75, 4.2, f"{pl(att11)} dB", "Q1.11 · 12 bitów · v3, v4", color=DR,
         big_size=36, h_big=0.7, h_small=0.4)
    stat(s, px, 5.2, 4.2, f"{pl(att10)} dB", "Q1.10 · 11 bitów: maska niespełniona",
         color="7F7F7F", big_size=36, h_big=0.7, h_small=0.4)
    m15 = acc[0]["tlumienie_zmierzone_db"].replace(".", ",")
    m11 = acc[3]["tlumienie_zmierzone_db"].replace(".", ",")
    footnote(s, px, 6.55, 4.2, 0.7, "Najmniejsze tłumienie od 7 MHz z modelu. Symulacja C "
             f"wariantów daje {m15} i {m11} dB na tonach testowych.")
    notes(s,
          "Współczynniki projektuje jeden skrypt w Pythonie i on też generuje nagłówki C++ "
          "dla HLS, więc model i sprzęt nie mogą się rozjechać. Po kwantyzacji poprawiamy "
          "środkową parę, żeby suma była dokładnie 2 do potęgi F: wzmocnienie dla składowej "
          "stałej wynosi wtedy dokładnie 1. Zielona krzywa to Q1.15, czerwona Q1.11, "
          "przerywana linia to granica maski. Q1.15 daje prawie 58 dB, Q1.11 mieści się "
          "w masce z zapasem 1,7 dB. Dwanaście bitów to najmniej: przy jedenastu tłumienie "
          "spada do 45 dB. Dlatego wariant v3 używa Q1.11.")

    # ============================================================ 6. warianty
    s = new_slide(6, "WARIANTY", "Pięć wariantów, każdy to jedna decyzja i osobny commit")
    if have_lut:
        cols = ["Wariant", "Zmiana wobec poprzedniego", "Takty / próbkę",
                "MS/s przy 40 MHz", "DSP", "LUT", "FF", "Tłumienie w C-sim [dB]"]
        widths = [1.0, 4.3, 1.3, 1.5, 0.9, 1.1, 1.1, 2.0]
    elif have:
        cols = ["Wariant", "Zmiana wobec poprzedniego", "Takty / próbkę",
                "MS/s przy 40 MHz", "DSP", "Tłumienie w C-sim [dB]"]
        widths = [1.0, 5.6, 1.6, 1.8, 1.1, 2.1]
    else:
        cols = ["Wariant", "Zmiana wobec poprzedniego", "Takty / próbkę",
                "MS/s przy 40 MHz", "DSP", "Nadąża za ADC?", "Tłumienie w C-sim [dB]"]
        widths = [1.0, 4.6, 1.3, 1.5, 0.9, 2.1, 1.8]
    changes = {0: "1 MAC, pętla po współczynnikach (odniesienie)",
               1: "symetria: para próbek sumowana przed mnożeniem",
               2: "potok całej funkcji, II = 1 (na płytce)",
               3: "współczynniki Q1.11 zamiast Q1.15",
               4: "mnożenia w logice zamiast w DSP"}
    gf = s.shapes.add_table(6, len(cols), In(X0), In(2.3), In(sum(widths)), In(3.9))
    gf.name = "Tabela wariantów"
    tbl = gf.table
    tblPr = tbl._tbl.tblPr
    sid_el = tblPr.find(qn("a:tableStyleId"))
    if sid_el is None:
        sid_el = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid_el.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # bez stylu, bez siatki
    tbl.first_row = True
    tbl.horz_banding = False
    for j, wj in enumerate(widths):
        tbl.columns[j].width = In(wj)
    tbl.rows[0].height = In(0.75)
    for i in range(1, 6):
        tbl.rows[i].height = In(0.63)
    for j, c in enumerate(cols):
        set_cell(tbl.cell(0, j), c, size=13, bold=True, color="FFFFFF", fill=DG,
                 align="l" if j < 2 else "c", bottom=None)
    for i in range(5):
        ok = msps[i] >= 40
        att = acc[i]["tlumienie_zmierzone_db"].replace(".", ",")
        if have_lut:
            vals = [f"v{i}", changes[i], takty(i), ms(msps[i]), dsp[i], lut[i], ff[i], att]
            hl = (3,)
        elif have:
            vals = [f"v{i}", changes[i], takty(i), ms(msps[i]), dsp[i], att]
            hl = (3,)
        else:
            vals = [f"v{i}", changes[i], takty(i), ms(msps[i]), dsp[i],
                    "tak" if ok else f"nie: gubi {lost[i]} %", att]
            hl = (3, 5)
        for j, v in enumerate(vals):
            color, bold = TXT, False
            if j == 0:
                color, bold = DG, True
            if j in hl:
                color, bold = (LG, True) if ok else (DR, True)
            set_cell(tbl.cell(i + 1, j), v, size=13, color=color, bold=bold,
                     align="l" if j < 2 else "c", fill="FFFFFF" if i % 2 == 0 else TINT)
    footnote(s, X0, 6.45, XW, 0.8,
             ("Takty i DSP: raport syntezy Vitis 2026.1"
              + (" (takty z kosymulacji RTL)" if have_cosim else "")
              + ". Tłumienie: symulacja C na tonach testowych od 7 MHz."
              + ("" if have_lut else " LUT i FF nie zostały przepisane z raportów."))
             if have else
             "Takty, MS/s i DSP: przewidywania prototypu wirtualnego, przed syntezą. "
             "Tłumienie: symulacja C na tonach testowych od 7 MHz. Liczby z Vitis 2026.1 "
             "(DSP, LUT, FF, fclk, II) uzupełnimy po make hls.")
    notes(s,
          "Każdy wariant to osobny commit i jedna zmiana, żeby było wiadomo, skąd bierze się "
          "różnica. v0 to punkt odniesienia: jedna jednostka mnożąco-akumulująca i ok. 40 "
          "taktów na próbkę. v1 wykorzystuje symetrię: dodajemy parę próbek przed mnożeniem, "
          "więc mnożeń jest 16 zamiast 32. v2 to potok całej funkcji z II równym 1: 16 "
          "mnożeń naraz, próbka w każdym takcie. v3 zawęża współczynniki do 12 bitów; "
          "przed syntezą zakładaliśmy, że liczba DSP się nie zmieni, bo mnożenie 15 na 12 "
          "bitów i tak mieści się w jednym DSP48E1. v4 przenosi "
          "mnożenia do logiki: zero DSP kosztem LUT-ów. "
          + ("Takty i DSP w tabeli pochodzą z raportu syntezy Vitis. Na płytkę poszedł v2: "
             "13 z 220 DSP to 6 procent układu, a zapas tłumienia nad maską jest największy, "
             "prawie 8 dB. v3 i v4 są tańsze w DSP, ale mają tylko 1,7 dB zapasu."
             if have else "Liczby to przewidywania; synteza je zweryfikuje."))

    # ============================================================ 7. przepustowość
    s = new_slide(7, "PRZEPUSTOWOŚĆ", "Tylko warianty z II = 1 nadążają za ADC")
    if msps[2] == msps[3] == msps[4]:
        bars = [("v2–v4 · II = 1", msps[2]), ("v1 · symetria", msps[1]),
                ("v0 · 1 MAC", msps[0])]
    else:
        bars = [(f"v{v}", msps[v]) for v in (4, 3, 2, 1, 0)]
    bar_chart(s, 0.55, 2.3, 8.9, 4.4, [b[0] for b in bars], [b[1] for b in bars],
              [LG if b[1] >= 40 else GRAY for b in bars],
              [f"{ms(b[1])} MS/s" for b in bars],
              horizontal=True, vmax=48, cat_size=15, label_size=15, gap=55,
              name="Wykres przepustowości")
    px = 9.85
    stat(s, px, 2.45, 4.1, f"{lost[0]} %",
         f"próbek gubi v0 przy 40 MS/s; v1 gubi {lost[1]} %",
         color=DR, big_size=44, h_big=0.85, h_small=0.8)
    stat(s, px, 4.45, 4.1, "1 takt",
         "na próbkę: dopiero potok całej funkcji przyjmuje każdą próbkę",
         color=LG, big_size=44, h_big=0.85, h_small=0.8)
    footnote(s, X0, 6.85, XW, 0.45,
             ("Takty z kosymulacji RTL" if have_cosim else "Takty z raportu syntezy HLS")
             + " w Vitis 2026.1, zegar bloku na płytce 40 MHz." if have
             else "Przewidywania prototypu wirtualnego (model kosztu jak FilterTLM), "
             "zegar 40 MHz.")
    notes(s,
          "Ten wykres rozstrzyga, który wariant może trafić na płytkę. Przy zegarze 40 MHz "
          f"i próbce co takt v0 przetwarza {ms(msps[0])} miliona próbek na sekundę, czyli "
          f"gubi {lost[0]} procent danych; v1 niewiele lepiej. Dopiero potok z II równym 1 "
          "przyjmuje każdą próbkę. "
          + ("Liczby taktów pochodzą z raportu syntezy w Vitis. " if have else
             "To przewidywanie z prototypu wirtualnego, liczone przed syntezą. ")
          + ("W torze Digilent, gdzie filtr dostaje co 40. próbkę, zmieściłby się nawet v0. "
             if ii[0] <= 40 else
             f"Nawet w torze Digilent, gdzie filtr dostaje co 40. próbkę, v0 z {takty(0)} "
             "taktami spóźniałby się o jeden takt. ")
          + "Drugi scenariusz "
          "z modelu: gdyby dane szły z procesora przez DMA, od v2 wąskim gardłem staje się "
          "magistrala, jedno słowo na takt.")

    # ============================================================ 8. prototyp wobec syntezy
    if have:
        s = new_slide(8, "PROTOTYP WIRTUALNY WOBEC SYNTEZY",
                      "Takty trafione co do jednego, DSP przeszacowane")
        cd = CategoryChartData()
        cd.categories = [f"v{v}" for v in pred]
        cd.add_series("przewidziane przed syntezą", [float(pred[v]["dsp_pred"]) for v in pred])
        cd.add_series("raport syntezy Vitis", [float(dsp[v]) for v in pred])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, In(0.55), In(2.2), In(7.6),
                                In(4.55), cd)
        gf.name = "Wykres DSP przewidziane i z syntezy"
        ch = gf.chart
        chart_frame_off(ch)
        ch.has_title = False
        ch.font.name = FONT
        ch.font.size = Pt(12)
        ch.has_legend = True
        ch.legend.position = XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(13)
        ch.legend.font.color.rgb = rgb(TXT)
        plot = ch.plots[0]
        plot.gap_width = 70
        plot.overlap = -10
        for ser, color in zip(plot.series, ("BFBFBF", LG)):
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = rgb(color)
            ser.format.line.fill.background()
            for k, v in enumerate(pred):
                val = pred[v]["dsp_pred"] if color != LG else dsp[v]
                point_label(ser.points[k], str(val), size=13,
                            color=MUT if color != LG else DG)
        va = ch.value_axis
        va.visible = False
        va.has_major_gridlines = False
        va.minimum_scale, va.maximum_scale = 0, 19
        style_axis(ch.category_axis, size=15, color=TXT)
        axis_title(ch.category_axis, "liczba DSP48E1 w wariancie")
        px, pw = 8.55, XW - (8.55 - X0)
        rect(s, px, 2.25, pw, 2.0, fill=TINT, name="Ramka takty")
        text(s, px + 0.3, 2.4, pw - 0.6, 0.6, "+1 takt", size=32, bold=True, color=DG,
             anchor="m", name="Liczba takty")
        text(s, px + 0.3, 3.05, pw - 0.6, 1.1,
             f"v0: {takty(0)} zamiast {pred[0]['ii_pred']}, v1: {takty(1)} zamiast "
             f"{pred[1]['ii_pred']}. Stały narzut 9 taktów, model zakładał 8.",
             size=14, spacing=1.05, name="Opis takty")
        rect(s, px, 4.45, pw, 2.65, fill=TINT, name="Ramka DSP")
        text(s, px + 0.3, 4.6, pw - 0.6, 0.6, "−3 i −6 DSP", size=32, bold=True, color=DR,
             anchor="m", name="Liczba DSP")
        text(s, px + 0.3, 5.25, pw - 0.6, 1.8, [
            "Stała będąca sumą dwóch potęg dwójki to jedno dodawanie: HLS robi je w logice.",
            [("Q1.15: ", {"bold": True}), ("17, 20, 129 → 13 DSP", {})],
            [("Q1.11: ", {"bold": True}), ("±1, 5, 6, ±8, 10 → 10 DSP", {})],
        ], size=14, spacing=1.0, after=4, name="Opis DSP")
        footnote(s, X0, 6.9, 7.4, 0.4, "Przewidywania: model kosztu model/tlm.py, zapisany "
                 "przed syntezą (commit 43cea19).")
        notes(s,
              "Prototyp wirtualny zapisaliśmy w repozytorium przed syntezą, więc możemy "
              "uczciwie porównać. Liczba taktów: pomyliliśmy się o jeden takt w v0 i v1, bo "
              "stały narzut poza pętlą to dziewięć taktów, a nie osiem. Wniosek się nie "
              "zmienia: tylko II równe 1 nadąża za ADC. Ciekawsza jest liczba DSP. Model "
              "liczył jeden DSP na każde z 16 mnożeń. Ale współczynniki są stałymi, a mnożenie "
              "przez stałą, która jest sumą dwóch potęg dwójki, to jedno dodawanie "
              "przesuniętych słów. W Q1.15 są dokładnie trzy takie współczynniki i synteza "
              "zużyła trzy DSP mniej. W Q1.11 jest ich siedem, a DSP jest mniej o sześć. "
              "Przewidywaliśmy, że v3 nie zmieni liczby DSP, bo węższe słowo i tak mieści się "
              "w DSP48E1. Liczba spadła, ale z innego powodu: przez mniejsze wartości stałych, "
              "nie przez szerokość słowa.")

    # ============================================================ 9. weryfikacja
    s = new_slide(9, "WERYFIKACJA", "Testy przechodzą i umieją nie przejść")
    tiles = [("119", "testów pytest przechodzi: model i C-sim pięciu wariantów"),
             ("25 090", "słów bit w bit wobec modelu, w każdym wariancie"),
             ("11 z 11", "prawdziwych błędów wstawionych celowo wykrywa testbench"),
             ("≤ 0,5 LSB", "błąd modelu bitowego wobec float: samo zaokrąglenie")]
    tw, th = 3.6, 2.35
    for i, (big, small) in enumerate(tiles):
        x = X0 + (i % 2) * (tw + 0.2)
        y = 2.25 + (i // 2) * (th + 0.2)
        rect(s, x, y, tw, th, fill=TINT, name=f"Kafel {big}")
        stat(s, x + 0.25, y + 0.38, tw - 0.5, big, small, big_size=36, small_size=14,
             h_big=0.75, h_small=1.1)
    px, pw = X0 + 2 * tw + 0.45, XW - (2 * tw + 0.45)
    rect(s, px, 2.25, pw, 4.9, fill=TINT, name="Ramka mutanty")
    text(s, px + 0.3, 2.42, pw - 0.6, 0.4, "12 celowych zmian w kodzie HLS", size=16,
         bold=True, color=DG, name="Mutanty nagłówek")
    groups = [
        ("Arytmetyka · 4", "obcięcie zamiast zaokrąglenia, remis zaokrąglany w dół, brak "
                           "nasycenia, akumulator 29 bitów"),
        ("Współczynniki i stan filtra · 5", "współczynniki przesunięte o jeden, pominięta "
                                            "środkowa para, zła para próbek, stan filtra "
                                            "bez static, v3 z Q1.15"),
        ("Interfejs AXI4-Stream · 2", "CH1 z bitów [29:16] zamiast [31:18], brak pętli "
                                      "zwrotnej CH2"),
    ]
    paras = []
    for g, items in groups:
        paras.append((g, {"bold": True, "size": 15, "color": TXT}))
        paras.append((items, {"size": 14, "color": TXT}))
    text(s, px + 0.3, 3.0, pw - 0.6, 3.3, paras, after=7, spacing=1.05,
         name="Mutanty grupy")
    text(s, px + 0.3, 6.35, pw - 0.6, 0.7,
         "Przeżywa, słusznie: akumulator 30 bitów, bo z rachunku najgorszego przypadku "
         "wystarcza.", size=12, italic=True, color=MUT, name="Mutant równoważny")
    notes(s,
          "Test, który przeszedł, jest dowodem tylko na tyle, na ile umie nie przejść. "
          "Wszystkie 119 testów przechodzi, symulacja C każdego wariantu zgadza się bit "
          "w bit z modelem na 25 090 słowach. Żeby sprawdzić same testy, wstawiliśmy celowo "
          "12 błędów do kodu HLS. 11 prawdziwych błędów zostało wykrytych. Dwunasty mutant, "
          "akumulator 30-bitowy, przechodzi i tak ma być: z rachunku najgorszego przypadku "
          "30 bitów wystarcza.")

    # ============================================================ 10. wniosek z mutantów
    s = new_slide(10, "WNIOSEK Z TESTÓW MUTACYJNYCH", "Losowe wektory nie wystarczą")
    lw_ = 4.6
    rect(s, X0, 2.25, lw_, 4.85, fill=TINT, name="Karta losowe")
    text(s, X0 + 0.35, 2.55, lw_ - 0.7, 1.0, "0 nasyceń", size=44, bold=True, color=DR,
         anchor="m", name="Liczba nasyceń")
    text(s, X0 + 0.35, 3.65, lw_ - 0.7, 1.2,
         "w 10 000 losowych próbek z pełnego zakresu", size=16, color=TXT, spacing=1.05,
         name="Opis nasyceń")
    line(s, X0 + 0.35, 4.75, X0 + lw_ - 0.35, 4.75, color="C9D8CC", w=1.0, name="Separator")
    text(s, X0 + 0.35, 4.95, lw_ - 0.7, 0.9, "62 %", size=44, bold=True, color=DG,
         anchor="m", name="Liczba akumulator")
    text(s, X0 + 0.35, 5.9, lw_ - 0.7, 1.0, "najgorszego przypadku osiągnął akumulator "
         "przy danych losowych", size=16, color=TXT, spacing=1.05, name="Opis akumulator")
    rx = X0 + lw_ + 0.45
    rw = XW - lw_ - 0.45
    text(s, rx, 2.3, rw, 0.4, "Te błędy wykryły tylko wektory brzegowe", size=17,
         bold=True, color=DG, name="Brzegowe nagłówek")
    vec = ["skok_max", "skok_min", "najgorszy_dodatni", "najgorszy_ujemny", "dlugi_max"]
    y = 2.95
    for mut in ("brak nasycenia (zawinięcie)", "akumulator 29 bitów (o 1 za wąski)"):
        text(s, rx, y, rw, 0.35, [[("mutant: ", {"color": MUT}), (mut, {"bold": True})]],
             size=15, name=f"Mutant {mut}")
        y = chips(s, rx, y + 0.42, rw, vec) + 0.25
    text(s, rx, y + 0.05, rw, 0.7, [
        [("Skok do ±max ", {"bold": True}),
         ("przez przeregulowanie filtra wychodzi poza zakres, a ", {}),
         ("najgorszy przypadek ", {"bold": True}),
         ("ustawia znaki próbek tak, by akumulator doszedł do maksimum.", {})]],
        size=14, spacing=1.05, name="Brzegowe wyjaśnienie")
    rect(s, rx, 5.9, rw, 1.2, fill=TINT, name="Ramka reguła trzech")
    text(s, rx + 0.3, 5.95, rw - 0.6, 1.1, [
        [("Reguła trzech: ", {"bold": True, "color": DG}),
         ("10 000 losowych próbek bez błędu wyklucza (z ufnością 95 %) tylko błędy "
          "dotyczące więcej niż 3·10⁻⁴ próbek. Rzadsze łapią wektory brzegowe.", {})]],
        size=14, spacing=1.05, anchor="m", name="Reguła trzech")
    notes(s,
          "Najciekawszy wniosek z testów. 10 000 losowych próbek z pełnego zakresu ani razu "
          "nie doprowadziło do nasycenia ani do remisu w zaokrągleniu: akumulator doszedł "
          "tylko do 62 procent najgorszego przypadku. Gdybyśmy testowali samymi losowymi "
          "danymi, brak nasycenia i za wąski akumulator przeszłyby niezauważone. Wykryły je "
          "wyłącznie wektory brzegowe: skok do maksimum, który przez przeregulowanie "
          "wychodzi poza zakres, i wektor ułożony tak, żeby akumulator osiągnął maksimum.")

    # ============================================================ 11. integracja
    s = new_slide(11, "INTEGRACJA NA PŁYTCE", "Blok HLS zastąpił filtr Digilent w Vivado 2026.1")
    conn = [("in_r", "DataStream kontrolera Zmod Scope"),
            ("out_r", "InputDataStream kontrolera Zmod AWG"),
            ("ap_clk", "clk_wiz_0/clk_out1, 40 MHz"),
            ("ap_rst_n", "proc_sys_reset_0/peripheral_aresetn"),
            ("ap_start", "nowa stała o wartości 1 (w ap_ctrl)")]
    lw_ = 6.3
    gf = s.shapes.add_table(len(conn) + 1, 2, In(X0), In(2.3), In(lw_), In(3.4))
    gf.name = "Tabela połączeń"
    tbl = gf.table
    tblPr = tbl._tbl.tblPr
    sid_el = tblPr.find(qn("a:tableStyleId"))
    if sid_el is None:
        sid_el = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid_el.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    tbl.first_row = True
    tbl.horz_banding = False
    tbl.columns[0].width = In(1.75)
    tbl.columns[1].width = In(lw_ - 1.75)
    tbl.rows[0].height = In(0.55)
    for k in range(1, len(conn) + 1):
        tbl.rows[k].height = In(0.57)
    set_cell(tbl.cell(0, 0), "port fir_0", size=13, bold=True, color="FFFFFF", fill=DG,
             bottom=None)
    set_cell(tbl.cell(0, 1), "podłączony do", size=13, bold=True, color="FFFFFF", fill=DG,
             bottom=None)
    for k, (port, dst) in enumerate(conn):
        fill = "FFFFFF" if k % 2 == 0 else TINT
        set_cell(tbl.cell(k + 1, 0), port, size=13, color=DG, bold=True, fill=fill,
                 font=MONO)
        set_cell(tbl.cell(k + 1, 1), dst, size=13, fill=fill)
    text(s, X0, 5.95, lw_, 1.1, [
        "Usunięty: Filter_Top_Level z FIR Compiler, który dostawał co 40. próbkę. "
        "Reszta block design bez zmian, w tym stałe resetu i akwizycji."],
        size=13, color=MUT, spacing=1.05, name="Uwaga block design")
    rx = X0 + lw_ + 0.45
    rw = XW - lw_ - 0.45
    text(s, rx, 2.3, rw, 0.4, "Na co trafiliśmy", size=17, bold=True, color=DG,
         name="Problemy nagłówek")
    probs = [("Licencja BASIC", "bez kompilacji przyrostowej i System ILA: wyłączyć "
                                "przyrostową, zostaje zwykłe ILA"),
             ("Nazwy portów z HLS", "in_r i out_r, a ap_start schowany w interfejsie ap_ctrl"),
             ("Stała ilconstant_0", "to reset generatora zegarów: wartość 1 zatrzymała cały "
                                    "tor (błąd w naszej instrukcji)"),
             ("Za wczesne programowanie", "przed końcem implementacji wgrywa się stary "
                                         "bitstream: wait_on_run impl_1")]
    for k, (a, b) in enumerate(probs):
        y = 2.9 + k * 1.05
        circle_num(s, rx, y + 0.03, 0.4, k + 1, fill=DR if k == 2 else LG, size=13)
        text(s, rx + 0.6, y, rw - 0.6, 0.95, [(a, {"bold": True}), b],
             size=14, spacing=1.0, after=2, name=f"Problem {k + 1}")
    notes(s,
          "Na płytce wariant v2 zastąpił filtr z demo Digilent. Połączenia są proste: "
          "strumień z kontrolera Zmod Scope na wejście, wyjście do kontrolera Zmod AWG, ten "
          "sam zegar 40 MHz i ten sam reset co kontrolery, a ap_start na stałe ustawiony na "
          "jedynkę. Najwięcej czasu kosztowały cztery rzeczy. Darmowa licencja BASIC nie ma "
          "kompilacji przyrostowej, którą projekt demo ma włączoną, ani System ILA. HLS "
          "zmienia nazwy portów: in i out to in_r i out_r, a ap_start jest w interfejsie "
          "ap_ctrl. Najgorszy był błąd w naszej instrukcji: stała ilconstant_0, którą "
          "zmieniliśmy, steruje resetem generatora zegarów, więc po zmianie nie działało nic, "
          "nawet bezpośrednie połączenie ADC z DAC. I wreszcie: programowanie płytki przed "
          "końcem implementacji wgrywa stary plik.")

    # ============================================================ 12. pomiar na płytce
    s = new_slide(12, "POMIAR NA PŁYTCE",
                  "Pasmo i zbocze zgadzają się z modelem do 5 MHz")
    board = load_csv("plytka_picoscope.csv")
    bf = np.array([float(r["f_mhz"]) for r in board])
    bm = np.array([float(r["h_db_pomiar"]) for r in board])
    bo = np.array([float(r["h_db_model"]) for r in board])
    leak = bf > 5.0

    def crossing(h, level):
        for k in range(1, len(bf)):
            if h[k - 1] > level >= h[k]:
                return bf[k - 1] + (bf[k] - bf[k - 1]) * (h[k - 1] - level) / (h[k - 1] - h[k])
        return float("nan")
    pas = bf <= 2.0
    zb = (bf > 2.0) & (bf < 4.75)
    d_pas = float(np.abs(bm[pas] - bo[pas]).max())
    d_zb = float(np.abs(bm[zb] - bo[zb]).max())
    f6m, f6o = crossing(bm, -6.0), crossing(bo, -6.0)
    floor_db = float(np.median(bm[(bf > 5.0) & (bf < 6.25)]))
    q15, _, frac = coefficients()["q15"]
    fm = np.linspace(0, 16, 641)
    _, Hm = signal.freqz(np.asarray(q15, float) / 2 ** frac, worN=fm * 1e6, fs=spec.FS_HZ)
    hm = np.maximum(20 * np.log10(np.maximum(np.abs(Hm), 1e-9)), -90.0)
    cd = XyChartData()
    sm = cd.add_series("model Q1.15 (v2)")
    for x_, y_ in zip(fm, hm):
        sm.add_data_point(round(float(x_), 4), round(float(y_), 2))
    sb = cd.add_series("płytka: A − B")
    for x_, y_ in zip(bf[~leak], bm[~leak]):
        sb.add_data_point(float(x_), float(y_))
    sl = cd.add_series("płytka: tło (przenik)")
    for x_, y_ in zip(bf[leak], bm[leak]):
        sl.add_data_point(float(x_), float(y_))
    mk = cd.add_series("maska: −50 dB od 7 MHz")
    mk.add_data_point(7.0, -50.0)
    mk.add_data_point(16.0, -50.0)
    gf = s.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER_LINES, In(0.55), In(2.15), In(8.9),
                            In(5.15), cd)
    gf.name = "Charakterystyka na płytce"
    ch = gf.chart
    chart_frame_off(ch)
    ch.has_title = False
    ch.font.name = FONT
    ch.font.size = Pt(12)
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.TOP
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(12)
    ch.legend.font.color.rgb = rgb(TXT)
    sers = ch.plots[0].series
    sers[0].smooth = False
    sers[0].marker.style = XL_MARKER_STYLE.NONE
    sers[0].format.line.color.rgb = rgb("7F7F7F")
    sers[0].format.line.width = Pt(2.0)
    for ser, filled in ((sers[1], True), (sers[2], False)):
        ser.smooth = False
        ser.format.line.fill.background()
        ser.marker.style = XL_MARKER_STYLE.CIRCLE
        ser.marker.size = 7 if filled else 6
        if filled:
            ser.marker.format.fill.solid()
            ser.marker.format.fill.fore_color.rgb = rgb(LG)
            ser.marker.format.line.color.rgb = rgb(DG)
        else:
            ser.marker.format.fill.solid()
            ser.marker.format.fill.fore_color.rgb = rgb("C8C8C8")
            ser.marker.format.line.color.rgb = rgb("8C8C8C")
        ser.marker.format.line.width = Pt(1.0)
    sers[3].smooth = False
    sers[3].marker.style = XL_MARKER_STYLE.NONE
    sers[3].format.line.color.rgb = rgb(DR)
    sers[3].format.line.width = Pt(2.0)
    sers[3].format.line.dash_style = MSO_LINE.DASH
    xa_, ya_ = ch.category_axis, ch.value_axis
    xa_.minimum_scale, xa_.maximum_scale, xa_.major_unit = 0, 16, 2
    ya_.minimum_scale, ya_.maximum_scale, ya_.major_unit = -90, 10, 10
    ya_.crosses = XL_AXIS_CROSSES.MINIMUM
    xa_.crosses = XL_AXIS_CROSSES.MINIMUM
    for ax in (xa_, ya_):
        style_axis(ax)
        ax.tick_labels.number_format = "0"
        ax.tick_labels.number_format_is_linked = False
    xa_.has_major_gridlines = False
    ya_.has_major_gridlines = True
    ya_.major_gridlines.format.line.color.rgb = rgb("E6E6E6")
    ya_.major_gridlines.format.line.width = Pt(0.75)
    axis_title(xa_, "częstotliwość [MHz]")
    axis_title(ya_, "|H| [dB]")
    px = 9.75
    stat(s, px, 2.2, 4.2, f"≤ {pl(d_pas, 1)} dB",
         "odchyłka w paśmie 0,75–2 MHz: na granicy odczytu", color=LG, big_size=34,
         h_big=0.65, h_small=0.6)
    stat(s, px, 3.55, 4.2, f"{pl(f6m, 2)} MHz",
         f"−6 dB na płytce, w modelu {pl(f6o, 2)} MHz; zbocze ≤ {pl(d_zb, 2)} dB",
         color=DG, big_size=34, h_big=0.65, h_small=0.6)
    stat(s, px, 4.9, 4.2, f"{pl(floor_db, 0)} dB",
         "tło od 5 MHz rośnie z częstotliwością: przenik, nie filtr", color=DR,
         big_size=34, h_big=0.65, h_small=0.6)
    footnote(s, px, 6.3, 4.2, 1.0, "PicoScope 5204, tryb widma, przemiatanie 1 Hz – 15 MHz; "
             "odczyt z nagrania ekranu, 0,11 dB na piksel. Tłumienie ≥ 50 dB na płytce "
             "niepotwierdzone.")
    notes(s,
          "Pomiar zrobiliśmy PicoScope: jego generator przemiatał sinus do 15 MHz, a "
          "analizator widma pokazywał oba kanały AWG. Wykres to różnica kanałów, czyli sama "
          "odpowiedź filtra. Szara krzywa to model wariantu v2. Zielone punkty: w paśmie do "
          "2 MHz kanały są równe z dokładnością do jednego piksela odczytu, około 0,1 dB. "
          f"Na zboczu pomiar zgadza się z modelem w granicach około 1 dB, a spadek o 6 dB "
          f"wypada przy {pl(f6m, 2)} MHz, w modelu przy {pl(f6o, 2)}. Powyżej 5 MHz odczyt "
          "przestaje mówić o filtrze: zatrzymuje się na tle około minus 15 dB, które dalej "
          "rośnie z częstotliwością, a model jest tam poniżej minus 58 dB. To wygląda na "
          "przenik sygnału wejściowego do kanału A, w module albo w przewodach. Dlatego "
          "tłumienia w paśmie zaporowym na płytce nie potwierdziliśmy; mamy je z modelu "
          "i symulacji.")

    # ============================================================ 13. wnioski
    s = new_slide(13, "WNIOSKI", "Filtr działa na płytce; pasmo zaporowe do sprawdzenia")
    cw2 = (XW - 0.25) / 2
    cols2 = [
        ("Pokazaliśmy", LG, TINT, [
            f"40 MS/s tylko przy II = 1; v2 zużywa {dsp[2]} z 220 DSP",
            "pięć wariantów bit w bit w C-sim, 11 z 11 mutantów wykrytych",
            "prototyp wirtualny: takty ±1, DSP jako górna granica",
            f"płytka: pasmo i zbocze do 5 MHz zgodne z modelem (≤ {pl(d_zb, 2)} dB)"]),
        ("Nie pokazaliśmy", DR, "F2F2F2", [
            "tłumienia ≥ 50 dB na płytce: pomiar z wyzerowanym CH2",
            "zgodności bit w bit na płytce: ILA i ila_compare.py",
            "LUT, FF, zegara i mocy: do przepisania z raportów",
            "raportów kosymulacji RTL w repozytorium"]),
    ]
    for k, (head, color, fill, items) in enumerate(cols2):
        x = X0 + k * (cw2 + 0.25)
        rect(s, x, 2.25, cw2, 3.45, fill=fill, name=f"Karta {head}")
        text(s, x + 0.35, 2.45, cw2 - 0.7, 0.45, head, size=20, bold=True, color=color,
             name=f"Nagłówek {head}")
        text(s, x + 0.35, 3.05, cw2 - 0.7, 2.55, items, size=16, after=10, spacing=1.05,
             bullets=color, name=f"Lista {head}")
    rect(s, X0, 5.95, XW, 0.95, fill=DG, name="Ramka wniosek")
    text(s, X0 + 0.35, 5.95, XW - 0.7, 0.95, [
        [("Na płytce: v2 ", {"bold": True}),
         (f"— 40 MS/s, {dsp[2]} DSP i 7,9 dB zapasu nad maską. Następny kandydat: "
          f"v3 ({dsp[3]} DSP, 1,7 dB zapasu).", {})]],
        size=17, color="FFFFFF", anchor="m", name="Wniosek")
    notes(s,
          "Podsumowując. Wymaganie przepustowości przesądza o architekturze: tylko potok "
          "z II równym 1 nadąża za ADC. Wariant v2 zajmuje 13 z 220 bloków DSP. Wszystkie "
          "warianty zgadzają się bit w bit z modelem w symulacji C, a testy wykrywają każdy "
          "z jedenastu wstawionych błędów. Prototyp wirtualny trafił z taktami, a liczbę DSP "
          "przeszacował, bo nie uwzględniał prostych stałych. Na płytce pasmo i zbocze "
          "zgadzają się z modelem. Czego nie pokazaliśmy: tłumienia w paśmie zaporowym na "
          "płytce, bo pomiar ogranicza przenik; zgodności bit w bit na płytce; liczby LUT, "
          "FF, zegara i mocy. Następny krok to pomiar przy wyzerowanym kanale 2, który "
          "rozdzieli przenik od filtra. Dziękujemy, chętnie odpowiemy na pytania.")

    # ---------------------------------------------------------------- metadane
    cp = prs.core_properties
    cp.title = "Filtr FIR w HLS na Eclypse Z7"
    cp.subject = "Projekt A2, ESL, AGH"
    cp.author = "Mateusz Polek, Jakub Sędłak, Wiktor Baran"
    cp.last_modified_by = "Mateusz Polek"
    cp.keywords = "FIR, HLS, Vitis, Eclypse Z7, Zmod"

    # notatki widoczne w widoku prezentera: wzorzec notatek w presentation.xml
    pres = prs.part._element
    if pres.find(qn("p:notesMasterIdLst")) is None:
        rid = prs.part.relate_to(prs.part.notes_master_part, RT.NOTES_MASTER)
        lst = etree.Element(qn("p:notesMasterIdLst"))
        etree.SubElement(lst, qn("p:notesMasterId")).set(qn("r:id"), rid)
        pres.find(qn("p:sldMasterIdLst")).addnext(lst)

    prs.save(OUT)
    return OUT


if __name__ == "__main__":
    print("zapisano", build())
