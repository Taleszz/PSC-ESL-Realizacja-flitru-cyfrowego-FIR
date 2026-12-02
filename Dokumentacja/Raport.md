# Filtr FIR w HLS dla toru Zmod Scope → FPGA → Zmod AWG

Projekt A2 · Projektowanie systemów cyfrowych przy pomocy języków wysokiego
poziomu (ESL) · AGH, 2026/27, sem. zimowy · prowadzący projekt: Szymon Mazurek

Autorzy: Mateusz Polek (Elektronika i Telekomunikacja), Jakub Sędłak
(Elektronika), Wiktor Baran (Elektronika i Telekomunikacja) · wersja do oceny: tag `final`

## Streszczenie

Zaprojektowaliśmy dolnoprzepustowy filtr FIR (K = 32, pasmo 0–2 MHz,
tłumienie ≥ 50 dB od 7 MHz) dla toru ADC → FPGA → DAC na płytce Eclypse Z7
i opisaliśmy go w Vitis HLS 2026.1 w pięciu wariantach, każdy jedną zmianą
wobec poprzedniego. Wymaganie przepustowości — każda próbka z ADC, 40 MS/s przy
zegarze 40 MHz — spełniają tylko warianty z potokiem II = 1 (v2–v4). Na płytkę
poszedł v2: 13 DSP (6 % układu) i największy zapas tłumienia (57,9 dB wobec
50 dB maski).

Wszystkie warianty są bit w bit zgodne z modelem bitowym w symulacji C
(25 090 słów), a testy odrzucają 11 z 11 celowo wstawionych błędów. Prototyp
wirtualny przewidział liczbę taktów z dokładnością do 1 taktu i trafił z DSP
dla v0, v1 i v4; w v2 i v3 synteza zużyła mniej DSP (13 i 10 zamiast 16), bo
mnożenia przez stałe będące sumą dwóch potęg dwójki HLS zrobił w logice.

Na płytce v2 działa w torze demo Digilent. Pasmo przepustowe zgadza się
z modelem w granicach rozdzielczości odczytu (0,1 dB), zbocze do 4,75 MHz
w granicach 1,03 dB, a częstotliwość −6 dB to 4,03 MHz (model: 3,99 MHz).
**Tłumienia w paśmie zaporowym na płytce nie potwierdziliśmy:** powyżej 5 MHz
odczyt zatrzymuje się na tle ok. −15 dB, które rośnie z częstotliwością i nie
podąża za filtrem — najpewniej przenik w torze analogowym albo pomiarowym.

| | wynik | skąd |
|---|---|---|
| przepustowość | 40 MS/s (1 takt/próbkę) w v2–v4; v0: 0,98, v1: 1,60 MS/s | raport syntezy Vitis |
| zasoby v2 | 13 DSP z 220 | raport syntezy Vitis |
| kod HLS wobec modelu | bit w bit, 25 090 słów, 5 wariantów | C-sim (`make csim`) |
| czy testy umieją nie przejść | 11 z 11 mutantów odrzuconych | `make mutants` |
| płytka: pasmo i zbocze | ≤ 0,10 dB i ≤ 1,03 dB od modelu | PicoScope, §5 |
| płytka: pasmo zaporowe | niepotwierdzone (tło −15 dB) | PicoScope, §5, §7 |

## 1. Specyfikacja i kryteria

**Funkcja.** Filtr dolnoprzepustowy FIR w torze demo Digilent na płytce
Eclypse Z7 (Zynq-7020): sygnał z Zmod Scope (ADC 14 bitów) → filtr w logice
programowalnej → Zmod AWG (DAC 14 bitów). Zadanie filtra: przepuścić sygnał do
2 MHz i stłumić zakłócenia od 7 MHz w górę, np. 1 MHz + zakłócenie 10 MHz.

**Interfejsy.** Wejście i wyjście: AXI4-Stream, słowo 32 bity jak w kontrolerach
Zmod (CH1 = [31:16], CH2 = [15:0]). Na wyjściu CH1 = wynik filtra, CH2 = próbka
wejściowa (pętla zwrotna do pomiaru charakterystyki, jak w demo Digilent).

| parametr | wartość | skąd |
|---|---|---|
| częstotliwość próbkowania | 40 MS/s | ustawienie demo Digilent |
| zegar bloku na płytce | 40 MHz (`clk_wiz_0/clk_out1`) | `design_1.tcl` demo |
| zegar docelowy syntezy HLS | 100 MHz | zapas wobec 40 MHz |
| próbka wejścia i wyjścia | Q1.13 (14 bitów ze znakiem) | rozdzielczość ADC i DAC |
| liczba współczynników | K = 32 (symetryczne, typ II) | karta A2: K = 16–32 |
| pasmo przepustowe | 0–2 MHz, zafalowania ≤ 0,1 dB | wybór zespołu |
| pasmo zaporowe | od 7 MHz, tłumienie ≥ 50 dB | wybór zespołu |
| budżet zasobów | Zynq-7020: 220 DSP, 53 200 LUT, 106 400 FF, 140 BRAM36 | układ |

