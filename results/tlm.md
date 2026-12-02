# Prototyp wirtualny — przewidywania przed syntezą

Model: `model/tlm.py`. Narzut wariantów bez potoku funkcji: 8 taktów; K = 32.

## A. Strumień z Zmod Scope (40 MHz, 1 słowo na takt)

| wariant | zmiana | takty/próbkę | opóźnienie [takty] | DSP | MS/s przy 40 MHz | wymaganie 40 MS/s | utracone próbki |
|---|---|---|---|---|---|---|---|
| v0 | 1 MAC, potok po współczynnikach (odniesienie) | 40 | 39 | 1 | 1.00 | nie | 98 % |
| v1 | symetria: K/2 mnożeń | 24 | 23 | 1 | 1.67 | nie | 96 % |
| v2 | potok funkcji II = 1 | 1 | 8 | 16 | 40.00 | tak | 0 % |
| v3 | współczynniki Q1.11 zamiast Q1.15 | 1 | 8 | 16 | 40.00 | tak | 0 % |
| v4 | mnożenia w logice (BIND_OP fabric) | 1 | 8 | 0 | 40.00 | tak | 0 % |

W demo Digilent filtr dostaje co 40. próbkę (1 MS/s): w takim układzie zmieściłby się nawet v0 (40 taktów, jeśli narzut nie przekroczy przewidywania), ale nie przy pełnych 40 MS/s.

## B. Host, bloki N = 1024 próbek przez DMA (1 słowo na takt)

| wariant | bez nakładania [takty/próbkę] | z nakładaniem [takty/próbkę] | wąskie gardło | udział akceleratora (bez nakładania) |
|---|---|---|---|---|
| v0 | 42.04 | 40.07 | obliczenia | 95 % |
| v1 | 26.02 | 24.05 | obliczenia | 92 % |
| v2 | 3.01 | 1.04 | remis: transfer = obliczenia (1 słowo/takt) | 34 % |
| v3 | 3.01 | 1.04 | remis: transfer = obliczenia (1 słowo/takt) | 34 % |
| v4 | 3.01 | 1.04 | remis: transfer = obliczenia (1 słowo/takt) | 34 % |

Wniosek: dla v0 i v1 o czasie decydują obliczenia; od v2 akcelerator liczy próbkę w takcie, więc przy transferze po kolei 2 z 3 taktów to DMA, a z nakładaniem wąskim gardłem staje się magistrala (1 słowo na takt) — dalsze zrównoleglanie filtra nic nie da bez szerszego transferu.

