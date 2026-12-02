// Filtr FIR dla toru Zmod Scope -> FIR -> Zmod AWG na Eclypse Z7.
// Wspólne typy, interfejs i operacje na wyniku dla wszystkich wariantów.
#pragma once
#include <ap_int.h>
#include <hls_stream.h>

constexpr int K = 32;        // liczba współczynników
constexpr int XW = 14;       // próbka Q1.13 (rozdzielczość ADC i DAC)
constexpr int LOG2K = 5;     // ceil(log2 K)

typedef ap_int<XW> sample_t;
typedef ap_uint<32> word_t;  // słowo AXI4-Stream kontrolerów Zmod

// Słowo z Zmod Scope Controller: CH1 = [31:16], CH2 = [15:0], każdy 16 bitów
// po kalibracji; 14-bitowa próbka to [31:18]. Zmod AWG Controller czyta
// CH1 z [31:18] i CH2 z [15:2]. Wyjście: CH1 = wynik filtra, CH2 = wejście
// CH1 bez zmian (pętla zwrotna do pomiaru fazy, jak w demo Digilent).
inline sample_t unpack_ch1(word_t w) {
    sample_t x;
    x.range(XW - 1, 0) = w.range(31, 32 - XW);
    return x;
}

inline word_t pack_out(sample_t y, word_t in_word) {
    word_t w = 0;
    w.range(31, 32 - XW) = y.range(XW - 1, 0);  // [17:16] = 0
    w.range(15, 0) = in_word.range(31, 16);     // pętla zwrotna wejścia CH1
    return w;
}

// Zaokrąglenie „połówka w górę” i nasycenie do Q1.13 (L03).
// acc ma F bitów ułamkowych więcej niż próbka wyjściowa.
template <int AW, int F>
inline sample_t round_sat(ap_int<AW> acc) {
    ap_int<AW + 1> r = acc;
    r += ap_int<AW + 1>(1) << (F - 1);
    ap_int<AW + 1 - F> t = r >> F;          // przesunięcie arytmetyczne = floor
    const int hi = (1 << (XW - 1)) - 1;
    const int lo = -(1 << (XW - 1));
    if (t > hi) return sample_t(hi);
    if (t < lo) return sample_t(lo);
    return sample_t(t);
}

void fir(hls::stream<word_t>& in, hls::stream<word_t>& out);