**Kryteria w kolejności ważności** (L01):

1. **Poprawność:** układ bit w bit z modelem bitowym; filtr spełnia maskę.
2. **Przepustowość:** ≥ 40 MS/s przy 40 MHz, czyli 1 takt na próbkę.
   W oryginalnym demo filtr dostaje co 40. próbkę (1 MS/s, bez filtru
   antyaliasingowego); my przetwarzamy każdą.
3. **Zasoby:** DSP, potem LUT i FF.
4. **Opóźnienie:** takty od próbki wejściowej do wyjściowej.

**Punkt odniesienia:** wariant 0 — jedna jednostka MAC, ok. K taktów na próbkę.

## 2. Model referencyjny i testy

**Współczynniki** projektuje `model/design.py` (metoda okien, okno Hamminga,
odcięcie 4 MHz) i ten sam skrypt generuje nagłówki C++ `hw/src/coeffs_*.h`;
test `test_naglowki_cpp_aktualne` pilnuje, żeby się nie rozjechały.
Kwantyzacja: zaokrąglenie do siatki, a potem poprawka środkowej pary tak, żeby
suma była równa dokładnie 2^F (wzmocnienie DC = 1, symetria zachowana).

| | zafalowania 0–2 MHz | tłumienie od 7 MHz | Σ\|h\| |
|---|---|---|---|
| projekt float | 0,066 dB | 57,9 dB | 1,327 |
| Q1.15 (v0–v2) | 0,067 dB | 57,9 dB | 1,327 |
| Q1.11 (v3, v4) | 0,070 dB | 51,7 dB | 1,326 |

**Model** (`model/fir_model.py`) jest zapisany wprost z definicji
y[n] = Σ h[k]·x[n−k], na liczbach całkowitych Pythona, w dwóch wersjach:
float i bitowej (akumulator → zaokrąglenie „połówka w górę” → nasycenie do
14 bitów).

**Pary porównań** — jedna definicja „tego samego” na każdą parę:

| para | komparator | uzasadnienie |
|---|---|---|
| model bitowy ↔ float ze współczynnikami skwantowanymi | \|Δy\| ≤ ε = Δout/2 = 2⁻¹⁴ (0,5 LSB) | wejścia i współczynniki leżą na siatkach, wynik mieści się w formacie: zostaje tylko zaokrąglenie wyjścia |
| model bitowy ↔ float z projektu (współczynniki niezaokrąglone) | \|Δy\| ≤ 0,5 LSB + max\|x\|·Σ\|h − q/2^F\| = 2,16 LSB (Q1.15), 23,6 LSB (Q1.11) | ograniczenie z formatu współczynników, nie dobrane do wyniku |
| C-sim (i RTL w Vitis) ↔ model bitowy | bit w bit | ta sama arytmetyka całkowita |
| v1 ↔ v0, v2 ↔ v1 (zmiany struktury) | bit w bit | przez wspólny wzorzec Q1.15 |
| v3 ↔ float, v3 ↔ nowy model bitowy (zmiana liczb) | maska + ograniczenie z formatu; bit w bit z wzorcem Q1.11 | §4 |
| płytka ↔ model (charakterystyka) | \|H\| z ilorazu kanałów AWG CH1/CH2 wobec \|H\| modelu, w granicach rozdzielczości odczytu | tor analogowy wspólny dla obu kanałów się znosi (§5) |

**Wektory** (`model/vectors.py`, ziarno 2026):

* **policzony ręcznie:** skok 0,5 (4096). Dla Q1.15: y[n] = round(S_n/8), gdzie
  S_n to suma pierwszych n+1 współczynników: −2, 0, **10** (remis 9,5 —
  sprawdza tryb zaokrąglenia), 26, 47, …, a od n = 31 dokładnie 4096
  (suma współczynników = 2¹⁵). Wartości są wpisane w teście jako stałe
  policzone z tabeli współczynników, a nie wzięte z modelu.
* **brzegowe (10):** impuls +max i −min (kolejność współczynników), skok do
  +max i −min (przeregulowanie 6,7 % → nasycenie), najgorszy przypadek
  akumulatora dodatni i ujemny (x = znak(h)·max, |acc| = Σ|h|·max > max),
  Nyquist ±max (typ II ma zero w fs/2, więc wynik dokładnie 0), zera,
  drobne wartości ±4 LSB, długi ciąg 2000 próbek maksimum;
