"""Run the real import dialog against two backends sharing only a temporary library."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.test_archive_import_peer import backend, seed, read


def check(frontend, out):
    out.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).with_suffix('.js').read_text()
    failed = []
    with TemporaryDirectory(dir=out.resolve()) as tmp, ThreadingHTTPServer(
            ('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        root = Path(tmp)
        front = f'http://127.0.0.1:{web.server_port}'
        thread = Thread(target=web.serve_forever,daemon=True)
        thread.start()
        try:
            with backend(root,'first') as api, backend(root,'peer') as peer:
                for engine in ('chrome','firefox','webkit'):
                    for kind in ('fixed','commentary'):
                        target = out/engine/kind
                        target.mkdir(parents=True)
                        sid,path = seed(api,kind=='fixed')
                        old = read(peer,path)['archive_identity']
                        package = read(api,path+'/export?compact=true')
                        backup = root/'backup.json'
                        backup.write_text(json.dumps(package,ensure_ascii=False),encoding='utf8')
                        args = dict(api=api,peer=peer,front=front,path=path,backup=str(backup),
                                    image=str((target/'conflict.png').resolve()))
                        runner = ['playwright-cli','-s=peer-'+str(os.getpid())+engine,'--raw']
                        try:
                            subprocess.run([*runner,'open','about:blank','--browser='+engine],
                                           capture_output=True,check=True,timeout=25)
                            proc = subprocess.run([*runner,'run-code',f'async page => ({script})(page,{json.dumps(args)})'],
                                                  text=True,capture_output=True,timeout=65)
                            (target/'browser.log').write_text(proc.stdout+proc.stderr)
                            result = json.loads(proc.stdout)
                            if result['passed']:
                                restored = read(peer,path)
                                result['persisted'] = (restored['turn_count']==1 and
                                    restored['archive_identity']['instance']!=old['instance'] and
                                    restored['archive_identity']['dataset_hash']==old['dataset_hash'])
                                result['passed'] = result['persisted']
                            (target/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                            print(engine,kind,result,flush=True)
                            if not result['passed']:
                                failed.append((engine,kind))
                        finally:
                            subprocess.run([*runner,'close'],capture_output=True,timeout=12)
        finally:
            web.shutdown()
            thread.join()
    if failed:
        raise SystemExit('Failed '+str(failed))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    check(args.frontend,args.out)
