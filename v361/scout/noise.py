import sys, numpy as np
import slim, mtp
from slim import trial
raw, rng = mtp.t, np.random.default_rng(0); cache = {}
def level(db_experts, db_rest):
    cache.clear()
    def t(k, *at):
        key = (k, *at)
        if key not in cache:
            x = np.array(raw(k, *at)); db = db_experts if '.experts.' in k else db_rest
            if x.ndim == 2 and db is not None: x = x + rng.standard_normal(x.shape, 'f4') * np.sqrt((x * x).mean(-1, keepdims=True)) * 10 ** (db / 20)
            cache[key] = x
        return cache[key]
    mtp.t = slim.t = t; slim.weights = lambda e: (t('layers.0.mlp.experts.gate_up_proj', e), t('layers.0.mlp.experts.down_proj', e))
for a, b in ((-22, -25), (-16, -25), (-13, -25), (-11, -25), (-9, -25), (-13, -19), (-13, -13)):
    level(a, b); trial(f'experts {a} dB, the others {b} dB')