* **losowe:** 10 000 próbek w zakresie ±6171 (tam wynik float mieści się
  w formacie) i 10 000 w pełnym zakresie;
* **sinusy:** 1 MHz, 10 MHz i 1 MHz + 10 MHz.

Przed każdym wektorem strumień ma K − 1 zer: po nich stan filtra jest identyczny
ze stanem po resecie (FIR pamięta tylko K − 1 próbek). W trybie filtra (pytest)
każdy wektor to osobny proces, czyli prawdziwy reset.

**Testy** (`model/test_fir.py`) są sparametryzowane implementacją: model bitowy
Q1.15 i Q1.11 oraz C-sim każdego wariantu przechodzą te same testy własności
(ręczny, impuls, nasycenie, Nyquist, zera, sinusy), a C-sim dodatkowo
bit w bit na wszystkich 16 wektorach. Liczba wyników jest sprawdzana zawsze:
pusty wynik nie przejdzie.

## 3. Architektura

![Tor sygnału na płytce: ADC → filtr HLS → DAC; PicoScope jako generator i analizator widma](rys/tor_sygnalu.svg)

Wnętrze bloku (`hw/src/fir_v*.cpp`, wspólne `hw/src/fir.h`):

* rejestr przesuwny K próbek Q1.13 w przerzutnikach (`ARRAY_PARTITION complete`),
* współczynniki jako stała tablica `H[K]` (ROM albo stałe po rozwinięciu),
* od v1: sumator wstępny pary próbek (15 bitów) i K/2 = 16 mnożeń,
* akumulator **35 bitów** (Q1.15) i **31 bitów** (Q1.11) z ogólnego wzoru L03:
  14 + 16 + ⌈log₂ 32⌉ = 35. Z najgorszego przypadku wystarcza 30 bitów:
  Σ|q|·2¹³ = 356 253 696 < 2²⁹. Test mutacyjny to potwierdza w obie strony:
  akumulator 30-bitowy przechodzi wszystkie testy, 29-bitowy jest odrzucany
  (`results/mutanty.md`). Zostawiamy 35 bitów: DSP48E1 ma akumulator 48-bitowy,
  więc węższy nic nie oszczędza w DSP,
* wynik: (acc + 2^(F−1)) >> F, nasycenie do [−8192, 8191], pakowanie do słowa
  AXI4-Stream razem z pętlą zwrotną wejścia,
* protokół bloku `ap_ctrl_hs` (kosymulacja działa dla każdego II); na płytce
  `ap_start` z interfejsu `ap_ctrl` podłączony do stałej 1.

Połączenia w block design, które zadziałały na płytce: dodatek A
i `docs/integracja_eclypse.md`.

## 4. Zbadane warianty

Każdy wariant to jedna decyzja projektowa wobec poprzedniego (osobny commit):

| wariant | commit | zmiana | wąskie gardło, na które działa | przewidywanie przed syntezą |
|---|---|---|---|---|
| v0 | 4b95a2d | 1 MAC, pętla po współczynnikach z II = 1 | — (odniesienie) | 1 DSP, ≈ 40 taktów/próbkę |
| v1 | a89f4e9 | symetria: para próbek sumowana przed mnożeniem | liczba mnożeń (K → K/2) | 1 DSP, ≈ 24 takty |
| v2 | 358a2fd | `PIPELINE II=1` całej funkcji (rozwija pętle) | przepustowość: 1 próbka/takt | 16 DSP, II = 1, opóźnienie ≈ 8 |
| v3 | 925dbab | współczynniki Q1.11 zamiast Q1.15 | szerokość słów | DSP bez zmian (15×12 mieści się w DSP48E1 25×18), mniej FF/LUT |
| v4 | d3f0385 | mnożenia w logice (`BIND_OP impl=fabric`) | zużycie DSP | 0 DSP, ok. +1000–2000 LUT |

Q1.11 to najwęższy format Q1.x, który trzyma maskę: 12 bitów daje 51,7 dB,
11 bitów już tylko 45,0 dB.

![Tłumienie w funkcji szerokości współczynników](../results/figures/szerokosc_wspolczynnikow.png)

**Rozważane i odrzucone:**

* **P jednostek MAC z II > 1** (np. 4 MAC, 4 takty/próbkę): każdy wariant
  z II > 1 przy 40 MHz daje mniej niż 40 MS/s, więc na płytce odpada
  bez syntezy. Prototyp wirtualny pokazuje to samo dla v0 i v1.
* **Podwójny zegar** (80 MHz, II = 2, 8 DSP): oszczędza 8 z 220 DSP, ale wymaga
  przejścia między domenami zegara i FIFO na wejściu i wyjściu. Ryzyko większe
  niż zysk.
