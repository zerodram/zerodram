set -e
S=/private/tmp/claude-501/s/054643510231/scratchpad; T=${1:-$S/big/mega}; cd $S/t/mega/bench
clang++ -std=c++20 -O3 -march=armv8.6-a+sme2 -I$T/src -I$T/include -c $T/src/sme.cpp -o sme.o
clang++ -std=c++20 -O3 -march=armv8.4-a+dotprod+sha3+fp16 -I$T/src -I$T/include search.cpp sme.o -o search
