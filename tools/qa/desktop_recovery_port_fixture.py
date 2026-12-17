"""QA-only loopback listener. It must never be treated as the owned backend."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({'status':'ok', 'engine':'deepseek-harness',
                           'build':{'pid':os.getpid()}, 'test_fixture':'unowned-desktop-listener'}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',18746), Handler) as server:
        print('Isolated port fixture listening',flush=True)
        server.serve_forever()