* **Ten sam tor co Digilent** (co 40. próbka): v0 by się prawie zmieścił, ale
  filtr pracowałby na 1 MS/s bez filtru antyaliasingowego. Nie spełnia
  wymagania z części 1.

### Przewidywania wobec syntezy

Przewidywania prototypu wirtualnego (`model/tlm.py`, commit 43cea19) zostały
zapisane przed syntezą; liczby z syntezy pochodzą z raportów Vitis 2026.1
(`results/hls_measured.csv`).

<!-- VP:START -->
| wariant | takty/próbkę: przewidziane | z syntezy | DSP: przewidziane | z syntezy | ocena |
|---|---|---|---|---|---|
| v0 | 40 | 41 | 1 | 1 | zgodne |
| v1 | 24 | 25 | 1 | 1 | zgodne |
| v2 | 1 | 1 | 16 | 13 | rozbieżność, wyjaśniona w części 4 |
| v3 | 1 | 1 | 16 | 10 | rozbieżność, wyjaśniona w części 4 |
| v4 | 1 | 1 | 0 | 0 | zgodne |
<!-- VP:END -->

**Takty: przewidywanie trafione z dokładnością do 1 taktu.** v0 ma 41 taktów
zamiast 40, v1 — 25 zamiast 24. Model kosztu zakładał stały narzut 8 taktów
(wczytanie próbki, potok mnożarki, zaokrąglenie, zapis) poza pętlą MAC
o II = 1; synteza ma 9. Różnica to 2,5 % i 4 %, a wniosek się nie zmienia:
v0 i v1 nie nadążają za ADC.

**DSP: model kosztu był górnym ograniczeniem.** Model liczył jeden DSP48E1 na
każde z 16 mnożeń (suma pary próbek × współczynnik). Współczynniki są
stałymi, a mnożenie przez stałą, która jest sumą albo różnicą dwóch potęg
dwójki, to jedno dodawanie przesuniętych słów — HLS robi je w logice, bez DSP.
W Q1.15 są dokładnie trzy takie współczynniki (|h| = 17, 20, 129) i synteza
zużyła o 3 DSP mniej (13). W Q1.11 jest ich siedem (1, 1, 5, 6, 8, 8, 10;
±1 i ±8 to same przesunięcia), a synteza zużyła o 6 DSP mniej (10). Reguła
„najwyżej dwie potęgi dwójki → logika” tłumaczy więc v2 dokładnie, a v3
z dokładnością do jednego DSP. Które mnożenia naprawdę trafiły do logiki,
pokazuje sekcja *Bind Op* raportu syntezy (`csynth.rpt`), której nie
dołączyliśmy do repozytorium — reguła jest naszym wnioskiem z liczby DSP.

Najciekawsza rozbieżność dotyczy v3: przewidywaliśmy, że węższe
współczynniki nie zmienią liczby DSP (15×12 bitów i tak mieści się w jednym
DSP48E1). Liczba DSP spadła, ale nie przez węższe słowo, tylko przez mniejsze
wartości stałych. W v4 przewidywanie było trafne: 0 DSP.

**Wybór wariantu na płytkę.** Przepustowość odrzuca v0 i v1 (0,98
i 1,60 MS/s). v2, v3 i v4 spełniają maskę w modelu i w C-sim (57,9; 51,7;
51,7 dB wobec 50 dB). Według kryterium DSP najtańszy jest v4 (0 DSP), ale jego
kosztu w LUT nie odczytaliśmy z raportu, a v3 i v4 mają tylko 1,7 dB zapasu
nad maską. Na płytkę poszedł v2: 13 z 220 DSP to 6 % układu, a zapas
tłumienia jest największy (7,9 dB). Gdyby DSP były potrzebne innym blokom,
następny w kolejce jest v3 (10 DSP).

## 5. Dowody weryfikacji

**Model wobec float.** `test_model_bitowy_wobec_float` przechodzi dla obu formatów
współczynników z komparatorem ε = 0,5 LSB na 6 wektorach w zakresie bez nasycenia,
w tym 10 000 próbkach losowych (ziarno 2026). Wobec projektu float
z niezaokrąglonymi współczynnikami największy błąd to 1,04 LSB (Q1.15,
ograniczenie z formatu 2,16 LSB) i 11,03 LSB (Q1.11, ograniczenie 23,6 LSB).

