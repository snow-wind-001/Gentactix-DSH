"""Two independent local backends and two browser tabs editing public notes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory

from tools.qa.test_documentary_notes import backend, read, seeded_session, edit, put


def run(front, out):
    out.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    # A synthetic top-level response has no loopback address space in Chromium.
    # Serve the empty mount point from the actual Vite host, with normal CORS.
    with TemporaryDirectory() as folder, NamedTemporaryFile(
            dir=Path(__file__).resolve().parents[2]/'frontend', suffix='.html') as mount:
        mount.write(b'<!doctype html><html><head></head><body><main></main></body></html>')
        mount.flush()
        root = Path(folder)
        with backend(root, 'primary') as first, backend(root, 'peer') as second:
            for browser in ('chrome','firefox','webkit'):
                sid = seeded_session(first)
                path = '/api/sessions/' + sid
                old = read(first, path)
                status, _ = put(first, path+'/plotting', edit(old['plotting'], '初版读书笔记'))
                if status != 200:
                    raise RuntimeError('Fixture could not save a note')
                args = {'front':front,'primary':first,'peer':second,'sid':sid,'documentName':Path(mount.name).name}
                runner = ['playwright-cli', '-s=notes-'+str(os.getpid())+browser, '--raw']
                try:
                    subprocess.run([*runner,'open','about:blank','--browser='+browser], check=True,
                                   timeout=20, capture_output=True)
                    result = subprocess.run([*runner,'run-code',f'async page => ({script})(page,{json.dumps(args)})'],
                                            capture_output=True, text=True, timeout=55)
                    (out/(browser+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
                    verdict = json.loads(result.stdout)
                    saved = read(first,path)
                    verdict['checkpoint'] = (saved['plotting']['revision']==3 and
                                             saved['plotting']['items'][0]['label']=='复核后修订' and
                                             all(old[k]==saved[k] for k in ('war_state','turn_count','archive_identity')))
                    verdict['passed'] = verdict['passed'] and verdict['checkpoint']
                    (out/browser).mkdir()
                    (out/browser/'result.json').write_text(json.dumps(verdict,indent=2)+'\n', encoding='utf-8')
                    print(browser, verdict, flush=True)
                    if not verdict['passed']:
                        raise RuntimeError(browser+' failed')
                finally:
                    subprocess.run([*runner,'close'],timeout=12,capture_output=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--front',required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    run(args.front, args.out)
