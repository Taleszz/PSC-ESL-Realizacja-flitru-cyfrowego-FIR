# Pomiar na płytce: liczby do raportu

Źródło: `results/plytka_picoscope.csv` (PicoScope 5204, tryb widma, przemiatanie 1 Hz – 15 MHz, odczyt z klatek nagrania; wariant v2, Q1.15).

| wielkość | płytka | model | uwagi |
|---|---|---|---|
| \|H\| w paśmie 0,75–2 MHz | −0,11 … 0,00 dB | −0,03 … 0,00 dB | 1 piksel = 0,11 dB |
| największa odchyłka od modelu, 0,75–2 MHz | 0,10 dB | — | |
| największa odchyłka od modelu, 2–4,75 MHz | 1,03 dB | — | średnio 0,23 dB |
| częstotliwość −3 dB | 3,50 MHz | 3,47 MHz | interpolacja między przedziałami 0,25 MHz |
| częstotliwość −6 dB | 4,03 MHz | 3,99 MHz | jw. |
| tło powyżej 5 MHz (mediana 5–6,25 MHz) | −15,1 dB | — | przenik, nie filtr |
| \|H\| od 7 MHz | −20,3 dB przy 7,1 MHz, −2,8 dB przy 14,9 MHz (mediana −11,8) | ≤ −58,1 dB | rośnie z częstotliwością: przenik, nie filtr |
| wejście B (CH2) | 0,7 dBu przy 0,9 MHz, −5,9 dBu przy 14,9 MHz | — | spada z częstotliwością; iloraz A/B to znosi |

Koniec zbocza: model, model z tłem (suma mocy) i pomiar [dB]:

| f [MHz] | model | model ⊕ tło | płytka |
|---|---|---|---|
| 4,375 | −9,21 | −8,22 | −8,70 |
| 4,625 | −11,90 | −10,20 | −10,87 |
| 4,875 | −15,16 | −12,12 | −12,59 |
