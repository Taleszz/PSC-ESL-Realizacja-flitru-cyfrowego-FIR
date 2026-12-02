# Vitis HLS (Vitis Unified 2026.1): C-sim, synteza, kosymulacja i eksport
# jednego wariantu. Uruchamia go `make hls` z katalogu build/hls:
#
#   cd build/hls && FIR_VARIANT=2 vitis-run --mode hls --tcl ../../hw/run_hls.tcl
#
# Klasyczne `vitis_hls -f` zostało usunięte w 2025.1; w Vitis Unified
# open_component zastępuje open_project + open_solution.
# Opcjonalnie: FIR_STEPS="csim csynth" ogranicza kroki (domyślnie wszystkie).

set v     $::env(FIR_VARIANT)
set steps [expr {[info exists ::env(FIR_STEPS)] ? $::env(FIR_STEPS) : "csim csynth cosim export"}]
set root  [file normalize [file join [file dirname [info script]] ..]]
set src   [file join $root hw src fir_v$v.cpp]

# Format współczynników z #include w źródle wariantu (jak w Makefile)
set fh [open $src r]; set code [read $fh]; close $fh
set coef [expr {[string first "coeffs_q11.h" $code] >= 0 ? "q11" : "q15"}]
set tbflags "-I$root/hw/src"
if {$coef eq "q11"} { append tbflags " -DCOEF_Q11" }

open_component -reset fir_v$v -flow_target vivado

add_files $src -cflags "-I$root/hw/src"
add_files -tb [file join $root hw tb tb_fir.cpp] -cflags $tbflags
# Pliki danych trafiają do katalogu uruchomienia csim i cosim
foreach f [list stimulus.dat index.dat golden_$coef.dat] {
    add_files -tb [file join $root hw tb data $f]
}

set_top fir
set_part xc7z020clg484-1
create_clock -period 10 -name default   ;# 100 MHz; na płytce blok pracuje przy 40 MHz

if {[lsearch $steps csim]   >= 0} { csim_design }
if {[lsearch $steps csynth] >= 0} { csynth_design }
if {[lsearch $steps cosim]  >= 0} { cosim_design -rtl verilog }
# Eksport z implementacją w Vivado: rzeczywiste zasoby i osiągnięty zegar
if {[lsearch $steps export] >= 0} { export_design -flow impl -rtl verilog -format ip_catalog }

exit
