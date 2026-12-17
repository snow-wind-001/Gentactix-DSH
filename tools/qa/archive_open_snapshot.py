"""Exercise incomplete saved-session responses without touching a user archive."""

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
from tools.qa.documentary_backup_transfer import ENGINES, ROOT
from verify_documentary_concurrency import backend, read, seeded_session


def verify(out, frontend, engines, cache, baseline, commits=False, advance=False, delayed=False, preview=False,
           annotations=False, annotation_reconnect=False, preview_position=False, browser_module=None,
           cold_outcome=False, review_sources=False, parent_reviews=False, storage_launch=False, storage_import=False,
           storage_delete=False, storage_annotations=False, preview_identity=False, return_identity=False,
           restore_identity=False, progress_registration=False, advance_readback=False):
    if not (frontend / 'index.html').is_file():
        raise FileNotFoundError('Build the frontend before running the browser check')
    out.mkdir(parents=True, exist_ok=False)
    if browser_module is None:
        cli = shutil.which('playwright-cli')
        if not cli:
            raise RuntimeError('Make playwright-cli available or select an installed Playwright module')
        browser_module = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    results = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                folder.mkdir()
                with backend(folder, 'archive', review_receipt=annotations or annotation_reconnect or storage_annotations or return_identity) as api:
                    if parent_reviews:
                        a, b = [submit(api, '/api/sessions/fixed-launch', {
                            'launch_id': uuid4().hex, 'battle': '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22',
                            'source_version': '1.5.2',
                        })['session_id'] for _ in range(2)]
                    elif review_sources:
                        a, b = [submit(api, '/api/sessions/fixed-launch', {
                            'launch_id': uuid4().hex, 'battle': '抗日战争-缅北滇西反攻总览-1943.10至1945.03',
                            'source_version': '1.1.2',
                        })['session_id'] for _ in range(2)]
                    elif cold_outcome:
                        a, b = [submit(api, '/api/sessions/fixed-launch', {
                            'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION,
                        })['session_id'] for _ in range(2)]
                        assert submit(api, f'/api/sessions/{a}/next', {'expected_turn': 0})['turn_count'] == 1
                    else:
                        a, b = seeded_session(api), seeded_session(api)
                        assert submit(api, f'/api/sessions/{a}/next', {'expected_turn': 1})['turn_count'] == 2
                    assert a != b
                    if return_identity:
                        identity = read(api,f'/api/sessions/{b}')['archive_identity']
                        review = submit(api,f'/api/sessions/{b}/review',{
                            'review_request_id':uuid4().hex,'expected_turn':1,
                            'expected_archive_instance':identity['instance'],'expected_dataset_hash':identity['dataset_hash'],
                        })['review']
                        assert review['archive_context']['cursor'] == 1
                    # The peer-position scenario advances b through a second window and
                    # takes its byte baseline after that authorized write.
                    protected = (b,) if cold_outcome or parent_reviews else (a,) if preview_position or storage_delete else (a,b)
                    paths = [folder / 'session_dir' / f'{sid}.json' for sid in protected]
                    before = [path.read_bytes() for path in paths]
                    scope = dict(front=f'http://127.0.0.1:{web.server_port}', api=api, folder=str(folder),
                                 a=a, b=b, engine=engine, baseline=baseline, storageLaunch=storage_launch,
                                 storageImport=storage_import, storageDelete=storage_delete)
                    if commits:
                        scope['importId'] = seeded_session(api)
                    if storage_import:
                        scope['importIds'] = dict(fixed=submit(api,'/api/sessions/fixed-launch',{
                            'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
                        })['session_id'],documentary=seeded_session(api))
                    if storage_delete:
                        scope['deleteId'] = submit(api,'/api/sessions/fixed-launch',{
                            'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
                        })['session_id']
                    if advance:
                        scope['fixedId'] = submit(api, '/api/sessions/fixed-launch', {
                            'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION,
                        })['session_id']
                        scope['documentaryId'] = seeded_session(api)
                    if advance_readback:
                        scope['subjects'] = {mode:{
                            'fixed':submit(api,'/api/sessions/fixed-launch',{
                                'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
                            })['session_id'],
                            'documentary':seeded_session(api),
                        } for mode in ('foreign','source')}
                        scope['replacementId'] = seeded_session(api) if not baseline else None
                    if delayed:
                        scope['replaceId'], scope['desktopId'] = seeded_session(api), seeded_session(api)
                    if preview or preview_position:
                        scope['fixedId'] = submit(api, '/api/sessions/fixed-launch', {
                            'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION,
                        })['session_id']
                    if preview_identity or return_identity or restore_identity or progress_registration:
                        scope['fixedPair'] = [submit(api, '/api/sessions/fixed-launch', {
                            'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
                        })['session_id'] for _ in range(2)]
                        scope['replacementId'] = seeded_session(api) if not baseline else None
                        paths.extend(folder/'session_dir'/f'{sid}.json' for sid in scope['fixedPair'])
                        before = [path.read_bytes() for path in paths]
                    if annotations:
                        modes = ('chat', 'review') if baseline else ('chat', 'review', 'chatUnconfirmed', 'reviewUnconfirmed')
                        scope['subjects'] = {mode:seeded_session(api) for mode in modes}
                    if storage_annotations:
                        scope['annotated'] = seeded_session(api)
                    if annotation_reconnect:
                        modes = ('chat', 'review') if baseline else ('chat', 'review', 'unsent')
                        scope['subjects'] = {mode:seeded_session(api) for mode in modes}
                    script = ('archive_parent_review_binding.mjs' if parent_reviews else
                              'archive_review_source_binding.mjs' if review_sources else
                              'archive_cold_resume_outcome.mjs' if cold_outcome else
                              'archive_annotation_reconnect.mjs' if annotation_reconnect else
                              'archive_annotation_storage.mjs' if storage_annotations else
                              'archive_annotation_snapshot.mjs' if annotations else
                              'archive_advance_recovery_binding.mjs' if advance_readback else
                              'archive_progress_registration.mjs' if progress_registration else
                              'archive_restore_identity.mjs' if restore_identity else
                              'archive_return_identity.mjs' if return_identity else
                              'archive_preview_identity.mjs' if preview_identity else
                              'archive_preview_position.mjs' if preview_position else 'archive_preview_snapshot.mjs' if preview else
                              'archive_delayed_advance.mjs' if delayed else 'archive_advance_snapshot.mjs' if advance else
                              'archive_open_commits.mjs' if commits or storage_launch or storage_import or storage_delete
                              else 'archive_open_snapshot.mjs')
                    run = subprocess.run(['node', str(ROOT / 'tools/qa' / script),
                                          str(browser_module), json.dumps(scope)], env=env,
                                         capture_output=True, text=True, timeout=70)
                    (folder / 'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} archive opening check failed, see {folder / "browser.log"}')
                    assert [path.read_bytes() for path in paths] == before
                    result = json.loads(run.stdout)
                    if advance_readback:
                        recovery_ids = [(sid,2 if kind=='fixed' else 3) for pair in scope['subjects'].values()
                                        for kind,sid in pair.items()]
                        if scope['replacementId']:
                            recovery_ids.append((scope['replacementId'],1))
                        for sid,_ in recovery_ids:
                            path = folder/'session_dir'/f'{sid}.json'
                            paths.append(path)
                            before.append(path.read_bytes())
                    if (preview_identity or return_identity or restore_identity or progress_registration) and scope['replacementId']:
                        current = read(api,'/api/sessions/'+scope['replacementId'])
                        assert result['replacement']['entryAfterReopen'] == current['turn_count']+1 == 1
                        replacement = folder/'session_dir'/f"{scope['replacementId']}.json"
                        paths.append(replacement)
                        before.append(replacement.read_bytes())
                if preview_identity or return_identity or restore_identity or progress_registration:
                    ids = [*scope['fixedPair'],a,b]
                    expected = [1,1,3,2]
                    if scope['replacementId']:
                        ids.append(scope['replacementId'])
                        expected.append(1)
                    with backend(folder,'cold') as cold:
                        actual = [read(cold,'/api/sessions/'+sid)['turn_count']+1 for sid in ids]
                        assert actual == expected
                        assert [path.read_bytes() for path in paths] == before
                    result['coldEntries'] = actual
                if advance_readback:
                    with backend(folder,'cold') as cold:
                        result['coldEntries'] = [read(cold,'/api/sessions/'+sid)['turn_count']+1 for sid,_ in recovery_ids]
                        assert result['coldEntries'] == [entry for _,entry in recovery_ids]
                        assert [path.read_bytes() for path in paths] == before
                results.append({**result, 'checkpointsUnchanged': True})
                print(f'{engine} archive opening checked', flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--browser-module', type=Path, help='Use an existing Node Playwright module and its matching browser builds')
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--baseline', action='store_true')
    suites = parser.add_mutually_exclusive_group()
    suites.add_argument('--commits', action='store_true', help='Exercise import and first-entry write acknowledgements')
    suites.add_argument('--storage-launch', action='store_true', help='Exercise first-entry recovery when tab storage is blocked')
    suites.add_argument('--storage-import', action='store_true', help='Exercise import receipt recovery when tab storage is blocked')
    suites.add_argument('--storage-delete', action='store_true', help='Exercise guarded deletion recovery when tab storage is blocked')
    suites.add_argument('--storage-annotations', action='store_true', help='Exercise annotation recovery when tab storage is blocked')
    suites.add_argument('--advance', action='store_true', help='Exercise malformed page advances and read-only recovery')
    suites.add_argument('--advance-readback', action='store_true', help='Reject misrouted or incomplete historical advance snapshots without resubmission')
    suites.add_argument('--delayed', action='store_true', help='Exercise delayed documentary replies across archive replacement or reconnect')
    suites.add_argument('--preview', action='store_true', help='Exercise malformed or mismatched archival preview responses')
    suites.add_argument('--preview-identity', action='store_true', help='Distinguish a misrouted archival preview from a confirmed replacement')
    suites.add_argument('--return-identity', action='store_true', help='Distinguish a misrouted saved-position or snapshot response from a confirmed replacement')
    suites.add_argument('--restore-identity', action='store_true', help='Keep registration-bound cold recovery from adopting a misrouted snapshot')
    suites.add_argument('--progress-registration', action='store_true', help='Distinguish a misrouted status with the correct archive number from a genuine replacement')
    suites.add_argument('--preview-position', action='store_true', help='Exercise a truncated snapshot while syncing peer progress and returning to the saved entry')
    suites.add_argument('--annotations', action='store_true', help='Exercise malformed or mismatched documentary annotations')
    suites.add_argument('--annotation-reconnect', action='store_true', help='Exercise late annotation replies after desktop reconnect')
    suites.add_argument('--cold-outcome', action='store_true', help='Distinguish a temporarily unreadable and an actually deleted selected archive')
    suites.add_argument('--review-sources', action='store_true', help='Reject unverified supplemental citation index responses')
    suites.add_argument('--parent-reviews', action='store_true', help='Check malformed and misrouted parent citation review data')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines,
           args.browser_cache.resolve() if args.browser_cache else None, args.baseline, args.commits,
           args.advance, args.delayed, args.preview, args.annotations, args.annotation_reconnect, args.preview_position,
           args.browser_module.resolve() if args.browser_module else None, cold_outcome=args.cold_outcome,
           review_sources=args.review_sources, parent_reviews=args.parent_reviews,
           storage_launch=args.storage_launch, storage_import=args.storage_import, storage_delete=args.storage_delete,
           storage_annotations=args.storage_annotations, preview_identity=args.preview_identity,
           return_identity=args.return_identity, restore_identity=args.restore_identity,
           progress_registration=args.progress_registration, advance_readback=args.advance_readback)
