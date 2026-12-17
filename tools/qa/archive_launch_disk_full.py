"""Verify first-entry publication against a private Linux tmpfs."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.private_export_volume import PrivateExportVolume


def verify(out, frontend, cache, engines, baseline, reader, crossed_receipt, immediate_reload, browser_reload,
           shared_volume):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    pw = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True)
    documentary = reader == 'dsh'
    if shared_volume and (not documentary or crossed_receipt):
        raise ValueError('Use a documentary full-volume case for the shared store probe')
    source_app = 'tools.qa.documentary_sync_fixture:app' if documentary else 'backend.main:app'
    rows = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker = Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/('documentary-sync-launch-'+engine if documentary else engine)
                root = folder/'session_dir'
                root.mkdir(parents=True)
                volume = PrivateExportVolume(root,limit_mib=8)
                try:
                    if shared_volume:
                        target = root/('qa-trace' if shared_volume=='trace' else 'qa-roles')
                        target.mkdir()
                        (folder/('trace_dir' if shared_volume=='trace' else 'dsh_home')).symlink_to(target)
                    with archive_api(folder,'initial',asgi_app=source_app) as (api,original):
                        other = submit(api,'/api/sessions/fixed-launch',{
                            'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
                        })['session_id']
                        resident = root/(other+'.json')
                        unchanged = resident.read_bytes()
                        if documentary:
                            config = read(api,'/api/llm/config')
                            request = Request(api+'/api/llm/config',method='PUT',
                                headers={'Content-Type':'application/json'},data=json.dumps({
                                'base_url':config['base_url'],'model':config['model'],
                                'api_key':'fixture-not-sent-to-any-service',
                                'expected_configuration_revision':config['configuration_revision'],
                            }).encode())
                            with urlopen(request,timeout=5):
                                pass
                        filler = root/'qa-filler'
                        space = os.statvfs(root)
                        if not crossed_receipt:
                            with filler.open('xb') as handle:
                                os.posix_fallocate(handle.fileno(),0,space.f_bavail*space.f_frsize)
                            assert os.statvfs(root).f_bavail == 0
                        scope = dict(front=f'http://127.0.0.1:{web.server_port}',api=api,engine=engine,
                                     reader=reader,root=str(root),filler=str(filler),other=other,
                                     baseline=baseline,version=VERSION,out=str(folder),crossedReceipt=crossed_receipt,
                                     immediateReload=immediate_reload or browser_reload,browserReload=browser_reload,
                                     sharedVolume=shared_volume)
                        proc = subprocess.run(['node',str(ROOT/'tools/qa/archive_launch_disk_full.mjs'),
                                               str(pw),json.dumps(scope)],env=env,capture_output=True,
                                              text=True,timeout=85)
                        (folder/'browser.log').write_text(proc.stdout+proc.stderr,encoding='utf-8')
                        if proc.returncode:
                            raise AssertionError(f'{engine} launch failed, see {folder/"browser.log"}')
                        result = json.loads(proc.stdout)
                        address = '/api/sessions/'+result.pop('sid')
                        opened = read(api,address)
                        assert opened['turn_count'] == 0 and resident.read_bytes() == unchanged
                        assert bool(opened.get('history_commentary')) == documentary
                        published = root/(opened['session_id']+'.json')
                        saved = published.read_bytes()
                    with archive_api(folder,'restart') as (api,restarted):
                        assert restarted != original
                        cold = read(api,address)
                        assert cold['archive_identity'] == opened['archive_identity'] and cold['turn_count'] == 0
                        assert cold.get('history_commentary') == opened.get('history_commentary')
                        assert published.read_bytes() == saved and resident.read_bytes() == unchanged
                    rows.append(dict(result,coldEntry=1,coldBytesUnchanged=True,existingArchiveUnchanged=True))
                    print(engine,'verified mismatched first-entry reply' if crossed_receipt
                          else 'verified first entry against a full volume',flush=True)
                finally:
                    volume.close()
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--reader',choices=('source_only','dsh'),default='source_only')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--baseline',action='store_true')
    modes.add_argument('--crossed-receipt',action='store_true')
    parser.add_argument('--immediate-reload',action='store_true',
                        help='Reload as soon as the new workspace is visible')
    parser.add_argument('--browser-reload',action='store_true',
                        help='Trigger the immediate reload inside the document, not via Playwright navigation')
    parser.add_argument('--shared-volume',choices=('trace','roles'),
                        help='Place documentary auxiliary writes on the same bounded volume')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.browser_cache,args.engines,args.baseline,
           args.reader,args.crossed_receipt,args.immediate_reload,args.browser_reload,args.shared_volume)
