# Testy mutacyjne testbenchu

Wygenerowano: `make mutants` (scripts/mutants.py). Każdy wiersz to jedna celowa zmiana w kodzie HLS i wynik testbencha samosprawdzającego (tego samego, którego używa Vitis w csim i cosim).

| mutant | wariant | wynik | oczekiwane | wektory, które wykryły błąd |
|---|---|---|---|---|
| obcięcie zamiast zaokrąglenia | v2 | wykryty | wykryty | reczny_skok_0.5, impuls_max, impuls_min, skok_max, skok_min, najgorszy_dodatni (+9) |
| remis zaokrąglany w dół | v2 | wykryty | wykryty | reczny_skok_0.5, impuls_min, skok_max, skok_min, dlugi_max, sinus_10MHz (+1) |
| brak nasycenia (zawinięcie) | v2 | wykryty | wykryty | skok_max, skok_min, najgorszy_dodatni, najgorszy_ujemny, dlugi_max |
| akumulator 29 bitów (o 1 za wąski wobec najgorszego przypadku) | v2 | wykryty | wykryty | skok_max, skok_min, najgorszy_dodatni, najgorszy_ujemny, dlugi_max |
| akumulator 30 bitów (ciasna granica z rachunku) | v2 | przeżył | przeżywa (30 bitów wystarcza) | — |
| współczynniki przesunięte o jeden | v0 | wykryty | wykryty | reczny_skok_0.5, impuls_max, impuls_min, skok_max, skok_min, najgorszy_dodatni (+9) |
| symetria: pominięta środkowa para | v1 | wykryty | wykryty | reczny_skok_0.5, impuls_max, impuls_min, skok_max, skok_min, najgorszy_dodatni (+9) |
| symetria: zła para próbek | v2 | wykryty | wykryty | reczny_skok_0.5, impuls_max, impuls_min, skok_max, skok_min, najgorszy_dodatni (+9) |
| stan filtra nie jest static (reset co próbkę) | v2 | wykryty | wykryty | reczny_skok_0.5, impuls_max, skok_max, skok_min, najgorszy_ujemny, nyquist (+8) |
| CH1 z bitów [29:16] zamiast [31:18] | v2 | wykryty | wykryty | reczny_skok_0.5, impuls_max, impuls_min, skok_max, skok_min, najgorszy_dodatni (+10) |
| brak pętli zwrotnej CH2 | v2 | wykryty | wykryty | pakowanie słowa (24841 słów) |
| v3 ze współczynnikami Q1.15 przy wzorcu Q1.11 | v3 | wykryty | wykryty | reczny_skok_0.5, impuls_max, impuls_min, skok_max, skok_min, najgorszy_dodatni (+8) |
