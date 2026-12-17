"""Read-only citation and native IPv6 loopback checks. Never open external URLs."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
from tempfile import NamedTemporaryFile
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]


class IPv6HTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6


class Probe(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/reader':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(self.server.mount)
            return
        if self.path != '/probe':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', self.server.front)
        self.end_headers()
        self.wfile.write(b'loopback-v6')


def check(front, out):
    if not re.fullmatch(r'http://127\.0\.0\.1:\d+', front):
        raise ValueError('Only local Vite is supported')
    out.mkdir(parents=True, exist_ok=False)
    index = (ROOT/'frontend/index.html').read_text()
    csp = re.search(r'<meta http-equiv="Content-Security-Policy"[^>]+>', index)[0]
    code = Path(__file__).with_suffix('.js').read_text()
    failures = []
    with IPv6HTTPServer(('::1', 0), Probe) as server, NamedTemporaryFile(
            dir=ROOT/'frontend',suffix='.html') as mount:
        server.front = front
        worker = Thread(target=server.serve_forever,daemon=True)
        worker.start()
        server.mount = f'<!DOCTYPE html><html><head>{csp}</head><body></body></html>'.encode()
        mount.write(server.mount)
        mount.flush()
        args = {'url':front+'/'+Path(mount.name).name, 'port':server.server_port}
        try:
            for browser in ('chrome','firefox','webkit'):
                runner = ['playwright-cli','-s=links'+str(os.getpid())+browser,'--raw']
                folder = out/browser
                folder.mkdir()
                try:
                    subprocess.run([*runner,'open','about:blank','--browser='+browser], timeout=25, check=True, capture_output=True)
                    verdict = subprocess.run([*runner,'run-code',f'async page => ({code})(page,{json.dumps(args)})'],
                                             timeout=35, capture_output=True, text=True, check=True)
                    result = json.loads(verdict.stdout)
                    print(browser,result,flush=True)
                    (folder/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                    if not result['passed']:
                        failures.append(browser)
                finally:
                    subprocess.run([*runner,'close'],timeout=12,capture_output=True)
        finally:
            server.shutdown()
            worker.join()
    if failures:
        raise SystemExit('Failed '+', '.join(failures))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--front',required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    check(args.front,args.out)