**C-sim (piętro kodu HLS).** `tb_fir` w trybie samosprawdzającym przechodzi
na C-sim wszystkich pięciu wariantów, bit w bit wobec modelu bitowego, dla
25 090 słów: 20 000 próbek losowych (ziarno 2026), wektora ręcznego,
10 brzegowych i 3 sinusów; sprawdza też wyzerowane bity [17:16] i pętlę zwrotną
CH2 w każdym słowie (`results/logs/csim_v*.log`). Te same warianty przechodzą
testy pytest z wektorami jako osobnymi procesami (`results/logs/pytest.log`).

Według reguły trzech: 10 000 losowych próbek bez błędu wyklucza (z ufnością
95 %) błędy dotyczące więcej niż 3·10⁻⁴ próbek. Rzadszych nie wyklucza — od tego
są wektory brzegowe. Przykład z tego projektu: 10 000 losowych próbek w pełnym
zakresie **ani razu** nie doprowadziło do nasycenia ani remisu w zaokrągleniu
(akumulator doszedł do 62 % najgorszego przypadku). Dwa mutanty — brak nasycenia
i akumulator 29-bitowy — wykryły wyłącznie wektory brzegowe.

**Czy testy umieją nie przejść?** Testy mutacyjne (`make mutants`,
`results/mutanty.md`): 11 z 11 celowo wstawionych błędów odrzuconych
(obcięcie zamiast zaokrąglenia, remis w dół, brak nasycenia, za wąski
akumulator, przesunięte współczynniki, dwa błędy symetrii, brak `static`,
złe bity CH1, brak pętli zwrotnej, złe współczynniki w v3). Mutant równoważny
(akumulator 30 bitów) przeżywa, zgodnie z rachunkiem z części 3.

**RTL (Vitis 2026.1).** Skrypt `hw/run_hls.tcl` wykonuje dla każdego wariantu
po kolei C-sim, syntezę, kosymulację RTL z tym samym testbenchem
samosprawdzającym i eksport IP; błąd kosymulacji przerywa skrypt przed
eksportem. IP v2 użyte na płytce pochodzi z tego eksportu. Raportów
kosymulacji (`fir_cosim.rpt`) nie skopiowaliśmy do repozytorium, dlatego
w tabeli wyników kolumna „RTL” jest pusta, a to zdanie jest słabsze niż
dowód z raportu.

### Płytka: pomiar charakterystyki

**Układ pomiarowy.** Generator PicoScope 5204 przemiata sinus od 1 Hz do
15 MHz na wejście CH1 Zmod Scope (złącze ZMOD A, zakres ±1 V). Wyjścia Zmod
AWG (ZMOD B, zakres ±1,25 V) idą do oscyloskopu w trybie analizatora widma:
kanał A = CH1 (wyjście filtra), kanał B = CH2 (ta sama próbka wejściowa bez
filtru, pętla zwrotna). Odpowiedź filtra to |H| = A − B [dB]: wzmocnienie
toru analogowego, opadanie przetwornika DAC (sinc) i pasmo wzmacniaczy Zmod są
wspólne dla obu kanałów i się znoszą. Na płytce pracował wariant v2.

**Odczyt.** Ekran PicoScope nagraliśmy podczas przemiatania;
`scripts/picoscope_wideo.py` odczytuje z każdej klatki obwiednię śladu każdego
kanału, przelicza piksele na MHz i dBu ze skali osi (0,11 dB i 0,012 MHz na
piksel), odejmuje stałe prążki i w przedziałach po 0,25 MHz bierze maksimum
(jak *peak hold*). Liczby niżej liczy `scripts/plytka_podsumowanie.py`
(`results/plytka_picoscope.md`).

![Charakterystyka na płytce wobec modelu](../results/figures/charakterystyka_picoscope.png)

| wielkość | płytka | model |
|---|---|---|
| \|H\| w paśmie 0,75–2 MHz | −0,11 … 0,00 dB | −0,03 … 0,00 dB |
| największa odchyłka od modelu, 0,75–2 MHz | 0,10 dB (1 piksel) | — |
| największa odchyłka od modelu, 2–4,75 MHz | 1,03 dB (średnio 0,23 dB) | — |
| częstotliwość −3 dB | 3,50 MHz | 3,47 MHz |
| częstotliwość −6 dB | 4,03 MHz | 3,99 MHz |
| \|H\| od 7 MHz | −20,3 dB przy 7,1 MHz … −2,8 dB przy 14,9 MHz | ≤ −58,1 dB |

**Pasmo przepustowe i zbocze zgadzają się z modelem.** Do 2 MHz kanały A i B
są równe w granicach jednego piksela (0,1 dB), czyli wymaganie zafalowań
≤ 0,1 dB jest na granicy rozdzielczości tej metody — ani potwierdzone, ani
podważone. Na zboczu odchyłka nie przekracza 1,03 dB, a częstotliwości −3 dB
i −6 dB różnią się od modelu o 0,03–0,04 MHz, czyli mniej niż jedna szósta
przedziału odczytu.

