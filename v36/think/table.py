import json
r = [json.loads(l) for l in open('/private/tmp/claude-501/s/054643510231/scratchpad/t/think/brief.jsonl')]
q = list(dict.fromkeys(x['q'] for x in r)); w = ('plain', 'once', 'seed')
for i, x in enumerate(q):
    print('%2d %-44s' % (i + 1, repr(x[:40])), '  '.join('%-5s %5s%s %s' % (k, *(lambda y: (y[0]['thoughts'], '…' if y[0]['cut'] else ' ', 'ok' if y[0]['good'] else 'NO') if y else ('-', ' ', '  '))([y for y in r if y['q'] == x and y['way'] == k])) for k in w))
