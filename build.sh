#!/bin/bash
# Makes the program zerodram and the library for Python. Needs a C++20 compiler.
#
#   ./build.sh [OUTPUT DIRECTORY] [EXTRA COMPILER FLAGS]
#
# ARCH=x86_64 on a Mac with an Apple chip: for Rosetta, to test the other kernels.
# NVCC=none: without the library for NVIDIA GPUs, which is made if there is a compiler for it.
set -eu
cd "$(dirname "$0")"
out=${1:-python/zerodram}
shift || true
arch=${ARCH:-$(uname -m)}
case $arch in
arm64 | aarch64) base=(-march=armv8.2-a+dotprod) crypto=(-march=armv8.2-a+dotprod+crypto) halves=(-march=armv8.2-a+dotprod+fp16) ;;
x86_64) base=(-march=x86-64-v3) crypto=(-march=x86-64-v3 -maes) halves=("${base[@]}") ;;
*)
    echo 'ZeroDRAM needs an arm64 CPU with dot product instructions, or an x86-64 CPU with AVX2.' >&2
    exit 2
    ;;
esac

case $(uname) in
MINGW* | MSYS* | CLANG*) # posix.hpp has the functions of the system that Windows does not have under these names
    windows=yes posix=(-D_FILE_OFFSET_BITS=64 -D_WIN32_WINNT=0x0A00 -Isrc/windows -include src/windows/posix.hpp) CXX=${CXX:-clang++} ;;
*) windows= ;;
esac
cxx=${CXX:-c++} link=() shadow=-Wshadow end= names=
[[ $("$cxx" --version) = *'Free Software'* ]] && shadow=-Wshadow=local # GCC would also warn of names that a class has
flags=(-std=c++20 -O3 -ffp-contract=off -fno-fast-math -Wall -Wextra $shadow -Iinclude "${base[@]}" "$@")
[[ $windows ]] || flags+=(-fPIC)
if [[ $(uname) = Darwin ]]; then
    flags+=(-arch "$arch") # a Mac can make programs for both kinds
    kind=(-dynamiclib -install_name @rpath/libzerodram.dylib) ext=dylib
    if [[ $arch = arm64 ]]; then
        wide=(-march=armv8.4-a+dotprod+sha3+fp16) # three-way logic and numbers of 16 bits, in every Apple chip
        matrix=(-march=armv8.6-a+sme2)       # used only if the CPU has the matrix unit
    else
        wide=("${base[@]}") matrix=("${base[@]}")
    fi
elif [[ $windows ]]; then # MSYS2 with clang, everything in one file
    flags+=("${posix[@]}")
    kind=(-shared) ext=dll link=(-static -lws2_32 -lpsapi -lshell32 -lole32 -lgdi32) end=.exe
    wide=("${base[@]}") matrix=("${base[@]}")
else
    kind=(-shared -Wl,-soname,libzerodram.so) ext=so link=(-ldl)
    wide=("${base[@]}")
    matrix=("${wide[@]}") # sme.cpp is empty without these instructions
fi

obj=$(mktemp -d)
trap 'rm -rf "$obj"' EXIT
mkdir -p "$out"
rm -f "$out"/libzerodram.* "$out"/libzerodram_{cuda,neural}.* "$out/zerodram$end" "$out/zerodram-reader$end" "$out/window/ZeroDRAM.exe"
jobs=()
compile() { # NAME FLAGS. NAME: of the source file, and maybe of the object
    "$cxx" "${flags[@]}" "${@:2}" -c "src/${1%:*}.cpp" -o "$obj/${1#*:}.o" &
    jobs+=($!)
}
for f in card engine guest strips eye grip experts attic power heat pull source lighten slim kinds grid joint fours tight head sieve sift flare thin neon exact round pack system text shelf scheduler host child pixels web library update server main; do
    [[ $windows && $f = child ]] || compile $f "${wide[@]}"