**Powyżej 5 MHz odczyt mierzy tło, nie filtr.** Od 5,1 do 6,1 MHz |H| stoi na
ok. −15 dB (mediana −15,1 dB), choć model spada tam od −19 do −53 dB, a dalej
rośnie aż do −3 dB przy 15 MHz, choć model przez całe pasmo zaporowe zostaje
poniżej −58 dB. Poziom niezależny od filtra i rosnący z częstotliwością
wskazuje na przenik sygnału wejściowego do kanału A (sprzężenie rośnie
z częstotliwością, np. pojemnościowe) — w Zmod AWG między CH2 a CH1 albo
w przewodach pomiarowych. Tego samego tła potrzeba, żeby wyjaśnić koniec
zbocza: suma mocy modelu i tła −15,1 dB daje −8,2 / −10,2 / −12,1 dB przy
4,375 / 4,625 / 4,875 MHz wobec zmierzonych −8,7 / −10,9 / −12,6 dB, a sam
model −9,2 / −11,9 / −15,2 dB. Hipotezy o przeniku nie sprawdziliśmy osobnym
pomiarem (§7).

**Czego ten pomiar nie dowodzi.** Nie mówi nic o tłumieniu w paśmie
zaporowym (≥ 50 dB) ani o zgodności bit w bit na płytce. Dowód bit w bit
z ILA (`scripts/ila_compare.py`, `docs/integracja_eclypse.md` §6) jest
przygotowany, ale nie został wykonany.

## 6. Wyniki wobec odniesienia

<!-- TABELA:START -->
| wariant | jedna zmiana | C-sim | DSP | takty/próbkę | MS/s przy 40 MHz | opóźnienie [takty] | tłumienie [dB] | max błąd wobec float [LSB] |
|---|---|---|---|---|---|---|---|---|
| v0 (odn.) | 1 MAC, potok po współczynnikach (odniesienie) | bit w bit, 25 090 słów | 1 | 41 | 0,98 | ≈39 | 58,1 | 1,04 |
| v1 | symetria: K/2 mnożeń | bit w bit, 25 090 słów | 1 | 25 | 1,60 | ≈23 | 58,1 | 1,04 |
| v2 | potok funkcji II = 1 | bit w bit, 25 090 słów | 13 | 1 | 40,00 | ≈8 | 58,1 | 1,04 |
| v3 | współczynniki Q1.11 zamiast Q1.15 | bit w bit, 25 090 słów | 10 | 1 | 40,00 | ≈8 | 51,8 | 11,03 |
| v4 | mnożenia w logice (BIND_OP fabric) | bit w bit, 25 090 słów | 0 | 1 | 40,00 | ≈8 | 51,8 | 11,03 |


Źródła: C-sim — `make csim` (g++, wzorzec z modelu bitowego); RTL, zasoby, fclk, takty i opóźnienie — `make hls` (Vitis 2026.1: kosymulacja, a zasoby i zegar po implementacji, jeśli eksport impl się wykonał, inaczej szacunek syntezy HLS); tłumienie i błąd — `scripts/measure.py` na C-sim (tłumienie: najgorszy z 26 tonów od 7 MHz; błąd: 10 000 próbek losowych, wobec filtra float z niezaokrąglonymi współczynnikami).

„≈” = przewidywanie prototypu wirtualnego (`make vp`) tam, gdzie w results/hls_measured.csv nie ma liczby z Vitis; „—” = brak pomiaru.

Pominięte kolumny bez żadnego pomiaru: RTL (kosym.), LUT, FF, BRAM, fclk [MHz], energia/próbkę [nJ]; pełna tabela: `results/variants.md`.
<!-- TABELA:END -->

**v2 wobec odniesienia v0:** 41 razy większa przepustowość (40 zamiast
0,98 MS/s) za 13 razy więcej DSP (13 zamiast 1), czyli ok. 3 razy więcej
próbek na sekundę na jeden DSP. Opóźnienie przewidziane: ≈ 8 taktów zamiast
≈ 39 (200 ns zamiast ok. 1 µs przy 40 MHz); z raportu syntezy go nie
przepisaliśmy. Dokładność jest ta sama, bo v0–v2 dają bit w bit ten sam
wynik.

![Przepustowość wariantów](../results/figures/przepustowosc.png)

![Charakterystyka: model i C-sim](../results/figures/charakterystyka.png)

![Sygnał 1 MHz + 10 MHz](../results/figures/sygnal.png)

**Prototyp wirtualny** (`model/tlm.py`, `results/tlm.md`) — model kosztu jak
FilterTLM z L07, z dwoma scenariuszami:

