"""The order of the 2,048 numbers of a state in the file of ZeroDRAM: reads the 16 KB of one norm from the public weights and finds every column of it in the file."""
import json, struct, subprocess, sys, numpy as np
B = 'https://huggingface.co/Qwen/Qwen4-35B-A3B/resolve/main/'
def part(f, a, b): return subprocess.run(['curl', '-sfL', '-m', '60', '-A', 'LocalAssistant/1.0', '-r', f'{a}-{b}', B + f], capture_output=True).stdout
f, k = 'model-00033-of-00033.safetensors', 'model.language_model.hyper_connection_mixer.hc_norm.weight'
n = struct.unpack('<Q', part(f, 0, 7))[0]; h = json.loads(part(f, 8, 7 + n))[k]; a, b = h['data_offsets']
raw = part(f, 8 + n + a, 8 + n + b - 1); open('norm.bin', 'wb').write(raw); print(h, len(raw))
