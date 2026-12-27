import sys, json
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l); print(d['name'], d['limit_mb'], *d['options'], d['tokens'], 'tokens', d['tokens_per_second'], d['tokens_per_second_all'], 'first', round(d['first_ms']), 'passes', d.get('passes'), 'read', round(d['experts_read'] / d['tokens'], 1), round(d['bytes_read'] / d['tokens'] / 1e6), 'MB, peak', round(d['process_peak'] / 1e9, 2), 'system', round(d['system_bytes'] / 1e9, 2), 'disk', d['disk_mb_s'])
