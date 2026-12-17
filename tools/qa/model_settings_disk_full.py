"""Exercise model settings against an isolated, genuinely full Linux tmpfs."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.private_export_volume import PrivateExportVolume


def fill(volume):
    filler = volume / 'qa-filler'
    space = os.statvfs(volume)
    with filler.open('xb') as stream:
        os.posix_fallocate(stream.fileno(), 0, space.f_bavail * space.f_frsize)
    assert os.statvfs(volume).f_bavail == 0
    return filler


def verify(out, frontend, cache, engines, baseline, legacy_empty, frozen):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    pw = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                storage = folder / 'storage'
                storage.mkdir(parents=True)
                key, vault = storage / 'vault_key_file', storage / 'llm_config'
                volume = PrivateExportVolume(storage, limit_mib=8)
                try:
                    if legacy_empty:
                        key.touch(mode=0o600, exist_ok=False)
                    with archive_api(folder / 'api', 'warm', config_directory=storage, frozen=frozen) as (api, pid):
                        def exercise(phase):
                            filler = fill(storage)
                            scope = dict(engine=engine, out=str(folder), front=f'http://127.0.0.1:{web.server_port}',
                                         api=api, phase=phase, key=str(key), vault=str(vault), filler=str(filler))
                            proc = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs')), str(pw), json.dumps(scope)],
                                                  env=env, capture_output=True, text=True, timeout=45)
                            (folder / f'{phase}-browser.log').write_text(proc.stdout + proc.stderr, encoding='utf-8')
                            if proc.returncode:
                                raise RuntimeError(f'{engine} {phase} failed, see {folder / (phase+"-browser.log")}')
                            return json.loads(proc.stdout)

                        fresh = exercise('baseline' if baseline else 'legacy' if legacy_empty else 'fresh')
                        if not baseline:
                            key_before, first_vault = key.read_bytes(), vault.read_bytes()
                            existing = exercise('existing')
                            vault_after = vault.read_bytes()
                            assert key.read_bytes() == key_before and vault_after != first_vault
                            assert len(key_before) == 44 and key.stat().st_mode & 0o777 == vault.stat().st_mode & 0o777 == 0o600
                        assert read(api, '/api/health')['session_count'] == 0
                    if baseline:
                        result = dict(engine=engine, fresh=fresh)
                    else:
                        with archive_api(folder / 'api', 'cold', config_directory=storage, frozen=frozen) as (api, restarted):
                            cold = read(api, '/api/llm/config')
                            assert restarted != pid and cold['timeout_seconds'] == 72 and cold['api_key_configured']
                            assert not cold['storage']['error'] and 'api_key' not in cold
                            assert vault.read_bytes() == vault_after and key.read_bytes() == key_before
                        result = dict(engine=engine, fresh=fresh, existing=existing, coldTimeout=72,
                                      persistentlyEncrypted=True, originalVaultKeyPreserved=True, frozen=bool(frozen))
                    results.append(result)
                    (folder / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
                    print(engine, 'checked model configuration on the exhausted volume', flush=True)
                finally:
                    volume.close()
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(results, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--frozen', type=Path)
    scenarios = parser.add_mutually_exclusive_group()
    scenarios.add_argument('--baseline', action='store_true')
    scenarios.add_argument('--legacy-empty', action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.browser_cache, args.engines, args.baseline,
           args.legacy_empty, args.frozen.resolve() if args.frozen else None)
