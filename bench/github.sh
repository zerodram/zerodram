#!/bin/bash
# Large models with this program and with llama.cpp: what .github/workflows/measure.yml does on every computer.
#
#   github.sh get | measure
#
# MODEL: qwen4 or gpt-oss. LLAMA: a build of llama.cpp. QWEN: a GGUF file in two parts on huggingface.co, OWNER/NAME:BEGIN
set -e
cd "$(dirname "$0")/.."
root=$(pwd -W 2> /dev/null || pwd) # programs that are not from Git's shell do not know /d/a/…
z=$(ls python/zerodram/zerodram.exe python/zerodram/zerodram 2> /dev/null | head -1) m=$ZERODRAM_FOLDER
hub=https://huggingface.co
case $1 in
get)
    mkdir -p "$m" other
    if [ "$MODEL" = qwen4 ]; then # no GGUF file has the same weights. This one has about as many bits for each of them
        time $z get qwen4-35b
        for i in 1 2; do curl -sSfL --retry 5 -o "$m/$(basename $QWEN)-0000$i-of-00002.gguf" $hub/${QWEN%%:*}/resolve/main/${QWEN#*:}-0000$i-of-00002.gguf; done
    else
        time $z get gpt-oss-20b-fast
        time curl -sSfL --retry 5 -o "$m/gpt-oss-20b-MXFP4.gguf" $hub/ggml-org/gpt-oss-20b-GGUF/resolve/main/gpt-oss-20b-MXFP4.gguf
    fi
    case $RUNNER_OS in
    macOS) name=llama-$LLAMA-bin-macos-arm64.tar.gz ;;
    Linux) name=llama-$LLAMA-bin-ubuntu-x64.tar.gz ;;
    *) name=llama-$LLAMA-bin-win-cpu-x64.zip ;;
    esac
    curl -sSfL --retry 5 -o other/$name https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA/$name
    case $name in *.zip) python -m zipfile -e other/$name other ;; *) tar xzf other/$name -C other ;; esac
    ls -l "$m"
    df -h .
    ;;
measure)
    l=$(find other -name llama-server -type f -o -name llama-server.exe -type f | head -1)
    l=$root/$l
    export LD_LIBRARY_PATH=$(dirname "$l") DYLD_LIBRARY_PATH=$(dirname "$l")
    z=$root/$z out=$root/result-$MODEL-$RUNNER_OS.jsonl small= serve='--port {port}'
    # All that the program and the copies of its files take has to fit into 8 GB, as on a computer that has no more.
    [ $RUNNER_OS = Linux ] && small="sudo systemd-run --scope -q --uid=$(id -u) --gid=$(id -g) -p MemoryMax=8G -p MemorySwapMax=0 env LD_LIBRARY_PATH=$LD_LIBRARY_PATH "
    if [ "$MODEL" = qwen4 ]; then
        own=$m/qwen4-35b.zdram gguf=$m/$(basename $QWEN)-00001-of-00002.gguf
        set -- "ZeroDRAM=$z serve $own $serve" "ZeroDRAM, 4 GB=$z serve $own --memory 4000 $serve"
        files="--file $own --file $gguf --file ${gguf/00001-of/00002-of}"
    else
        own=$m/gpt-oss-20b-fast.zdram gguf=$m/gpt-oss-20b-MXFP4.gguf
        set -- "ZeroDRAM=$z serve $own $serve" "ZeroDRAM, GGUF=$z serve $gguf $serve"
        files="--file $own --file $gguf"
    fi
    other="$l -m $gguf -c 8192" # its other settings are its own, and then those that its guide recommends if the memory is too small
    set -- "$@" "llama.cpp=$other $serve"
    [ $RUNNER_OS = macOS ] && set -- "$@" "llama.cpp, cache for experts=$other --cpu-moe --moe-cache-mib 1500 --no-repack $serve"
    [ $RUNNER_OS != macOS ] && set -- "$@" "llama.cpp, --no-repack=$other --no-repack $serve"
    if [ "$small" ]; then
        set -- "$@" "ZeroDRAM, computer with 8 GB=$small$z serve $own $serve"
        [ "$MODEL" = qwen4 ] || set -- "$@" "ZeroDRAM, GGUF, computer with 8 GB=$small$z serve $gguf $serve"
        set -- "$@" "llama.cpp, computer with 8 GB=$small$other $serve" "llama.cpp, --no-repack, computer with 8 GB=$small$other --no-repack $serve"
    fi
    cd bench
    python rivals.py "$out" "$@" $files --questions ${QUESTIONS:-6} --words ${WORDS:-100} --pause 1 --most 240 --swap 4 --log ../servers.log || echo "it ended too early"
    python table.py "$out" | tee -a "$GITHUB_STEP_SUMMARY"
    tail -n 12 ../servers.log | cut -c1-200
    ;;
esac