* **strumień z ADC** (1 słowo na takt przy 40 MHz): v0 ≈ 1,0 MS/s, v1 ≈ 1,7 MS/s,
  v2–v4 40 MS/s. Tylko II = 1 spełnia wymaganie; synteza to potwierdziła
  (0,98 i 1,60 MS/s dla v0 i v1).
* **host z blokami 1024 próbek przez DMA:** dla v0 i v1 o czasie decydują
  obliczenia (95 % i 92 % czasu w akceleratorze). Od v2 akcelerator liczy próbkę
  w takcie: bez nakładania 2 z 3 taktów zajmuje transfer, a z nakładaniem
  transfer i obliczenia się równoważą (1,04 taktu/próbkę). Dalsze
  zrównoleglanie filtra nic nie da bez szerszej magistrali.

## 7. Ograniczenia i dalsze kroki

Wyniki obowiązują przy następujących założeniach i brakach:

* **Pasmo zaporowe na płytce niepotwierdzone.** Tłumienie ≥ 50 dB jest
  pokazane na modelu i C-sim (58,1 dB dla v2), na płytce odczyt kończy się na
  tle −15 dB (§5). Rozstrzygnięcie: zmierzyć kanał A przy wyzerowanej pętli
  zwrotnej (bity [15:0] = 0) i osobno przy wyjściu filtra = 0 — co zostanie,
  to przenik, a nie filtr; przewody ekranowane zamiast bananowych; pojedyncze
  tony z uśrednianiem FFT zamiast przemiatania.
* **Brak dowodu bit w bit na płytce (ILA).** Z licencją Vivado BASIC działa
  zwykłe ILA (≤ 5 sond × 1024 bity); instrukcja i skrypt porównania są gotowe.
* **Brak liczb z raportów Vitis i Vivado:** LUT, FF, osiągnięty zegar,
  opóźnienie i moc nie zostały przepisane, więc kolumny są puste, a opóźnienie
  w tabeli to przewidywanie (≈). Do uzupełnienia: `make hls table` na
  komputerze z Vitis kopiuje raporty do `results/hls/`.
* **Metoda odczytu z nagrania ekranu:** rozdzielczość 0,11 dB i 0,012 MHz na
  piksel; przedziały 0,25 MHz z maksimum przesuwają odczyt na stromym zboczu
  w stronę mniejszego tłumienia (nachylenie modelu przy 4,6 MHz to ok.
  11 dB/MHz, więc pół przedziału to do ok. 1,4 dB). Pojedyncze wartości
  odstające (7,4 i 14,4 MHz) to artefakty klatek.
* **Tor analogowy:** szum ADC (14 bitów), opadanie DAC (−0,9 dB przy 10 MHz
  z samego podtrzymania) i pasmo wzmacniaczy Zmod — wejście B spada z +0,7 dBu
  przy 0,9 MHz do −5,9 dBu przy 14,9 MHz. Iloraz A/B to znosi, ale nie szum
  ani przenik.
* **Dwa dolne bity kalibracji** z kontrolera Zmod Scope są odrzucane (obcięcie
  do 14 bitów), tak jak AWG odrzuca je na wyjściu.
* **Format współczynników marnuje 2 bity:** |h| < 0,2, a Q1.15 obejmuje ±1.
  Skalowanie (np. Q−1.17 w 16 bitach) dałoby tę samą dokładność w węższym słowie
  albo lepszą w tym samym — kandydat na następny wariant.
* **Testy i kod napisał ten sam model językowy** (sekcja „Użycie narzędzi AI”):
  ryzyko błędu wspólnej przyczyny. Niezależne od kodu są: wartości wektora
  ręcznego, maska liczona biblioteką scipy, testy mutacyjne i pomiar na płytce,
  który potwierdził pasmo i zbocze niezależnie od testbencha.

**Dalsze kroki:** pomiar przeniku i pasma zaporowego (jak wyżej); dowód
bit w bit z ILA; uzupełnienie LUT, FF, zegara i mocy z raportów; v3 na płytce
(10 DSP, 1,7 dB zapasu nad maską); skalowanie współczynników; porównanie
z rdzeniem FIR Compiler przy 40 MS/s jako drugim punktem odniesienia.

## Dodatek A. Integracja z demo Digilent w Vivado 2026.1

Punkt wyjścia: demo „Eclypse Z7 Low-Level Low-Pass Filter” (Vivado 2023.1)
po aktualizacji do Vivado 2026.1. Oryginalne demo uruchomiliśmy najpierw bez
zmian; potem zastąpiliśmy filtr Digilent (`Filter_Top_Level`, FIR Compiler na
co 40. próbce: `kDecimFactor = 39`) blokiem `fir` z Vitis HLS.

