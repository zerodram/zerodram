"""Long texts on the neural engine in the program that checks its threads: three kinds of small models, two texts at the same time, with and without a limit."""
import json, os, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
T = '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/tests'
sys.path.insert(0, T); os.chdir(T)
import numpy as np, hybrids, synthetic, zerodram as zd
from test_server import Server
from test_deep import text
import http.client
real = http.client.HTTPConnection.__init__
http.client.HTTPConnection.__init__ = lambda self, *a, **k: real(self, *a, **(k | dict(timeout=900)))
with tempfile.TemporaryDirectory() as d:
    d = Path(d); os.environ['ZERODRAM_CACHE'] = str(d / 'cache')
    hybrids.hybrid(d / 'hybrid.zdram', 60, positions=4096, text=text(6))
    synthetic.large(d / 'large.zdram', 71, calm=True, positions=4096, text=synthetic.tokenizer(np.random.default_rng(3))[0])
    synthetic.deep(d / 'deep.zdram', 80, positions=4096, text=text(4))
    for name in 'hybrid', 'large', 'deep':
        with zd.Model(d / f'{name}.zdram', 1, 0, 1) as m: least, one = m.stats()['least'] // 1_000_000 + 1, len(m.encode('Tell me more. '))
        rng = np.random.default_rng(3); vocab = 900
        ask = [dict(prompt=f'{i} ' + 'Tell me more. ' * ((2600 + 100 * i) // one), temperature=0, max_tokens=4, user=str(i)) for i in range(3)]
        for limit in 0, least:
            Server.model = d / f'{name}.zdram'; t = time.time()
            process = Server.start('--sessions', '3', '--readings', '100', *(['--memory', str(limit)] if limit else []))
            try:
                with ThreadPoolExecutor(3) as pool: got = list(pool.map(lambda b: Server.call(b, '/v1/completions'), ask))
                import subprocess; loaded = 'libzerodram_neural' in subprocess.run(['vmmap', str(process.pid)], capture_output=True, text=True).stdout
            finally:
                process.terminate(); process.wait(60)
            print(name, limit, [g[0] for g in got], [json.loads(g[1])['choices'][0]['text'][:12] if g[0] == 200 else g[1][:200] for g in got], 'neural library loaded:', loaded, round(time.time() - t, 1), 's', flush=True)
