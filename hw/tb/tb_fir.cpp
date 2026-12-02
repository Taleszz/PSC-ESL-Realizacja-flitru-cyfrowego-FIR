// Testbench wspólny dla symulacji C (csim) i kosymulacji RTL (cosim).
//
// Tryb samosprawdzający (bez argumentów; tak uruchamia go Vitis):
//   czyta stimulus.dat, index.dat i golden_<format>.dat (z modelu bitowego
//   w Pythonie), podaje słowa do fir() i porównuje wyniki bit w bit.
//   Sprawdza też: liczbę wyników, wyzerowane bity [17:16] i pętlę zwrotną
//   wejścia CH1 w bitach [15:0]. Zwraca 0 tylko, gdy wszystko się zgadza.
//
// Tryb filtra (pytest):  tb_fir <wejście.txt> <wyjście.txt>
//   wejście: próbki Q1.13 jako liczby całkowite, wyjście: wyniki filtra.
//   Każde uruchomienie to nowy proces, czyli stan filtra po resecie.
//
// Format współczynników wybiera makro: -DCOEF_Q11 (v3, v4), domyślnie Q1.15.
#include <cstdio>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

#include "fir.h"

#ifdef COEF_Q11
static const char* GOLDEN = "golden_q11.dat";
#else
static const char* GOLDEN = "golden_q15.dat";
#endif

struct VecInfo {
    std::string name;
    long offset, length, errors;
};

static int to_int(sample_t s) { return s.to_int(); }

// Jedno przejście przez układ; zwraca false, gdy brak wyniku.
static bool run_one(hls::stream<word_t>& in, hls::stream<word_t>& out,
                    uint32_t w_in, uint32_t& w_out) {
    in.write(word_t(w_in));
    fir(in, out);
    if (out.empty()) return false;
    w_out = out.read().to_uint();
    return true;
}

static int self_check() {
    std::ifstream fs("stimulus.dat"), fi("index.dat"), fg(GOLDEN);
    if (!fs || !fi || !fg) {
        std::printf("BŁĄD: brak plików danych (stimulus.dat, index.dat, %s). "
                    "Uruchom: make data\n", GOLDEN);
        return 1;
    }
    std::vector<uint32_t> words;
    std::vector<int> golden;
    std::string line;
    while (std::getline(fs, line))
        if (!line.empty()) words.push_back(std::stoul(line, nullptr, 16));
    while (std::getline(fg, line))
        if (!line.empty()) golden.push_back(std::stoi(line));
    std::vector<VecInfo> vecs;
    VecInfo v;
    while (fi >> v.name >> v.offset >> v.length) {
        v.errors = 0;
        vecs.push_back(v);
    }

    std::printf("dane: %zu słów wejściowych, %zu wektorów, wzorzec %s\n",
                words.size(), vecs.size(), GOLDEN);
    if (words.empty() || words.size() != golden.size()) {
        std::printf("BŁĄD: liczba słów (%zu) różna od wzorca (%zu) albo zero\n",
                    words.size(), golden.size());
        return 1;
    }

    hls::stream<word_t> in("in"), out("out");
    long n_out = 0, err_y = 0, err_pack = 0, first_err = -1;
    for (size_t i = 0; i < words.size(); i++) {
        uint32_t r;
        if (!run_one(in, out, words[i], r)) break;
        n_out++;
        word_t rw = r;
        sample_t y;
        y.range(XW - 1, 0) = rw.range(31, 32 - XW);
        bool ok_y = to_int(y) == golden[i];
        bool ok_pack = rw.range(17, 16) == 0 &&
                       rw.range(15, 0) == word_t(words[i]).range(31, 16);
        if (!ok_y) {
            err_y++;
            if (first_err < 0) first_err = (long)i;
            for (auto& vv : vecs)
                if ((long)i >= vv.offset && (long)i < vv.offset + vv.length)
                    vv.errors++;
            if (err_y <= 10)
                std::printf("  różnica [%zu]: układ %d, wzorzec %d\n", i,
                            to_int(y), golden[i]);
        }
        if (!ok_pack) err_pack++;
    }

    for (auto& vv : vecs)
        std::printf("  %-24s %6ld próbek  %s\n", vv.name.c_str(), vv.length,
                    vv.errors ? "BŁĄD" : "ok");
    std::printf("wyniki: %ld z %zu oczekiwanych, różnice wyniku: %ld, "
                "błędy pakowania słowa: %ld\n",
                n_out, words.size(), err_y, err_pack);
    bool pass = n_out == (long)words.size() && err_y == 0 && err_pack == 0;
    std::printf("%s: bit w bit wobec modelu bitowego (%s)\n",
                pass ? "PASS" : "FAIL", GOLDEN);
    return pass ? 0 : 1;
}

static int filter_files(const char* in_path, const char* out_path) {
    std::ifstream fin(in_path);
    std::ofstream fout(out_path);
    if (!fin || !fout) return 1;
    hls::stream<word_t> in("in"), out("out");
    uint32_t lcg = 2026;  // śmieci w bitach kalibracji i CH2: układ ma je pominąć
    long x;
    int bad_pack = 0;
    while (fin >> x) {
        lcg = lcg * 1664525u + 1013904223u;
        uint32_t ch1 = ((uint32_t(x) & 0x3FFFu) << 2) | (lcg >> 30);
        uint32_t w = (ch1 << 16) | (lcg & 0xFFFFu);
        uint32_t r;
        if (!run_one(in, out, w, r)) return 1;
        word_t rw = r;
        sample_t y;
        y.range(XW - 1, 0) = rw.range(31, 32 - XW);
        if (rw.range(17, 16) != 0 || rw.range(15, 0) != ch1) bad_pack++;
        fout << to_int(y) << "\n";
    }
    return bad_pack ? 3 : 0;
}

int main(int argc, char** argv) {
    if (argc == 3) return filter_files(argv[1], argv[2]);
    return self_check();
}
