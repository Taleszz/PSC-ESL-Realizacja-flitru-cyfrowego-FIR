# Filtr na płytce: Eclypse Z7 + Zmod Scope + Zmod AWG

Instrukcja podmiany filtra w demo Digilent „Eclypse Z7 Low-Level Low-Pass Filter”
na nasz blok HLS. Część 4 i tabela w części 8 odpowiadają stanowi, który
zadziałał na płytce w Vivado 2026.1 (listopad 2026, wariant v2); pomiar
wykonany na płytce opisuje raport (część 5).

## 1. Co jest w demo (stan sprawdzony w źródłach Digilent)

Źródła: gałąź `lowlevel_lpf/master` repozytorium `Digilent/Eclypse-Z7`
(podmoduł `hw`: `src/bd/design_1.tcl`, `repo/local/LPF/src/Filter_Top_Level.vhd`).

| element | wartość | znaczenie dla nas |
|---|---|---|
| Zmod Scope | złącze ZMOD A, kanał 1, wysokie wzmocnienie (±1 V) | wejście analogowe |
| Zmod AWG | złącze ZMOD B, niskie wzmocnienie (±1,25 V) | CH1 = wyjście filtra, CH2 = wejście (pętla zwrotna) |
| zegar strumienia | `clk_wiz_0/clk_out1` = **40 MHz** (SamplingClk) | `ap_clk` naszego bloku |
| słowo AXI4-Stream | 32 bity: CH1 = [31:16], CH2 = [15:0]; próbka 14-bitowa w [31:18] | `unpack_ch1()` w `hw/src/fir.h` |
| AWG czyta | CH1 z [31:18], CH2 z [15:2]; `tready` zawsze 1 | `pack_out()` w `hw/src/fir.h` |
| oryginalny filtr | FIR Compiler 7.2, dostaje **co 40. próbkę** (licznik `kDecimFactor = 39`) | filtr Digilent pracuje na 1 MS/s, bez filtru antyaliasingowego |

Nasz blok dostaje **każdą** próbkę: 40 MS/s przy 40 MHz, czyli 1 takt na próbkę.
Dlatego na płytkę nadają się tylko warianty z II = 1 (v2, v3, v4). v0 i v1
w tym torze gubią próbki: FIFO kontrolera Zmod Scope się przepełnia
(to można pokazać na prezentacji jako dowód, po co II = 1).

Wzmocnienie toru analogowego: wejście ±1 V, wyjście ±1,25 V, więc sygnał na
wyjściu jest 1,25 raza większy. Pomiar CH1/CH2 to znosi (oba kanały AWG mają
ten sam zakres), tak samo jak opóźnienie i charakterystykę przetwornika DAC.

## 2. Najpierw oryginalne demo w Vivado 2026.1

To największe ryzyko projektu na płytce, więc zróbcie je na pierwszych zajęciach,
zanim zmienicie cokolwiek.

1. Pobierzcie archiwum projektu Vivado **2023.1** ze strony demo
   (digilent.com → Eclypse Z7 → Low-Level Low-Pass Filter Demo → Downloads).
2. Otwórzcie je w Vivado 2026.1. Vivado zaproponuje aktualizację projektu.
   Potem: *Reports → Report IP Status → Upgrade Selected* dla wszystkich IP.
   W oknie *Generate Output Products*, które się wtedy otworzy, zostawcie
   *Out of context per IP* i kliknijcie *Generate*.
3. Jeśli IP Digilent (`ZmodScopeController`, `ZmodAWGController`) są
   oznaczone jako zablokowane: sprawdźcie, czy repozytorium IP projektu jest
   dodane (*Settings → IP → Repository*), i wygenerujcie *output products* od nowa.
4. *Generate Bitstream*, zaprogramujcie płytkę (zworka rozruchu w pozycji JTAG)
   i sprawdźcie oryginalny filtr generatorem i oscyloskopem.

Działające oryginalne demo w 2026.1 to punkt odniesienia; zapiszcie w raporcie,
co trzeba było zrobić przy aktualizacji (część 7: ograniczenia).

