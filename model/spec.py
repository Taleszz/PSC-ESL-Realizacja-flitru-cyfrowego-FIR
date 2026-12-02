"""Specyfikacja filtra i kryteria oceny (część 1 raportu).

Jedno źródło liczb dla modelu, testów, generatora współczynników
i prototypu wirtualnego. Zmiana tutaj => `make data` odtwarza resztę.
"""

# --- Tor sygnałowy na płytce (demo Digilent "Low-Level Low-Pass Filter") ---
FS_HZ = 40e6            # częstotliwość próbkowania Zmod Scope / Zmod AWG
F_CLK_BOARD_HZ = 40e6   # SamplingClk w projekcie Vivado (clk_wiz clk_out1)
F_CLK_HLS_HZ = 100e6    # zegar docelowy syntezy HLS (zapas wobec 40 MHz)
REQ_THROUGHPUT_SPS = 40e6  # wymaganie: każda próbka z ADC, bez decymacji

# --- Formaty stałoprzecinkowe (L03) ---
X_BITS = 14             # próbka ADC/DAC: Q1.13, zakres [-1, 1 - 2^-13]
X_FRAC = 13
X_MAX = (1 << (X_BITS - 1)) - 1      # 8191
X_MIN = -(1 << (X_BITS - 1))         # -8192

# --- Filtr ---
K = 32                  # liczba współczynników (parzysta, symetryczna -> typ II)
F_CUTOFF_HZ = 4e6       # punkt -6 dB projektu metodą okien (firwin, Hamming)
WINDOW = "hamming"

# --- Maska (kryterium dokładności) ---
PASSBAND_EDGE_HZ = 2e6
PASSBAND_RIPPLE_DB = 0.1      # max - min |H| w paśmie przepustowym
STOPBAND_EDGE_HZ = 7e6
STOPBAND_ATT_DB = 50.0        # tłumienie w paśmie zaporowym, co najmniej

# --- Formaty współczynników badane w wariantach ---
# nazwa -> (liczba bitów, bity ułamkowe); współczynniki ze znakiem
COEF_FORMATS = {
    "q15": (16, 15),    # Q1.15 — warianty v0, v1, v2
    "q11": (12, 11),    # Q1.11 — warianty v3, v4 (najwęższy, który trzyma maskę)
}

# --- Wektory testowe ---
SEED = 2026
N_RANDOM = 10_000

# --- Kryteria w kolejności ważności (L01) ---
CRITERIA = [
    "poprawność: bit w bit z modelem bitowym; maska spełniona",
    "przepustowość: >= 40 MS/s przy zegarze płytki 40 MHz (1 takt/próbkę)",
    "zasoby: DSP, LUT, FF, BRAM (Zynq-7020: 220 DSP, 53 200 LUT, 106 400 FF, 140 BRAM36)",
    "opóźnienie: liczba taktów od próbki wejściowej do wyjściowej",
]
