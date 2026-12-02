"""Sprawozdanie w PDF z docs/raport.md -> docs/sprawozdanie-A2.pdf.

Markdown -> HTML (python-markdown), rysunki (PNG, SVG) wklejone jako dane,
strona tytułowa, druk do PDF w Chromium (Playwright).
Treść jest tylko w docs/raport.md; tutaj jest wyłącznie skład.

Użycie: python scripts/sprawozdanie.py
Wymaga: pip install markdown playwright pypdf (i przeglądarki Playwright),
czcionek Caladea i Carlito (pakiet fonts-crosextra-caladea/carlito).
"""
import base64
import html
import re
import sys
import tempfile
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "raport.md"
OUT = ROOT / "docs" / "sprawozdanie-A2.pdf"

TYTUL = {
    "uczelnia": "Akademia Górniczo-Hutnicza im. Stanisława Staszica w Krakowie",
    "wydzial": "Wydział Informatyki, Elektroniki i Telekomunikacji",
    "przedmiot": "Projektowanie systemów cyfrowych przy pomocy języków wysokiego "
                 "poziomu (ESL)",
    "rodzaj": "Sprawozdanie z projektu · temat A2",
    "autorzy": [("Mateusz Polek", "Elektronika i Telekomunikacja"),
                ("Jakub Sędłak", "Elektronika"),
                ("Wiktor Baran", "Elektronika i Telekomunikacja")],
    "prowadzacy": "Szymon Mazurek",
    "rok": "Rok akademicki 2026/27, semestr zimowy",
    "miejsce": "Kraków, 30 listopada 2026",
}

CSS = """
@page { size: A4; margin: 20mm 19mm 18mm 19mm; }
:root { --dg: #166837; --ink: #1d1d1b; --mut: #5b5b57; --rule: #d9d9d4; --tint: #f1f6f2; }
html { font-family: 'Caladea', 'Liberation Serif', serif; font-size: 10.8pt; color: var(--ink);
       line-height: 1.45; -webkit-print-color-adjust: exact; print-color-adjust: exact;
       font-variant-ligatures: no-common-ligatures; }
body { margin: 0; hyphens: auto; }
h1, h2, h3, th, .meta, figcaption, table, .tytul { font-family: 'Carlito', 'Liberation Sans', sans-serif; }
h2 { font-size: 14pt; font-weight: 650; color: var(--dg); margin: 18pt 0 6pt;
     padding-bottom: 3pt; border-bottom: 1.2pt solid var(--dg); break-after: avoid; }
h3 { font-size: 11pt; font-weight: 650; margin: 12pt 0 4pt; break-after: avoid; }
p { margin: 0 0 6pt; text-align: justify; orphans: 3; widows: 3; }
ul, ol { margin: 0 0 6pt; padding-left: 15pt; }
li { margin-bottom: 2.5pt; text-align: justify; }
strong { font-weight: 700; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.3pt; background: #f2f2ef;
       padding: 0 2pt; border-radius: 2pt; hyphens: none; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 9pt; font-size: 8.8pt;
        line-height: 1.3; break-inside: auto; }
table.szeroka { font-size: 8pt; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { text-align: left; font-weight: 600; color: #fff; background: var(--dg);
     padding: 3pt 4pt; vertical-align: bottom; }
td { padding: 2.6pt 4pt; border-bottom: 0.6pt solid var(--rule); vertical-align: top; }
tbody tr:nth-child(even) td { background: #f8faf8; }
td code { font-size: 7.6pt; }
th code { font-size: 7.6pt; background: none; color: #fff; padding: 0; }
li { text-align: left; }
figure { margin: 6pt 0 10pt; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 92mm; }
figure img[src^="data:image/svg"] { width: 100%; max-height: none; }
figcaption { font-size: 8.8pt; color: var(--mut); margin-top: 3pt; }
.zrodla { font-size: 8.5pt; color: var(--mut); text-align: left; }
.streszczenie { background: var(--tint); border-left: 3pt solid var(--dg); padding: 8pt 10pt 4pt;
                margin-bottom: 10pt; }
.streszczenie h2 { border: 0; margin-top: 0; padding: 0; }
"""

TYTUL_CSS = """
@page { size: A4; margin: 0; }
html { font-family: 'Carlito', sans-serif; color: #1d1d1b; -webkit-print-color-adjust: exact; }
body { margin: 0; }
.tytul { height: 297mm; box-sizing: border-box; padding: 46mm 24mm 22mm; display: flex;
         flex-direction: column; position: relative; }
.pasek { position: absolute; left: 0; right: 0; top: 0; height: 6mm; background: #166837; }
.pasek::after { content: ''; position: absolute; left: 0; right: 0; top: 6mm; height: 1.6mm;
                background: #ac172b; }
.uczelnia { font-size: 11.5pt; font-weight: 600; line-height: 1.35; }
.wydzial { font-size: 10.5pt; color: #5b5b57; margin-top: 2mm; }
.przedmiot { margin-top: 34mm; font-size: 10.5pt; color: #166837; font-weight: 600;
             text-transform: uppercase; letter-spacing: 0.04em; line-height: 1.4; }
.rodzaj { margin-top: 3mm; font-size: 10.5pt; color: #5b5b57; }
h1 { font-size: 25pt; line-height: 1.18; font-weight: 700; margin: 9mm 0 0; }
.pod { font-size: 12pt; color: #5b5b57; margin-top: 5mm; line-height: 1.4; }
.dol { margin-top: auto; display: grid; grid-template-columns: 1fr 1fr; gap: 8mm;
       font-size: 10.5pt; line-height: 1.5; border-top: 0.8pt solid #d9d9d4; padding-top: 7mm; }
.etykieta { font-size: 8.5pt; color: #5b5b57; text-transform: uppercase;
            letter-spacing: 0.05em; margin-bottom: 1.5mm; }
.miejsce { margin-top: 10mm; font-size: 10pt; color: #5b5b57; }
"""


