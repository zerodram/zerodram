#!/bin/bash
# mk.sh OUT [FLAGS]
S=${S:?a folder for the experiments}; cd $S/t/sme1/two
F="-std=c++20 -O3 -Wno-everything -I$S/big/mini/include -I$S/big/mini/src"
clang++ $F -march=armv8.6-a+sme2 "${@:2}" -c kernel.cpp -o $1-kernel.o 2>&1 | grep -E "error" | head
clang++ $F -march=armv8.4-a+dotprod+sha3+fp16 "${@:2}" -c try.cpp -o $1-try.o 2>&1 | grep -E "error" | head
clang++ -o $1 $1-try.o $1-kernel.o $S/t/mini/b7/libzerodram.dylib -Wl,-rpath,$S/t/mini/b7 2>&1 | head -5
