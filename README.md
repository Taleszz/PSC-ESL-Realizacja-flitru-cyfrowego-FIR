# A2 — filtr FIR w HLS dla Eclypse Z7 (Zmod Scope → FPGA → Zmod AWG)

Projekt z przedmiotu ESL, AGH 2026/27. Filtr dolnoprzepustowy FIR (K = 32,
40 MS/s) od modelu w Pythonie do bloku Vitis HLS, który zastępuje filtr w demo
Digilent „Low-Level Low-Pass Filter” na płytce Eclypse Z7.

* Raport: [`docs/raport.md`](docs/raport.md) (siedem części szkieletu L07),
  do oddania w PDF: [`docs/sprawozdanie-A2.pdf`](docs/sprawozdanie-A2.pdf) (`make pdf`)
* Prezentacja: [`docs/prezentacja-A2.pptx`](docs/prezentacja-A2.pptx) (`make slides`)
* Płytka: [`docs/integracja_eclypse.md`](docs/integracja_eclypse.md)
* Tabela wariantów: [`results/variants.md`](results/variants.md)

## Jak uruchomić

Wymagania: Python 3.10+ z pakietami z `requirements.txt`, g++ (C++14), make.
Do syntezy i kosymulacji: AMD Vitis 2026.1 (`vitis-run` w `PATH`).

```bash
pip install -r requirements.txt
make            # dane, testy, C-sim, testy mutacyjne, prototyp wirtualny, wykresy, tabela
make hls        # Vitis: csim, synteza, kosymulacja RTL, eksport z implementacją (v0..v4)
make table      # tabela wariantów z raportów Vitis -> results/ i docs/raport.md
make slides     # prezentacja na szablonie AGH -> docs/prezentacja-A2.pptx (python-pptx)
make pdf        # sprawozdanie -> docs/sprawozdanie-A2.pdf (Playwright, Chromium)
```

**Windows (bez make i basha):** te same zadania uruchamia `scripts/zadania.py`.
Wymaga Pythona i g++ z MSYS2 (`C:\msys64\ucrt64\bin` w `Path`); Vitis znajduje
sam albo z opcji `--vitis`.

```powershell
py -m pip install -r requirements.txt
py scripts\zadania.py test        # albo: csim, mutants, figures, table, slides, pdf, all
py scripts\zadania.py hls         # Vitis; --warianty 2 3, --kroki "csim csynth", --vitis <folder>
```

`make` nie wymaga Vitis: symulacja C kodu HLS działa na g++ z otwartymi
nagłówkami `ap_int` (`third_party/ap_types`, licencja Apache 2.0) i zastępczym
`hls_stream.h` (`hw/tb/shim/`). Vitis używa własnych nagłówków.

Pojedyncze kroki: `make test`, `make csim`, `make mutants`, `make vp`,
`make figures`. Jeden wariant w Vitis:
`cd build/hls && FIR_VARIANT=2 vitis-run --mode hls --tcl ../../hw/run_hls.tcl`
(`FIR_STEPS="csim csynth"` ogranicza kroki).

## Struktura

```
model/            specyfikacja, projekt współczynników, model float i bitowy,
                  wektory, testy (pytest), prototyp wirtualny (tlm.py)
hw/src/           kod HLS: fir.h (wspólne), fir_v0..v4.cpp (warianty),
                  coeffs_q15.h, coeffs_q11.h (WYGENEROWANE przez model/design.py)
hw/tb/            testbench C++ wspólny dla csim i cosim; dane generuje make data
hw/run_hls.tcl    skrypt Vitis 2026.1 dla jednego wariantu
scripts/          pomiary, wykresy, testy mutacyjne, parser raportów Vitis,
                  tabela wariantów, porównanie danych z ILA (płytka)
results/          tabela wariantów, wykresy, logi, raporty Vitis (po make hls)
docs/             raport, instrukcja integracji z płytką, prezentacja (szablon AGH w docs/prezentacja/)
third_party/      nagłówki ap_int (Xilinx, Apache 2.0) do lokalnej C-sim
```

## Warianty

| wariant | zmiana wobec poprzedniego | po co |
|---|---|---|
| v0 | 1 MAC, pętla po współczynnikach | punkt odniesienia |
| v1 | symetria współczynników: K/2 mnożeń | mniej mnożeń |
| v2 | potok funkcji z II = 1 | 40 MS/s przy 40 MHz — wariant na płytkę |
| v3 | współczynniki Q1.11 zamiast Q1.15 | węższe słowa, maska nadal spełniona |
| v4 | mnożenia w logice zamiast DSP | 0 DSP kosztem LUT |

## Powtarzalność

Ziarno wektorów: 2026 (`model/spec.py`). Wersje narzędzi i commit zapisuje
`make` w `results/logs/versions.txt`. Część zależną od Vitis odtwarza
`make hls table`; raporty Vitis są kopiowane do `results/hls/`.

## Użycie narzędzi AI

⟨Zespół: przeczytajcie, poprawcie i uzupełnijcie tę sekcję — deklaracja jest
warunkiem zaliczenia (§4.4).⟩

Używaliśmy modelu językowego **Claude (Anthropic)** w czacie claude.ai.
Model napisał pierwszą wersję: specyfikacji filtra, modelu referencyjnego,
wektorów i testów, kodu HLS wariantów v0–v4, testbencha, skryptów (Makefile,
Tcl, pomiary, wykresy, tabela, testy mutacyjne, porównanie z ILA), instrukcji
integracji z płytką i szkicu raportu. Sprawdził formaty danych i zegar demo
Digilent w jego źródłach na GitHubie. Uruchomił testy i symulację C na g++;
**nie uruchamiał Vitis ani Vivado i nie miał dostępu do płytki**.

Co zrobiliśmy sami i jak sprawdziliśmy kod z modelu ⟨do uzupełnienia⟩:

- [ ] przeliczyliśmy ręcznie wartości wektora ręcznego (skok 0,5) z tabeli współczynników
- [ ] przeczytaliśmy testy w `model/test_fir.py` i rozumiemy każdy komparator
- [ ] zapisaliśmy przewidywanie DSP i taktów przed syntezą i porównaliśmy z raportem (część 4 raportu)
- [ ] sprawdziliśmy dyrektywy i szerokości słów w `hw/src/fir_v*.cpp`
- [ ] uruchomiliśmy `make hls` (kosymulacja) i pokaz na płytce
- [ ] ⟨co jeszcze⟩

Ryzyko, którego jesteśmy świadomi: kod i testy pochodzą z tego samego źródła,
więc wspólne błędne rozumienie specyfikacji mogłoby przejść przez oba. Dlatego
wektor ręczny liczymy sami, maskę sprawdza niezależna biblioteka (scipy),
testy mutacyjne pokazują, że testy umieją nie przejść, a ostatecznym
sprawdzianem jest płytka.
