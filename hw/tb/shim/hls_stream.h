// Zastępczy hls_stream.h do lokalnej symulacji C (g++) bez instalacji Vitis.
// Używany TYLKO przez Makefile (cel csim-local); Vitis HLS ma własny nagłówek
// i ten katalog nie trafia na ścieżkę dołączania w run_hls.tcl.
// Zachowanie jak w Vitis: odczyt z pustego strumienia to błąd symulacji.
#pragma once
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <string>

namespace hls {

template <typename T>
class stream {
public:
    stream() : name_("stream") {}
    explicit stream(const char* name) : name_(name) {}

    T read() {
        if (q_.empty()) {
            std::fprintf(stderr, "BŁĄD: odczyt z pustego strumienia '%s'\n",
                         name_.c_str());
            std::exit(2);
        }
        T v = q_.front();
        q_.pop_front();
        return v;
    }
    void read(T& v) { v = read(); }
    void write(const T& v) { q_.push_back(v); }
    void operator>>(T& v) { v = read(); }
    void operator<<(const T& v) { write(v); }
    bool empty() const { return q_.empty(); }
    bool full() const { return false; }
    size_t size() const { return q_.size(); }

private:
    std::string name_;
    std::deque<T> q_;
};

}  // namespace hls
