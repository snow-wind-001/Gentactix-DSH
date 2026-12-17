"""Distinguish a real delete failure from a delayed rejection for an earlier request."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from uuid import uuid4

from tools.qa.document_commentary_receipt import StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.reader_load_smoke import _SHORT


def verify(out, frontend, engines, cache, baseline, frozen):
    cli = shutil.which('playwright-cli')
    if os.geteuid() == 0 or not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Use an unprivileged user and a built frontend with Playwright CLI')
    module = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    rows = []

    def create(origin):
        battle, version = _SHORT
        return submit(origin, '/api/sessions/fixed-launch', {
            'launch_id':uuid4().hex, 'battle':battle, 'source_version':version,
        })['session_id']

    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                storage = folder/'session_dir'
                with archive_api(folder, 'warm', frozen=frozen) as (api, pid):
                    target, companion = create(api), create(api)
                    target_path = storage/(target+'.json')
                    companion_path = storage/(companion+'.json')
                    untouched = companion_path.read_bytes()
                    settings = dict(api=api, frontend=f'http://127.0.0.1:{web.server_port}', engine=engine,
                                    target=target, companion=companion, storage=str(storage), baseline=baseline)
                    process = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs')), str(module), json.dumps(settings)],
                                             env=env, capture_output=True, text=True, timeout=75)
                    (folder/'browser.log').write_text(process.stdout+process.stderr,encoding='utf-8')
                    if process.returncode:
                        raise RuntimeError(f'{engine} failed, see {folder/"browser.log"}')
                    receipt = json.loads(process.stdout)
                    assert not target_path.exists() and companion_path.read_bytes() == untouched
                with archive_api(folder, 'cold', frozen=frozen) as (api, restarted):
                    listing = read(api,'/api/sessions')['sessions']
                    assert restarted != pid and [row['session_id'] for row in listing] == [companion]
                    assert companion_path.read_bytes() == untouched and not target_path.exists()
                rows.append(dict(engine=engine, frozen=bool(frozen), coldLibraryMatchesDisk=True, **receipt))
                print(engine, 'checked read-only directory and delayed same-record rejection', flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--frozen',type=Path)
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,args.browser_cache,args.baseline,
           args.frozen.resolve() if args.frozen else None)
