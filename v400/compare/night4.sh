#!/bin/bash
# night.sh OUT WHICH...: the comparison on this Mac. One program after the other, cool, nothing else runs
export S=/private/tmp/claude-501/s/054643510231/scratchpad; R=$S/t/rivals; T=$S/big/windows; B=$S/t/win/b11
export PYTHONPATH=$S/t/quiet:$T/python ZERODRAM_LIBRARY=$B/libzerodram.dylib ZERODRAM_PROGRAM=$B/zerodram ZERODRAM_CACHE=$S/t/small/cache-night
OUT=$1; shift; G=$R/gguf/gpt-oss-20b-MXFP4.gguf; N=$R/gguf/Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf; M=$S/t/rel382/models; L=$R/llama/x/llama-b13797/llama-server; O=$R/ollama
Q=${Q:-6}; W=${W:-150}; P=${P:-8}; C=${C:-42}
run() { # file, then rivals.py's words
  f=$1; shift
  /usr/bin/python3 $T/bench/rivals.py $OUT "$@" --file "$f" --questions $Q --words $W --pause $P --most ${MOST:-240} --swap 4 --heat $S/temp --cool $C --log $R/night.log ${TEXT:+--text "$TEXT"} ${ASK:+--ask "$ASK"}
}
for w in "$@"; do
  case $w in
    fast)    run $M/gpt-oss-20b-fast.zdram "ZeroDRAM, gpt-oss 20B fast=$B/zerodram serve $M/gpt-oss-20b-fast.zdram --port {port} --power auto" ;;
    exact)   run $M/gpt-oss-20b.zdram "ZeroDRAM, exact file=$B/zerodram serve $M/gpt-oss-20b.zdram --port {port} --power auto" ;;
    gguf)    run $G "ZeroDRAM, GGUF=$B/zerodram serve $G --port {port} --power auto" ;;
    first)   Q=1 OUT=$R/first.jsonl run $M/gpt-oss-20b.zdram "warm=$B/zerodram serve $M/gpt-oss-20b.zdram --port {port} --power auto" ;;
    fast6)   run $M/gpt-oss-20b-fast.zdram "ZeroDRAM, gpt-oss 20B fast, 6 GB=$B/zerodram serve $M/gpt-oss-20b-fast.zdram --port {port} --power auto --memory 6000" ;;
    llamaq)  run $R/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf "llama.cpp, Qwen4 35B=$L -m $R/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf -c 8192 --port {port}" --file $R/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00002-of-00002.gguf ;;
    llamaqc) run $R/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf "llama.cpp, Qwen4 35B, cache of 3 GB for experts=$L -m $R/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf -c 8192 --cpu-moe --moe-cache-mib 3072 --no-repack --port {port}" --file $R/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00002-of-00002.gguf ;;
    fast4)   run $M/gpt-oss-20b-fast.zdram "ZeroDRAM, gpt-oss 20B fast, 4 GB=$B/zerodram serve $M/gpt-oss-20b-fast.zdram --port {port} --power auto --memory 4000" ;;
    gguf6)   run $G "ZeroDRAM, GGUF, 6 GB=$B/zerodram serve $G --port {port} --power auto --memory 6000" ;;
    gguf8)   run $G "ZeroDRAM, GGUF, 8 GB=$B/zerodram serve $G --port {port} --power auto --memory 8000" ;;
    exact8)  run $M/gpt-oss-20b.zdram "ZeroDRAM, exact file, 8 GB=$B/zerodram serve $M/gpt-oss-20b.zdram --port {port} --power auto --memory 8000" ;;
    gguf4)   run $G "ZeroDRAM, GGUF, 4 GB=$B/zerodram serve $G --port {port} --power auto --memory 4000" ;;
    llama)   run $G "llama.cpp=$L -m $G -c 8192 --port {port}" ;;
    llamacpu) run $G "llama.cpp, processor=$L -m $G -c 8192 -ngl 0 --no-repack --port {port}" ;;
    cache3)  run $G "llama.cpp, cache of 3 GB for experts=$L -m $G -c 8192 --cpu-moe --moe-cache-mib 3072 --no-repack --port {port}" ;;
    cache6)  run $G "llama.cpp, cache of 6 GB for experts=$L -m $G -c 8192 --cpu-moe --moe-cache-mib 6144 --no-repack --port {port}" ;;
    fit)     run $G "llama.cpp, cache of its own size=$L -m $G -c 8192 --cpu-moe --moe-cache-fit --no-repack --port {port}" ;;
    ollama)  run $O/models/blobs/sha256-27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901 "Ollama=HOME=$O/home OLLAMA_MODELS=$O/models OLLAMA_NOPRUNE=1 OLLAMA_NO_CLOUD=1 OLLAMA_CONTEXT_LENGTH=8192 OLLAMA_HOST=127.0.0.1:{port} $O/x/ollama serve" --more '{"model": "gpt-oss-gguf", "reasoning_effort": "low"}' ;;
    q3)      run $N "ZeroDRAM, Qwen3 30B=$B/zerodram serve $N --port {port} --power auto" ;;
    q34)     run $N "ZeroDRAM, Qwen3 30B, 4 GB=$B/zerodram serve $N --port {port} --power auto --memory 4000" ;;
    q38)     run $N "ZeroDRAM, Qwen3 30B, 8 GB=$B/zerodram serve $N --port {port} --power auto --memory 8000" ;;
    llama3)  run $N "llama.cpp, Qwen3 30B=$L -m $N -c 8192 --port {port}" ;;
    llama3m) run $N "llama.cpp, Qwen3 30B, processor=$L -m $N -c 8192 -ngl 0 --no-repack --port {port}" ;;
    llama3c) run $N "llama.cpp, Qwen3 30B, cache of 3 GB for experts=$L -m $N -c 8192 --cpu-moe --moe-cache-mib 3072 --no-repack --port {port}" ;;
    llama3d) run $N "llama.cpp, Qwen3 30B, cache of 6 GB for experts=$L -m $N -c 8192 --cpu-moe --moe-cache-mib 6144 --no-repack --port {port}" ;;
    mlx)     run $R/mlx/model/model-00001-of-00003.safetensors "MLX=HF_HUB_OFFLINE=1 HOME=$R/mlx/home $R/mlx/venv/bin/python -m mlx_lm server --model $R/mlx/model --port {port}" --file $R/mlx/model/model-00002-of-00003.safetensors --file $R/mlx/model/model-00003-of-00003.safetensors ;;
    qwen)    run $M/qwen4-35b.zdram "ZeroDRAM, Qwen4 35B=$B/zerodram serve $M/qwen4-35b.zdram --port {port} --power auto" ;;
    qwen4)   run $M/qwen4-35b.zdram "ZeroDRAM, Qwen4 35B, 4 GB=$B/zerodram serve $M/qwen4-35b.zdram --port {port} --power auto --memory 4000" ;;
  esac
done
