# chain.sh: harm.py on a free machine of Colab, after what is running there: builds the changed engine, and gets the published file of Qwen4 (17.8 GB)
while pgrep -f 'w/(flash)?long.py' > /dev/null; do sleep 3; done
[ -d /content/q ] || git clone -q -b joint https://github.com/zerodram/zerodram /content/q; cd /content/q; [ -e /content/bq/libzerodram.so ] || { python3 /content/lab/v390/qwen/hook.py /content/q && CXX=g++ ./build.sh /content/bq > /content/w/buildq.log 2>&1; }
[ -s /content/m/qwen4-35b.zdram ] || curl -sL --retry 5 -C - -o /content/m/qwen4-35b.zdram https://huggingface.co/dgjy/Qwen4-35B-A3B-ZeroDRAM/resolve/main/qwen4-35b.zdram
cd /content/w; date; PYTHONPATH=/content/q/python ZERODRAM_LIBRARY=/content/bq/libzerodram.so LARGE=/content/q/large python3 -u /content/lab/v390/qwen/harm.py /content/m/qwen4-35b.zdram "$@"; date
