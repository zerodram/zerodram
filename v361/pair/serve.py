"""serve.py PORT: sends the file of the folder web, with ranges, at most 60 MB/s"""
import http.server, os, sys, time
S = '/private/tmp/claude-501/s/054643510231/scratchpad/t/pair/web/'
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def do_GET(self):
        path = S + os.path.basename(self.path)
        if not os.path.exists(path): return self.send_error(404)
        size, a, b = os.path.getsize(path), 0, None
        if 'Range' in self.headers:
            a, b = (int(x or size - 1) for x in self.headers['Range'][6:].split('-')); self.send_response(206); self.send_header('Content-Range', f'bytes {a}-{b}/{size}')
        else: b = size - 1; self.send_response(200)
        self.send_header('Content-Length', str(b - a + 1)); self.end_headers()
        try:
            with open(path, 'rb') as f:
                f.seek(a); left = b - a + 1
                while left > 0:
                    x = f.read(min(left, 1 << 20)); self.wfile.write(x); left -= len(x); time.sleep(.016)
        except OSError: pass
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
