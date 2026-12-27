"""post.py PORT FILE: sends a file to /read like the page and prints when what came"""
import http.client, os, sys, time, json, urllib.parse
port, path = int(sys.argv[1]), sys.argv[2]
size = os.path.getsize(path); t = time.time()
c = http.client.HTTPConnection('127.0.0.1', port, timeout=300)
c.putrequest('POST', '/read'); c.putheader('Content-Length', str(size)); c.putheader('X-Name', urllib.parse.quote(os.path.basename(path))); c.endheaders()
with open(path, 'rb') as f:
    while (b := f.read(1 << 20)): c.send(b)
print('sent', round(time.time() - t, 2)); r = c.getresponse(); print('answer', r.status, round(time.time() - t, 2)); n = 0; letters = 0; marks = {1, 2, 10, 50, 100, 150, 200, 229}
for l in r:
    j = json.loads(l); n += 1; letters += len(j.get('text', ''))
    if n in marks or 'error' in j: print(n, round(time.time() - t, 2), 's', letters, j.get('error', ''))
print('all', n, round(time.time() - t, 2))
