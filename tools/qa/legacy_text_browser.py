"""Verify literal public catalogue text in the legacy Folium HTML, offline."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

import folium
from gentactix import viz

ROOT = Path(__file__).resolve().parents[2]


class Static(SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


def generate(folder, name, title):
    display = folium.Map(location=[0, 0], zoom_start=2, tiles=None)
    entry = {'name':title, 'type':'资料 <目录>', 'lat':0, 'lng':0, 'hp':'<vol> & 复印'}
    viz.draw_units_and_trails(display,[entry],'neutral','notes',None)
    # Use local Leaflet and jQuery in place of the CDN. No tiles or network assets.
    doc = display.get_root().render()
    doc = re.sub(r'<script src="[^"]+"></script>|<link rel="stylesheet"[^>]+>', '', doc)
    doc = doc.replace('<head>', '<head><script src="/leaflet.js"></script>'
                       '<script src="/jquery.js"></script><link rel="stylesheet" href="/leaflet.css">')
    if re.search(r'(?:href|src)="https?://',doc):
        raise ValueError('Expected offline document')
    (folder/(name+'.html')).write_text(doc,encoding='utf8')


def check(out, jquery):
    out.mkdir(parents=True,exist_ok=False)
    titles = {'simple':'文书甲 <卷一> & 校本', 'punctuation':r'第 `一` 卷 ${档号} C:\notes\text'}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for filename in ('leaflet.js','leaflet.css'):
            shutil.copyfile(ROOT/'frontend/node_modules/leaflet/dist'/filename,folder/filename)
        shutil.copyfile(jquery, folder/'jquery.js')
        for name, title in titles.items():
            generate(folder,name,title)
        with ThreadingHTTPServer(('127.0.0.1',0),partial(Static,directory=tmp)) as server:
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            failures=[]
            try:
                script = Path(__file__).with_suffix('.js').read_text()
                args=json.dumps({'origin':f'http://127.0.0.1:{server.server_port}', 'titles':titles})
                for browser in ('chrome','firefox','webkit'):
                    runner=['playwright-cli','-s=literal'+str(os.getpid())+browser,'--raw']
                    target=out/browser
                    target.mkdir()
                    try:
                        subprocess.run([*runner,'open','about:blank','--browser='+browser],capture_output=True,check=True,timeout=20)
                        process=subprocess.run([*runner,'run-code',f'async page => ({script})(page,{args})'],
                                               check=True,timeout=35,capture_output=True,text=True)
                        result=json.loads(process.stdout)
                        print(browser,result,flush=True)
                        (target/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                        if not result['passed']:
                            failures.append(browser)
                    finally:
                        subprocess.run([*runner,'close'],capture_output=True,timeout=10)
            finally:
                server.shutdown()
                worker.join()
            if failures:
                raise SystemExit('Failed '+', '.join(failures))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--jquery',type=Path,default=Path('/usr/share/javascript/jquery/jquery.min.js'))
    args=parser.parse_args()
    check(args.out,args.jquery)
