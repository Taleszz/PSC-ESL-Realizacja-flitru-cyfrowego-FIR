// Wariant 3: węższe współczynniki Q1.11 zamiast Q1.15 (jedna zmiana liczb
// względem v2). Q1.11 to najwęższy format Q1.x, który trzyma maskę
// (tłumienie >= 50 dB od 7 MHz) — patrz results/figures/szerokosc_wspolczynnikow.png.
// Weryfikacja: maska wobec float + bit w bit z nowym modelem bitowym (golden_q11).
// Przewidywanie: nadal 16 DSP (mnożenie 15 x 12 bitów i tak mieści się
// w jednym DSP48E1 25 x 18), mniej FF i LUT w drzewie sumatorów (31 zamiast 35 bitów).
#include "fir.h"
#include "coeffs_q11.h"

constexpr int ACC_W = XW + COEF_W + LOG2K;   // 14 + 12 + 5 = 31 bitów
typedef ap_int<ACC_W> acc_t;
typedef ap_int<XW + 1> pre_t;

void fir(hls::stream<word_t>& in, hls::stream<word_t>& out) {
#pragma HLS INTERFACE mode=axis port=in
#pragma HLS INTERFACE mode=axis port=out
#pragma HLS PIPELINE II=1

    static sample_t shift_reg[K];            // shift_reg[k] = x[n-k]
#pragma HLS ARRAY_PARTITION variable=shift_reg type=complete

    word_t w = in.read();

SHIFT:
    for (int k = K - 1; k > 0; k--) {
        shift_reg[k] = shift_reg[k - 1];
    }
    shift_reg[0] = unpack_ch1(w);

    acc_t acc = 0;
MAC:
    for (int k = 0; k < K / 2; k++) {
        pre_t pre = pre_t(shift_reg[k]) + pre_t(shift_reg[K - 1 - k]);
        acc += pre * H[k];
    }

    out.write(pack_out(round_sat<ACC_W, COEF_F>(acc), w));
}