| port `fir_0` | podłączony do |
|---|---|
| `in_r` (AXI4-Stream) | `DataStream` kontrolera Zmod Scope |
| `out_r` (AXI4-Stream) | `InputDataStream` kontrolera Zmod AWG |
| `ap_clk` | `clk_wiz_0/clk_out1` (40 MHz, ten sam zegar co kontrolery) |
| `ap_rst_n` | `proc_sys_reset_0/peripheral_aresetn` (ten sam reset co `aRst_n` kontrolerów) |
| `ap_ctrl` → `ap_start` | nowa stała 1-bitowa o wartości 1 |
| `ap_ctrl` → `ap_done`, `ap_idle`, `ap_ready` | niepodłączone |

Reszta block design bez zmian, w tym stałe demo: `ilconstant_0` = 0 na
`clk_wiz_0/reset`, `ilconstant_1` = 1 na `dcm_locked`, stałe włączające
akwizycję i DAC.

**Problemy i rozwiązania** (wpisane też do `docs/integracja_eclypse.md`):

| objaw | przyczyna | rozwiązanie |
|---|---|---|
| `[Project 96-12]` i błąd syntezy `[Vivado 12-29181]` | licencja BASIC nie ma kompilacji przyrostowej, a projekt demo ją włącza | wyłączyć kompilację przyrostową w syntezie i implementacji |
| `[IP_Flow 19-4965]`: brak wartości płytki | brak plików płytek Digilent | pliki `vivado-boards` i `board.repoPaths` |
| `[Ipptcl 7-1614]` przy odświeżaniu katalogu IP | otwarty block design | zamknąć BD, odświeżyć katalog, otworzyć BD |
| porty HLS mają inne nazwy niż w instrukcji | HLS zmienia `in`/`out` na `in_r`/`out_r` i grupuje sterowanie w interfejs `ap_ctrl` | rozwinąć `ap_ctrl` i podłączyć `ap_start` |
| w 2026.1 nie ma `xlconstant`/`xlconcat` | bloki przeniesione do biblioteki *inline HDL* | `ilconstant`, `ilconcat` |
| DRC `REQP-21` przy generowaniu bitstreamu | `ap_start` podłączony do stałej 0 | osobna stała o wartości 1 |
| po zmianie stałej brak zegarów, nic nie działa | wartość 1 ustawiona na `ilconstant_0`, który steruje resetem `clk_wiz_0` (błąd w naszej instrukcji) | `ilconstant_0` = 0; dla `ap_start` osobna stała |
| programator: stary bitstream, „debug hub core was not detected” | programowanie przed końcem implementacji | `wait_on_run impl_1`, status „write_bitstream Complete!” przed programowaniem |
| brak *System ILA* i *Set Up Debug* | licencja BASIC | zwykłe IP ILA (≤ 5 sond) |

Wniosek dla następnych zespołów: zanim zmieni się cokolwiek w block design,
warto wypisać, dokąd idzie każda stała (`get_bd_nets`), bo w demo kilka stałych
o podobnych nazwach steruje zegarem, resetem i akwizycją.

## Powtarzalność

* od źródeł do tabeli: `make` (bez Vitis) i `make hls table` (z Vitis);
  na Windows `py scripts\zadania.py all`,
* wersje narzędzi i ziarno wektorów: `results/logs/versions.txt`,
* pomiar na płytce: `python scripts/picoscope_wideo.py nagranie.mp4`
  (nagranie nie jest w repozytorium; wynik `results/plytka_picoscope.csv`),
  potem `python scripts/plytka_podsumowanie.py`,
* ten dokument w PDF: `python scripts/sprawozdanie.py`.

## Użycie narzędzi AI

Używaliśmy modelu językowego Claude (Anthropic). Model napisał pierwsze wersje
specyfikacji filtra, modelu referencyjnego, wektorów i testów, kodu HLS
wariantów v0–v4, testbencha, skryptów (Tcl, pomiary, wykresy, tabela, testy
mutacyjne, odczyt nagrania PicoScope), instrukcji integracji z płytką,
tego sprawozdania i prezentacji. Model nie uruchamiał Vitis ani Vivado i nie
miał dostępu do płytki.

Sami uruchomiliśmy syntezę w Vitis HLS 2026.1, zintegrowaliśmy blok z demo
Digilent w Vivado 2026.1, uruchomiliśmy filtr na płytce i wykonaliśmy pomiar
PicoScope. Przewidywania prototypu wirtualnego zostały zapisane w repozytorium
przed syntezą i porównane z raportem (część 4). Błędy, na które trafiliśmy
przy integracji — w tym jeden w instrukcji wygenerowanej przez model
(stała resetu zegara) — są opisane w dodatku A.