done
if [[ $windows ]]; then
    for f in posix child system; do compile windows/$f:windows-$f "${wide[@]}"; done
    compile windows/window:windows-window -march=x86-64 # it tells if the CPU is too old for everything else
    version=$(sed -n 's/^#define ZD_VERSION "\(.*\)"/\1/p' include/zerodram.h)
    printf '#define NUMBERS %s,0\n#define TEXT "%s"\n' "${version//./,}" "$version" > "$obj/version.h"
    names=$obj/names.obj && windres -O coff -I "$obj" -I src/windows src/windows/zerodram.rc -o "$names"
fi
compile sme "${matrix[@]}"
compile soft "${halves[@]}"
compile cipher "${crypto[@]}" # used only if the CPU has these instructions
if [[ $arch = x86_64 ]]; then # the same file for three kinds of CPUs, chosen when the program starts
    compile avx:avx2 "${base[@]}"
    compile avx:avxvnni "${base[@]}" -mavxvnni
    compile avx:avx512 "${base[@]}" -mavx512{f,bw,cd,dq,vl,vnni}
fi
bad=0
for p in "${jobs[@]}"; do wait "$p" || bad=1; done
[[ $bad = 0 ]] || exit 1

"$cxx" "${flags[@]}" "$obj"/*.o ${names:+"$names"} -pthread ${link[@]+"${link[@]}"} -o "$out/zerodram$end"
if [[ $windows ]]; then # the same without a window of text, see window.cpp. A folder of its own, since capital letters make no other name there
    mkdir -p "$out/window" && "$cxx" "${flags[@]}" "$obj"/*.o "$names" -mwindows -pthread "${link[@]}" -o "$out/window/ZeroDRAM.exe"
fi
rm -f "$obj"/{shelf,scheduler,host,pixels,library,update,server,main}.o
"$cxx" "${flags[@]}" "${kind[@]}" "$obj"/*.o -pthread ${link[@]+"${link[@]}"} -o "$out/libzerodram.$ext"
echo "$out/zerodram$end $out/libzerodram.$ext"

# Reads documents and pictures for the server.
if [[ $(uname) = Darwin ]]; then
    apple=(-std=c++20 -fobjc-arc -O2 -Wall -Wextra -arch "$arch")
    [[ $arch != arm64 ]] || # the neural engine reads long texts, see src/sweep.hpp
        "$cxx" "${apple[@]}" "$@" -dynamiclib src/neural.mm -framework CoreML -framework CoreVideo -framework Foundation -o "$out/libzerodram_neural.dylib"
    "$cxx" "${apple[@]}" "$@" src/reader.mm -framework AppKit -framework PDFKit -framework Vision -framework ImageIO -larchive -o "$out/zerodram-reader"
elif [[ ! $windows ]]; then
    install -m 755 src/reader.sh "$out/zerodram-reader"
elif "$cxx" -E -include winrt/base.h -x c++ /dev/null >/dev/null 2>&1; then
    "$cxx" -std=c++20 -O2 -Wall -Wextra -D_WIN32_WINNT=0x0A00 "${base[@]}" "$@" src/windows/reader.cpp "$names" -static -lruntimeobject -lole32 -loleaut32 -o "$out/zerodram-reader.exe"
else
    echo 'zerodram-reader, which reads documents and pictures, is missing: it needs the package mingw-w64-clang-x86_64-cppwinrt' >&2
fi

# Large models on NVIDIA GPUs: a library that is loaded only for them.
if nvcc=$(command -v "${NVCC:-nvcc}"); then
    # No contraction, exact division and square root, subnormal numbers: as on the CPU.
    "$nvcc" -O3 -std=c++17 -arch=sm_75 -fmad=false -prec-div=true -prec-sqrt=true -ftz=false -shared -Xcompiler -fPIC,-ffp-contract=off \
        src/cuda.cu -o "$out/libzerodram_cuda.so"
    echo "$out/libzerodram_cuda.so"
fi
