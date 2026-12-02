# Projekt ESL A2 — filtr FIR (HLS) dla Eclypse Z7 + Zmod Scope + Zmod AWG
#
#   make            = make all: dane, testy, C-sim, prototyp wirtualny, wykresy, tabela
#   make test       testy pytest (model + C-sim wszystkich wariantów)
#   make csim       C-sim samosprawdzający wszystkich wariantów (g++, bez Vitis)
#   make mutants    testy mutacyjne: czy testbench wykrywa celowo wstawione błędy
#   make hls        Vitis 2026.1: csim, synteza, kosymulacja, eksport (impl) v0..v4
#   make table      tabela wariantów z raportów HLS + przewidywań -> results/, raport
#   make slides     prezentacja na szablonie AGH -> docs/prezentacja-A2.pptx
#   make pdf        sprawozdanie z docs/raport.md -> docs/sprawozdanie-A2.pdf
#   make clean      usuwa build/ i wygenerowane dane (nie rusza raportów HLS)

SHELL   := /bin/bash
.SHELLFLAGS := -o pipefail -c
PY      ?= python3
CXX     ?= g++
VARIANTS = $(sort $(patsubst hw/src/fir_v%.cpp,%,$(wildcard hw/src/fir_v*.cpp)))
# format współczynników wynika z nagłówka dołączonego w źródle wariantu
coef_flag = $(if $(shell grep -l 'coeffs_q11.h' hw/src/fir_v$(1).cpp),-DCOEF_Q11)
CXXFLAGS = -std=c++14 -O2 -w -Ihw/src -Ithird_party/ap_types -Ihw/tb/shim

DATA    = hw/tb/data/stimulus.dat hw/tb/data/index.dat \
          hw/tb/data/golden_q15.dat hw/tb/data/golden_q11.dat
HDRS    = hw/src/coeffs_q15.h hw/src/coeffs_q11.h
BINS    = $(foreach v,$(VARIANTS),build/csim/tb_v$(v))

.PHONY: all data csim-bin csim test mutants vp measure figures table slides pdf hls versions clean

all: versions data test csim mutants vp figures table

versions:
	@mkdir -p results/logs
	$(PY) scripts/versions.py > results/logs/versions.txt
	@cat results/logs/versions.txt

$(HDRS): model/spec.py model/design.py
	$(PY) -m model.design

$(DATA): $(HDRS) model/vectors.py model/fir_model.py
	$(PY) -m model.vectors

data: $(HDRS) $(DATA)

# warianty z nagłówkiem coeffs_q11.h -> wzorzec golden_q11
build/csim/tb_v%: hw/src/fir_v%.cpp hw/src/fir.h hw/tb/tb_fir.cpp $(HDRS)
	@mkdir -p build/csim
	$(CXX) $(CXXFLAGS) $(call coef_flag,$*) \
	    hw/tb/tb_fir.cpp hw/src/fir_v$*.cpp -o $@

csim-bin: $(BINS)

csim: data csim-bin
	@mkdir -p results/logs
	@set -e; for v in $(VARIANTS); do \
	    echo "== C-sim v$$v"; \
	    (cd hw/tb/data && ../../../build/csim/tb_v$$v) > results/logs/csim_v$$v.log; \
	    tail -1 results/logs/csim_v$$v.log; \
	done

test: data csim-bin
	@mkdir -p results/logs
	$(PY) -m pytest model -q -p no:cacheprovider | tee results/logs/pytest.log

mutants: data
	$(PY) scripts/mutants.py | tee results/logs/mutants.log

vp:
	@mkdir -p results/logs
	$(PY) -m model.tlm > results/logs/tlm.log

measure: data csim-bin
	$(PY) scripts/measure.py > results/logs/measure.log

figures: measure vp
	$(PY) scripts/figures.py

# --- Vitis HLS 2026.1 (uruchamiacie u siebie) --------------------------------
hls: data
	@mkdir -p build/hls results/logs
	@set -e; for v in $(VARIANTS); do \
	    echo "== Vitis HLS v$$v"; \
	    (cd build/hls && FIR_VARIANT=$$v vitis-run --mode hls \
	        --tcl ../../hw/run_hls.tcl) > results/logs/hls_v$$v.log 2>&1 \
	        || { echo "błąd, zob. results/logs/hls_v$$v.log"; exit 1; }; \
	done
	$(PY) scripts/parse_hls.py

table: csim measure vp
	$(PY) scripts/make_table.py

slides:
	$(PY) scripts/prezentacja.py

pdf:
	$(PY) scripts/plytka_podsumowanie.py
	$(PY) scripts/sprawozdanie.py

clean:
	rm -rf build/csim hw/tb/data/*.dat
