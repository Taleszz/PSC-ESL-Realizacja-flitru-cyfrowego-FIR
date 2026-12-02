// Wariant 1: symetria współczynników (jedna zmiana względem v0).
// h[k] = h[K-1-k], więc najpierw dodajemy parę próbek, potem jedno mnożenie:
// K/2 = 16 mnożeń zamiast 32. Sumator przed mnożarką mieści się w DSP48E1.
// Przewidywanie: 1 DSP, ok. K/2 + 8 = 24 takty na próbkę; wynik bit w bit z v0.
#include "fir.h"
#include "coeffs_q15.h"

constexpr int ACC_W = XW + COEF_W + LOG2K;   // 35 bitów, jak w v0
typedef ap_int<ACC_W> acc_t;
typedef ap_int<XW + 1> pre_t;                // suma pary próbek: 15 bitów

void fir(hls::stream<word_t>& in, hls::stream<word_t>& out) {
#pragma HLS INTERFACE mode=axis port=in
#pragma HLS INTERFACE mode=axis port=out

    static sample_t shift_reg[K];            // shift_reg[k] = x[n-k]
#pragma HLS ARRAY_PARTITION variable=shift_reg type=complete

    word_t w = in.read();

SHIFT:
    for (int k = K - 1; k > 0; k--) {
#pragma HLS UNROLL
        shift_reg[k] = shift_reg[k - 1];
    }
    shift_reg[0] = unpack_ch1(w);

    acc_t acc = 0;
MAC:
    for (int k = 0; k < K / 2; k++) {
#pragma HLS PIPELINE II=1
        pre_t pre = pre_t(shift_reg[k]) + pre_t(shift_reg[K - 1 - k]);
        acc += pre * H[k];
    }

    out.write(pack_out(round_sat<ACC_W, COEF_F>(acc), w));
}
