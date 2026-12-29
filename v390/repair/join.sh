#!/bin/bash
# join.sh: makes the repaired gpt-oss on another machine from the two public files (20 GB), and looks whether it is the one of the Mac. W, PYTHONPATH, ZERODRAM_LIBRARY
set -e; W=${W:-/content/w/oss}; H=$(cd "$(dirname "$0")" && pwd); mkdir -p $W; N=https://huggingface.co/dgjy/gpt-oss-20b-ZeroDRAM/resolve/main
get() { [ -f $W/$1 ] || { curl -sSfL -A LocalAssistant/1.0 -o $W/$1.part $N/$2 && mv $W/$1.part $W/$1; }; echo "$3  $W/$1" | sha256sum -c -; }
get exact.zdram gpt-oss-20b.zdram 279fb295a8c236d4e4f545186336125f49af3c12d46bcf0fbc1ba3cb4010b02b
get light.zdram gpt-oss-20b-fast.zdram 3bea2a895de061b938abe273efd37f5056d42864300781fe1e3b669adae5ac76
[ -f $W/gpt-oss-20b-fast.zdram ] || python3 $H/join.py $W/exact.zdram $W/light.zdram $H/pick-05.npy $W/gpt-oss-20b-fast.zdram
echo "41b6b30096abacf5d74b13581b3a752f45fe2371422bf9339142a8ba28408275  $W/gpt-oss-20b-fast.zdram" | sha256sum -c -
