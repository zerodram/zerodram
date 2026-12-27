import json, sys
d = json.load(open(sys.argv[1]))
for r in d['all']:
    u = r.get('use') or {}
    print('===', r['q']); print('  steps', r['steps'], '| first thought', r['first'], 'first word', r['spoken'], 'all', r['all'], '| tokens', u.get('prompt_tokens'), u.get('completion_tokens'), r.get('problem') or '')
    for i, s in enumerate(r.get('sources') or []): print(f"  [{i + 1}] {s['title'][:70]} | {s['link'][:80]} | {len(s['text'])}")
    print('  ->', r['text'][:int(sys.argv[2]) if len(sys.argv) > 2 else 900])
