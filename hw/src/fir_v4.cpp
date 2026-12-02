// Wariant 4: mnożenia w logice (LUT) zamiast w DSP (jedna decyzja względem v3).
// Współczynniki są stałymi, więc mnożenie przez stałą 12-bitową to kilka
// sumatorów przesunięć; przy węższych współczynnikach z v3 kosztuje to mniej LUT.
// Przewidywanie: 0 DSP, ok. +1000-2000 LUT wobec v3, II = 1; bit w bit z v3.
#include "fir.h"
#include "coeffs_q11.h"

constexpr int ACC_W = XW + COEF_W + LOG2K;   // 31 bitów, jak w v3
typedef ap_int<ACC_W> acc_t;
typedef ap_int<XW + 1> pre_t;
typedef ap_int<XW + 1 + COEF_W> prod_t;      // iloczyn: 15 + 12 = 27 bitów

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
        prod_t prod = pre * H[k];
#pragma HLS BIND_OP variable=prod op=mul impl=fabric
        acc += prod;
    }

    out.write(pack_out(round_sat<ACC_W, COEF_F>(acc), w));
}