**Licencja BASIC (bezpłatna).** Obsługuje wszystkie układy Zynq-7000 i HLS,
ale nie ma *Incremental Compile*, *System ILA* ani wstawiania sond po syntezie
(*Set Up Debug*); zwykłe ILA działa z limitem 5 sond × 1024 bity
([UG973: Feature Availability by Subscription Tier](https://docs.amd.com/r/en-US/ug973-vivado-release-notes-install-license/Feature-Availability-by-Subscription-Tier)).
Krytyczne ostrzeżenie `[Project 96-12] … license is "BASIC" … Incremental Compile`
znaczy tylko, że projekt Digilent ma włączoną kompilację przyrostową; Vivado
skompiluje całość od zera. Żeby zniknęło: *Settings → Synthesis → Incremental
synthesis → Disable incremental synthesis* i to samo w *Settings → Implementation*.

## 3. Eksport bloku z Vitis HLS

```bash
make hls                      # wszystkie warianty: csim, synteza, kosymulacja, eksport impl
# albo tylko wariant na płytkę, np. v2:
mkdir -p build/hls && cd build/hls
FIR_VARIANT=2 vitis-run --mode hls --tcl ../../hw/run_hls.tcl
```

Spakowane IP (katalog z `component.xml` albo archiwum `.zip`) jest wewnątrz
`build/hls/fir_v2/` — dokładna ścieżka zależy od wersji Vitis, najprościej:
`find build/hls/fir_v2 -name component.xml`.

## 4. Podmiana filtra w block design

1. *Settings → IP → Repository → +*: katalog z IP z punktu 3. Przy błędzie
   `[Ipptcl 7-1614]` zamknijcie block design, odświeżcie katalog IP i otwórzcie
   go ponownie.
2. W block design usuńcie `Filter_Top_Level_0`.
3. Dodajcie IP `fir` i połączcie (nazwy portów nadaje HLS: `in`/`out` są
   zastrzeżone, więc to `in_r`/`out_r`, a `ap_start`, `ap_done`, `ap_idle`,
   `ap_ready` są w interfejsie `ap_ctrl`, który trzeba rozwinąć przyciskiem +):

| port `fir_0` | podłączyć do |
|---|---|
| `in_r` (AXI4-Stream) | `DataStream` kontrolera Zmod Scope |
| `out_r` (AXI4-Stream) | `InputDataStream` kontrolera Zmod AWG |
| `ap_clk` | `clk_wiz_0/clk_out1` (40 MHz, ten sam zegar co kontrolery) |
| `ap_rst_n` | `proc_sys_reset_0/peripheral_aresetn` (ten sam reset co `aRst_n` kontrolerów) |
| `ap_ctrl` → `ap_start` | **nowa** stała *Constant* (`ilconstant`, 1 bit, wartość 1) |
| `ap_ctrl` → `ap_done`, `ap_idle`, `ap_ready` | niepodłączone |

**Nie zmieniajcie istniejących stałych demo.** `ilconstant_0` = 0 steruje
resetem `clk_wiz_0`: wartość 1 zatrzymuje wszystkie zegary i nic nie działa.
Przed zmianą sprawdźcie, dokąd idzie stała:
`get_bd_pins -of_objects [get_bd_nets -of_objects [get_bd_pins ilconstant_0/dout]]`.
W Vivado 2026.1 bloki *Constant* i *Concat* to `ilconstant` i `ilconcat`
(biblioteka *inline HDL*); dawne `xlconstant`/`xlconcat` są wycofane.

Dlaczego `ap_start` = 1, a nie `ap_ctrl_none`: kosymulacja w Vitis wymaga
protokołu ap_ctrl_hs (albo II = 1), a v0 i v1 mają II > 1. Wszystkie warianty
mają więc ten sam protokół, a na płytkę trafia dokładnie ten RTL, który
przeszedł kosymulację.

Oryginalny blok trzymał filtr w resecie do końca inicjalizacji ADC, DAC
i przekaźników (`sInitDone*`). Nasz nie musi: kontroler Zmod Scope wystawia
`tvalid` dopiero z poprawnymi danymi, a AWG ignoruje wejście przed inicjalizacją.
Jeśli coś wygląda podejrzanie po starcie, dodajcie te sygnały (bramka AND,
*Utility Vector Logic*) do `ext_reset_in`.

4. *Validate Design*, *Generate Bitstream*. W raporcie czasowym sprawdźcie
   WNS > 0 dla zegara 40 MHz (blok był syntezowany na 100 MHz, więc zapas
   powinien być duży). Programujcie dopiero po zakończeniu implementacji:
   w konsoli Tcl `wait_on_run impl_1`, a status przebiegu musi być
   „write_bitstream Complete!” — inaczej wgracie stary plik `.bit`.

## 5. Pomiar

Połączenia: generator → Zmod Scope CH1 (SMA); Zmod AWG CH1 (wyjście filtra)
i CH2 (wejście) → dwa kanały oscyloskopu.

* **Pokaz:** sinus 1 MHz przechodzi bez zmiany kształtu; 10 MHz znika.
  Sygnał 1 MHz + 10 MHz z dwóch generatorów (albo z generatora arbitralnego)
  daje na CH1 czysty 1 MHz — to samo co `results/figures/sygnal.png`.
* **Charakterystyka:** dla częstotliwości z `results/plytka_pomiary.csv`
  zapiszcie Vpp na CH1 i CH2 (amplituda wejścia ok. 1 Vpp). `make figures`
  dorysuje te punkty na `charakterystyka.png` obok modelu i C-sim.
  W paśmie zaporowym wyjście ma ok. −52…−58 dB, czyli 1–3 mVpp przy 1 Vpp
  wejścia: używajcie uśredniania albo FFT oscyloskopu i zapiszcie w raporcie
  poziom szumu, poniżej którego pomiar nic nie mówi.

### 5b. Pomiar NanoVNA zamiast generatora i oscyloskopu

Charakterystykę mierzy |S21| NanoVNA; bez przejściówek, dwoma kablami SMA.

* **Połączenia:** port CH0 NanoVNA → wejście CH1 Zmod Scope; port CH1
  NanoVNA → wyjście CH1 Zmod AWG (filtr). Wejście Scope ma 1 MΩ, więc napięcie
  jest ok. 2 razy większe niż przy 50 Ω; w ilorazie niżej to znika.
* **Ustawienia:** zakres Scope ±1 V, zakres AWG ±1,25 V. NanoVNA daje ok.
  −13 dBm (fala prostokątna), do jego portu CH1 dociera ok. −17 dBm.
* **Przemiatanie:** 50 kHz – 19,5 MHz (powyżej fs/2 = 20 MHz działa aliasing),
  ok. 400 punktów, uśrednianie. Kalibracja niepotrzebna.
* **Trzy pliki 2-portowe (NanoVNA-Saver):** `ch1.s2p` (wyjście CH1 AWG),
  `ch2.s2p` (wyjście CH2 AWG: ta sama próbka bez filtru, zmienia się tylko
  kabel), `tlo.s2p` (port CH1 NanoVNA bez kabla, tło szumu).
* **Wynik:** `python scripts/vna_compare.py ch1.s2p ch2.s2p --tlo tlo.s2p
  --wariant 2`. S21(CH1)/S21(CH2) to sam filtr: ADC, DAC z opadaniem sinc,
  kable i niedopasowanie wejścia są wspólne dla obu pomiarów. Różnica faz daje
  opóźnienie grupowe; model: (K−1)/2 = 15,5 próbki = 387,5 ns.
* **Granice metody:** NanoVNA ma ok. 70 dB dynamiki, więc najgłębsze ok. 58 dB
  może utonąć w szumie; skrypt ostrzega, gdy pomiar jest mniej niż 6 dB nad
  tłem. Pojedyncze ostre wyskoki ponad model w paśmie zaporowym to najpewniej
  harmoniczne fali prostokątnej NanoVNA zaliasowane w ADC (Scope przepuszcza
  do 70 MHz), a nie filtr.
* **Przebiegi w czasie bez oscyloskopu:** NanoVNA w trybie CW, ILA z części 6
  na `out_TDATA`; w oknie przebiegów wirtualne szyny z bitów [15:2] (wejście)
  i [31:18] (wyjście) w stylu *Analog*. Prostokąt z NanoVNA wychodzi z filtra zaokrąglony; 10 MHz
  znika.

## 6. Dowód bit w bit na płytce (opcjonalnie, mocny)

Słowo wyjściowe niesie w bitach [15:0] własną próbkę wejściową, więc wystarczy
przechwycić jeden strumień:

1. Z licencją BASIC nie ma *System ILA*, więc dodajcie zwykłe IP *ILA
   (Integrated Logic Analyzer)*: *Monitor Type* Native, 2 sondy (probe0: 32
   bity, probe1: 1 bit), głębokość 4096, `clk` = `clk_wiz_0/clk_out1`.
   (Z wyższą licencją można zamiast tego dać *System ILA* na `fir_0/out`.)
2. Sondy potrzebują pojedynczych sygnałów: usuńcie połączenie interfejsu
   `fir_0/out` → `InputDataStream`, rozwińcie oba interfejsy (+) i połączcie
   osobno `TDATA`, `TVALID`, `TREADY`. Potem probe0 do `out_TDATA`, probe1 do
   `out_TVALID`.
3. Po zaprogramowaniu: wyzwolenie na `out_TVALID` = 1, *Export ILA Data → CSV*.
4. `python scripts/ila_compare.py ila.csv --coef q15` (v2) albo `--coef q11`
   (v3, v4). Kolumny sond skrypt znajduje sam; gdyby nie, dodajcie
   `--dane probe0 --valid probe1`.

Skrypt liczy model bitowy na przechwyconych próbkach wejściowych i porównuje
z wynikami układu od K-tej próbki. Wynik „PASS … 4065 próbek” to zdanie-dowód
na najwyższym piętrze: sprzęt na płytce, bit w bit wobec modelu.

## 7. Moc (kolumna energii w tabeli wariantów)

Po implementacji w Vivado: *Reports → Report Power* (albo
`report_power -hierarchical_depth 4 -file power.rpt`). Odczytajcie moc
dynamiczną instancji `fir_0` i wpiszcie ją do `results/power.csv`
(kolumny `wariant,moc_w`). `make table` przeliczy to na energię na próbkę.
Raport mocy przed pomiarem na płytce to szacunek — tak go podpiszcie.

## 8. Gdy coś nie działa

| objaw | sprawdźcie |
|---|---|
| na CH1 stała wartość | `ap_start` = 1? `ap_rst_n` nieaktywny (wysoki)? zegar `ap_clk` podłączony? |
| CH1 to zniekształcony, „poszarpany” sygnał | wgrany wariant v0/v1 (II > 1) — gubi próbki; wgrajcie v2 |
| CH1 ma właściwy kształt, ale zły znak lub skalę | kolejność bitów słowa: `unpack_ch1`/`pack_out` wobec kontrolerów Zmod |
| CH2 milczy | pętla zwrotna w `pack_out` (bity [15:0]) |
| timing nie spełniony | zegar `ap_clk` to na pewno 40 MHz, a nie inny wyjściowy zegar `clk_wiz` |
| brak zegarów, nawet bezpośrednie połączenie ADC → DAC nie działa | zmieniona stała `ilconstant_0` (reset `clk_wiz_0`) — musi być 0 |
| DRC `REQP-21` przy bitstreamie | `ap_start` podłączony do stałej 0; potrzebna osobna stała 1 |
| „debug hub core was not detected”, stary bitstream | programowanie przed końcem implementacji (`wait_on_run impl_1`) |
| `[IP_Flow 19-4965]` brak wartości płytki | pliki płytek Digilent (`vivado-boards`) i `set_param board.repoPaths` |
| `[Project 96-12]`, `[Vivado 12-29181]` przy licencji BASIC | wyłączona kompilacja przyrostowa w syntezie i implementacji (część 2) |