def data_uri(path):
    mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def body_html(md_text):
    # Bez tytułu i metryczki (są na stronie tytułowej)
    md_text = md_text[md_text.index("## Streszczenie"):]
    md_text = re.sub(r"<!-- (TABELA|VP):(START|END) -->\n?", "", md_text)
    h = markdown.markdown(md_text, extensions=["tables", "fenced_code", "sane_lists"])

    n = [0]

    def fig(m):
        alt = html.unescape(m.group("alt"))
        n[0] += 1
        p = (SRC.parent / m.group("src")).resolve()
        return (f'<figure><img src="{data_uri(p)}" alt="{html.escape(alt)}">'
                f'<figcaption>Rys. {n[0]}. {html.escape(alt)}</figcaption></figure>')
    h = re.sub(r'<p><img alt="(?P<alt>[^"]*)" src="(?P<src>[^"]*)" ?/?></p>', fig, h)
    # Szerokie tabele (dużo kolumn) mniejszym stopniem
    h = re.sub(r"<table>(\s*<thead>\s*<tr>(?:\s*<th[^>]*>.*?</th>){8,})",
               r'<table class="szeroka">\1', h, flags=re.S)
    # Przypisy pod tabelą wyników
    h = re.sub(r"<p>(Źródła:|„≈”|Pominięte kolumny)", r'<p class="zrodla">\1', h)
    # Polska typografia: twarde spacje po jednoliterowych spójnikach i wokół „=”
    h = re.sub(r"(?<=[\s(>])([aiouwzAIOUWZ]) (?=[^\s<])", "\\1\u00a0", h)
    h = re.sub(r"(?<=[\w)\]]) ([=≈≤≥<>×]) (?=[\w(\[−+])", "\u00a0\\1\u00a0", h)
    h = re.sub(r"(?<=[≈≤≥]) (?=\d)", "\u00a0", h)
    # Streszczenie w ramce
    i = h.index("<h2>1.")
    h = '<div class="streszczenie">' + h[:i] + "</div>" + h[i:]
    return h


def title_html():
    t = TYTUL
    md = SRC.read_text(encoding="utf-8")
    tytul = md.splitlines()[0].lstrip("# ").strip()
    aut = "".join(f"<div style='margin-bottom:1.5mm'><b>{a}</b>"
                  + (f"<br><span style='color:#5b5b57'>{k}</span>" if k else "") + "</div>"
                  for a, k in t["autorzy"])
    return f"""<!doctype html><html lang="pl"><head><meta charset="utf-8">
<style>{TYTUL_CSS}</style></head><body><div class="tytul">
<div class="pasek"></div>
<div class="uczelnia">{t['uczelnia']}</div><div class="wydzial">{t['wydzial']}</div>
<div class="przedmiot">{t['przedmiot']}</div><div class="rodzaj">{t['rodzaj']}</div>
<h1>{html.escape(tytul)}</h1>
<div class="pod">Pięć wariantów w Vitis HLS 2026.1, prototyp wirtualny wobec syntezy
i pomiar na płytce Eclypse Z7 (Zmod Scope, Zmod AWG)</div>
<div class="dol"><div><div class="etykieta">Autorzy</div>{aut}</div>
<div><div class="etykieta">Prowadzący projekt</div><b>{t['prowadzacy']}</b>
<div class="miejsce">{t['rok']}<br>{t['miejsce']}</div></div></div>
</div></body></html>"""


def main():
    md = SRC.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        body = body_html(md)
        doc = (f'<!doctype html><html lang="pl"><head><meta charset="utf-8">'
               f"<style>{CSS}</style></head><body>{body}</body></html>")
        (tmp / "tresc.html").write_text(doc, encoding="utf-8")
        (tmp / "tytul.html").write_text(title_html(), encoding="utf-8")
        stopka = ('<div style="font-family:Carlito,sans-serif;font-size:8pt;color:#5b5b57;'
                  'width:100%;padding:0 19mm;display:flex;justify-content:space-between">'
                  '<span>Projekt A2 · filtr FIR w HLS na Eclypse Z7</span>'
                  '<span><span class="pageNumber"></span> / <span class="totalPages"></span>'
                  '</span></div>')
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto((tmp / "tytul.html").as_uri())
            pg.pdf(path=str(tmp / "tytul.pdf"), format="A4", print_background=True)
            pg.goto((tmp / "tresc.html").as_uri())
            pg.wait_for_timeout(300)
            pg.pdf(path=str(tmp / "tresc.pdf"), format="A4", print_background=True,
                   display_header_footer=True, header_template="<span></span>",
                   footer_template=stopka, prefer_css_page_size=True)
            b.close()
        w = PdfWriter()
        for part in ("tytul.pdf", "tresc.pdf"):
            for page in PdfReader(str(tmp / part)).pages:
                w.add_page(page)
        w.add_metadata({"/Title": md.splitlines()[0].lstrip("# ").strip(),
                        "/Author": ", ".join(a for a, _ in TYTUL["autorzy"]),
                        "/Subject": "ESL, projekt A2, AGH 2026/27"})
        with open(OUT, "wb") as f:
            w.write(f)
    print(f"zapisano {OUT.relative_to(ROOT)} ({len(PdfReader(str(OUT)).pages)} stron)")


if __name__ == "__main__":
    sys.exit(main())
