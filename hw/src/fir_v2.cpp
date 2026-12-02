// Wariant 2: potok całej funkcji z II = 1 (jedna decyzja względem v1).
// PIPELINE na poziomie funkcji rozwija obie pętle: 16 mnożarek z sumatorem
// przed każdą, drzewo sumatorów; nowa próbka w każdym takcie.
// Przewidywanie: 16 DSP, II = 1, opóźnienie ok. 6-8 taktów; bit w bit z v1.
// To jedyny z wariantów v0-v2, który nadąża za ADC: 40 MS/s przy 40 MHz.
#include "fir.h"
#include "coeffs_q15.h"

constexpr int ACC_W = XW + COEF_W + LOG2K;   // 35 bitów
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
