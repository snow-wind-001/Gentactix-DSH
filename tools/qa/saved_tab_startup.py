"""Verify that catalog loading cannot move the home archive tab under a held click."""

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

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


def verify(out, frontend, engines, cache):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    playwright = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    evidence = []
    with (archive_api(out/'backend', 'isolated') as (api, _),
          ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview):
        seed = submit(api, '/api/sessions/fixed-launch', {'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION})
        sid = seed['session_id']
        checkpoint = out/'backend'/'session_dir'/(sid+'.json')
        original = checkpoint.read_bytes()
        thread = Thread(target=preview.serve_forever, daemon=True)
        thread.start()
        try:
            for engine in engines:
                folder = out/engine
                folder.mkdir()
                scope = dict(front=f'http://127.0.0.1:{preview.server_port}',api=api,
                             engine=engine,sid=sid,out=str(folder))
                run = subprocess.run(['node',str(ROOT/'tools/qa/saved_tab_startup.mjs'),str(playwright),json.dumps(scope)],
                                     env=env,capture_output=True,text=True,timeout=80)
                (folder/'browser.log').write_text(run.stdout+run.stderr, encoding='utf-8')
                if run.returncode:
                    raise RuntimeError(f'{engine} saved-tab check failed, see {folder / "browser.log"}')
                evidence.extend(json.loads(run.stdout))
                print(engine, 'saved tab checked during catalog loading', flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
        assert checkpoint.read_bytes()==original and list(checkpoint.parent.glob('*.json'))==[checkpoint]
    (out/'result.json').write_text(json.dumps(dict(runs=evidence,checkpointUnchanged=True),ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None)
