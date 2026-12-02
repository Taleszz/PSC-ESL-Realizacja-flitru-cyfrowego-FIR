# Tabela wariantów

| wariant | jedna zmiana | C-sim | RTL (kosym.) | commit | LUT | FF | DSP | BRAM | fclk [MHz] | takty/próbkę | MS/s przy 40 MHz | opóźnienie [takty] | energia/próbkę [nJ] | tłumienie [dB] | max błąd wobec float [LSB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (odn.) | 1 MAC, potok po współczynnikach (odniesienie) | bit w bit, 25 090 słów | — | 4b95a2d | — | — | 1 | — | — | 41 | 0,98 | ≈39 | — | 58,1 | 1,04 |
| v1 | symetria: K/2 mnożeń | bit w bit, 25 090 słów | — | a89f4e9 | — | — | 1 | — | — | 25 | 1,60 | ≈23 | — | 58,1 | 1,04 |
| v2 | potok funkcji II = 1 | bit w bit, 25 090 słów | — | 358a2fd | — | — | 13 | — | — | 1 | 40,00 | ≈8 | — | 58,1 | 1,04 |
| v3 | współczynniki Q1.11 zamiast Q1.15 | bit w bit, 25 090 słów | — | 925dbab | — | — | 10 | — | — | 1 | 40,00 | ≈8 | — | 51,8 | 11,03 |
| v4 | mnożenia w logice (BIND_OP fabric) | bit w bit, 25 090 słów | — | d3f0385 | — | — | 0 | — | — | 1 | 40,00 | ≈8 | — | 51,8 | 11,03 |


Źródła: C-sim — `make csim` (g++, wzorzec z modelu bitowego); RTL, zasoby, fclk, takty i opóźnienie — `make hls` (Vitis 2026.1: kosymulacja, a zasoby i zegar po implementacji, jeśli eksport impl się wykonał, inaczej szacunek syntezy HLS); tłumienie i błąd — `scripts/measure.py` na C-sim (tłumienie: najgorszy z 26 tonów od 7 MHz; błąd: 10 000 próbek losowych, wobec filtra float z niezaokrąglonymi współczynnikami).

„≈” = przewidywanie prototypu wirtualnego (`make vp`) tam, gdzie w results/hls_measured.csv nie ma liczby z Vitis; „—” = brak pomiaru.

Energia/próbkę = moc z `report_power` × takty/próbkę / 40 MHz (szacunek); „—”, dopóki nie ma results/power.csv.
