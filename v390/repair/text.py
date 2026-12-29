"""text.py: answers of gen.py as tokens, with the marks around them. mine: the places whose next token the model has written"""
import json
FIRST = '<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: low\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|><|start|>user<|message|>%s<|end|><|start|>assistant<|channel|>'
def lines(path): return [json.loads(x) for x in open(path)]
def tokens(m, r):
    e = lambda t, special=False: list(m.encode(t, special=special)); head, last = FIRST.split('%s'); ids = e(head, True) + e(r['question']) + e(last, True); own = [0] * len(ids)
    def say(text, written): x = e(text, not written) if text else []; ids.extend(x); own.extend([int(written)] * len(x))
    if r['thoughts']: say('analysis<|message|>', False); say(r['thoughts'], True); say('<|end|><|start|>assistant<|channel|>', False)
    say('final<|message|>', False); say(r['answer'], True)
    return ids, [i - 1 for i, o in enumerate(own) if o]
