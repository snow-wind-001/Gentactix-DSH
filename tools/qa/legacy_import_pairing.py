"""Verify backup format dispatch and legacy companion pairing."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from backend import checkpoint_codec
from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def fixtures():
    # The unversioned exporter has no session ID. Its legacy API companion
    # repeats the saved position and state and adds the archival metadata.
    world = dict(current_time='1945-09-02 10:00', red_units=[], blue_units=[], classroom_note='公开文书阅览记录甲')
    document = dict(turn_count=1, war_state=world, history_logs=['阅览记录甲'], review={}, chat_messages=[])
    companion = dict(session_id=uuid4().hex[:12], scenario='旧版课堂档案甲', time_step='30分钟',
                     turn_count=1, war_state=dict(reversed(list(world.items()))))
    other = {**companion, 'scenario':'旧版课堂档案乙',
             'war_state':{**world, 'classroom_note':'公开文书阅览记录乙'}}
    return document, companion, {
        '编号': ({**document, 'session_id':uuid4().hex[:12]}, companion),
        '保存回合': (document, {**companion, 'turn_count':0}),
        '保存回合格式': (document, {**companion, 'turn_count':True}),
        '档案内容': (document, other),
    }


def format_fixtures(document, companion):
    body = dict(id=companion['session_id'], scenario_input=companion['scenario'],
                time_step=companion['time_step'], turn_count=document['turn_count'],
                history=document['history_logs'], war_state=document['war_state'])
    portable = checkpoint_codec.encode(body)
    assert portable['format'] == checkpoint_codec.V1
    note = '课堂资料附件' * 400
    packed_body = {**body, 'war_state':{**body['war_state'],
        'classroom_citations':{'source_note':note, 'assumptions':note}}}
    packed = checkpoint_codec.encode(packed_body)
    assert packed['format'] == checkpoint_codec.V2
    local_body = {**body, 'history_source_only':True, 'classroom_attachment':'史料附件' * (300 * 1024)}
    wire = json.dumps(local_body, ensure_ascii=False, separators=(',', ':')).encode()
    local = json.loads(checkpoint_codec.compress_archive_checkpoint(local_body, wire))
    assert local['format'] == checkpoint_codec.ARCHIVE_V3
    assert checkpoint_codec.decode_checkpoint_text(json.dumps(local)) == local_body
    future = {**document, 'format':'gentactix-session-v4', 'future_document':'新格式独有批注'}
    return local, future, portable, packed


def post(api, suffix, document, companion=None, *, raw=True):
    if raw:
        payload = dict(document_json=json.dumps(document, ensure_ascii=False))
        if companion is not None:
            payload['snapshot_json'] = json.dumps(companion, ensure_ascii=False)
    else:
        payload = dict(export=document)
        if companion is not None:
            payload['snapshot'] = companion
    endpoint = '/api/sessions/import' + suffix
    if raw and suffix:
        payload['preview_request_id'] = uuid4().hex
    req = Request(api+endpoint, data=json.dumps(payload, ensure_ascii=False).encode(),
                  method='POST', headers={'Content-Type':'application/json'})
    try:
        response = urlopen(req, timeout=12)
    except HTTPError as response_error:
        response = response_error
    with response:
        return response.status, json.load(response)


def verify_api(out, document, companion, mismatches, versions, baseline):
    sid = companion['session_id']
    with archive_api(out / 'api', 'isolated') as (api, _):
        directory = out / 'api' / 'session_dir'
        status_rows = {}
        if baseline:
            for field, (backup, snapshot) in mismatches.items():
                code, reply = post(api, '/preview', backup, snapshot)
                assert code == 200 and reply['session_id'] == sid, (code, reply)
                status_rows[field] = code
            code, _ = post(api, '', *mismatches['档案内容'])
            assert code == 200
            saved = read(api, '/api/sessions/'+sid)
            assert saved['scenario'] == '旧版课堂档案乙'
            assert saved['war_state']['classroom_note'] == document['war_state']['classroom_note']
            return dict(previews=status_rows, silentlyMixedArchive=True)
        for field, (backup, snapshot) in mismatches.items():
            # The old object payload and the raw-file UI have the same gate.
            for raw in (False, True):
                for endpoint in ('/preview', ''):
                    code, reply = post(api, endpoint, backup, snapshot, raw=raw)
                    assert code == 422 and reply['detail']['code'] == 'legacy_import_pair_mismatch', (code, reply)
                    assert field in reply['detail']['message']
            status_rows[field] = code
        local, future, portable, packed = versions
        unsupported_formats = {
            'localV3':(local, 'import_local_checkpoint_not_portable'),
            'unknownVersion':(future, 'import_format_unsupported'),
            'emptyTag':({**future, 'format':''}, 'import_format_unsupported'),
            'nullTag':({**future, 'format':None}, 'import_format_unsupported'),
            'objectTag':({**future, 'format':{}}, 'import_format_unsupported'),
        }
        for backup, expected in unsupported_formats.values():
            for snapshot in (None, companion):
                for raw in (False, True):
                    for endpoint in ('/preview', ''):
                        code, reply = post(api, endpoint, backup, snapshot, raw=raw)
                        assert code == 422 and reply['detail']['code'] == expected, (code, reply)
        assert not list(directory.glob('*.json')) and not read(api, '/api/sessions')['sessions']
        for backup in (portable, packed):
            for raw in (False, True):
                code, reply = post(api, '/preview', backup, raw=raw)
                assert code == 200 and reply['session_id'] == sid and reply['turn_count'] == 1, (code, reply)
        malformed = {**portable, 'session':{**portable['session'], 'historical_definition':'错误字段'}}
        for raw in (False, True):
            for endpoint in ('/preview', ''):
                code, reply = post(api, endpoint, malformed, raw=raw)
                assert code == 422 and '历史参数化定义必须是对象' in reply['detail'], (code, reply)
        code, warning = post(api, '/preview', document, {
            key:value for key,value in companion.items() if key not in ('turn_count', 'war_state')
        })
        assert code == 200 and any('无法核对' in text for text in warning['warnings'])
        code, matching = post(api, '/preview', document, companion)
        assert code == 200 and matching['turn_count'] == 1 and matching['session_id'] == sid
        assert not any('无法核对' in text for text in matching['warnings'])
        assert not list(directory.glob('*.json')) and not read(api, '/api/sessions')['sessions']
        code, _ = post(api, '', document, companion)
        assert code == 200
        saved = read(api, '/api/sessions/'+sid)
        assert saved['scenario'] == companion['scenario'] and saved['war_state'] == document['war_state']
        assert [p.stem for p in directory.glob('*.json')] == [sid]
        return dict(rejectedInPreviewAndConfirm=status_rows, rawAndObjectRequests=True,
                    rejectedPairsNotWritten=True, matchingPairRestored=True, metadataOnlyWarned=True, actualImports=1,
                    rejectedFormatCases=list(unsupported_formats), rejectedFormatsNotWritten=True,
                    malformedDefinitionRejected=True,
                    portableFormatsAccepted=[portable['format'], packed['format']])


def verify(out, frontend, engines, cache, baseline):
    out.mkdir(parents=True, exist_ok=False)
    document, companion, mismatches = fixtures()
    versions = format_fixtures(document, companion)
    api_result = verify_api(out, document, companion, mismatches, versions, baseline)
    results = []
    if not baseline:
        cli = shutil.which('playwright-cli')
        if not cli or frontend is None or not (frontend / 'index.html').is_file():
            raise RuntimeError('Build the frontend and make playwright-cli available')
        playwright = Path(cli).resolve().parent / 'node_modules/playwright-core'
        env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview:
            worker = Thread(target=preview.serve_forever, daemon=True)
            worker.start()
            try:
                for engine in engines:
                    folder = out / engine
                    with archive_api(folder, 'isolated') as (api, _):
                        scope = dict(front=f'http://127.0.0.1:{preview.server_port}', api=api, engine=engine,
                                     out=str(folder), document=document, companion=companion, wrong=mismatches['档案内容'][1],
                                     localCheckpoint=versions[0], futureBackup=versions[1])
                        command = ['node', str(ROOT / 'tools/qa/legacy_import_pairing.mjs'), str(playwright), json.dumps(scope)]
                        run = subprocess.run(command, env=env, capture_output=True, text=True, timeout=65)
                        (folder / 'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                        if run.returncode:
                            raise RuntimeError(f'{engine} legacy import check failed, see {folder / "browser.log"}')
                        results.append(json.loads(run.stdout))
            finally:
                preview.shutdown()
                worker.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(dict(baseline=baseline, api=api_result, runs=results), ensure_ascii=False, indent=2)
                                    + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve() if args.frontend else None, args.engines,
           args.browser_cache.resolve() if args.browser_cache else None, args.baseline)
