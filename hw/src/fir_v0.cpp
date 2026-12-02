// Wariant 0 (odniesienie): jedna jednostka MAC, potok po współczynnikach.
// Przewidywanie przed syntezą: 1 DSP, ok. K + 8 = 40 taktów na próbkę.
#include "fir.h"
#include "coeffs_q15.h"

constexpr int ACC_W = XW + COEF_W + LOG2K;   // 14 + 16 + 5 = 35 bitów (L03)
typedef ap_int<ACC_W> acc_t;

void fir(hls::stream<word_t>& in, hls::stream<word_t>& out) {
#pragma HLS INTERFACE mode=axis port=in
#pragma HLS INTERFACE mode=axis port=out
    // ap_ctrl_hs (domyślny): kosymulacja działa dla każdego II;
    // na płytce ap_start podłączamy na stałe do 1.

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
    for (int k = 0; k < K; k++) {
#pragma HLS PIPELINE II=1
        acc += shift_reg[k] * H[k];
    }

    out.write(pack_out(round_sat<ACC_W, COEF_F>(acc), w));
}
