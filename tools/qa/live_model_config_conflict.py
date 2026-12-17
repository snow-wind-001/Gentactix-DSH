"""Hold a real Qwen connection result while a peer saves to a private vault."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import Event, Lock, Thread
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tools.qa.documentary_backup_transfer import archive_api, read
from tools.qa.live_documentary_desktop_reopen import MODEL, documentary_stage, local_qwen_service
from tools.qa.model_config_peer import CONFIG, TEST, save


def post_test(api, revision):
    data = json.dumps({'expected_configuration_revision':revision}).encode()
    request = Request(api+TEST, data=data, headers={'Content-Type':'application/json'}, method='POST')
    try:
        response = urlopen(request, timeout=85)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def verify(out):
    out.mkdir(parents=True, exist_ok=False)
    origin, base, auth = local_qwen_service()
    lock, ready, release = Lock(), Event(), Event()
    calls, denied = [], []
    max_body = 256 * 1024

    class Relay(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def send(self, status, body, content_type='application/json'):
            self.send_response(status)
            self.send_header('Content-Type',content_type)
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != '/v1/models':
                return self.send(404,b'{}')
            self.send(200,json.dumps({'object':'list','data':[{'id':MODEL,'object':'model'}]}).encode())

        def do_POST(self):
            rejection = 'request_shape'
            try:
                size = int(self.headers.get('Content-Length','0'))
                if self.path != '/v1/chat/completions' or not 0 < size <= 1_048_576:
                    raise ValueError
                payload = json.loads(self.rfile.read(size))
                rejection = 'model_or_transport'
                if payload.get('model') != MODEL or payload.get('stream') is not True:
                    raise ValueError
                rejection = 'connection_prompt_not_detected'
                if documentary_stage(json.dumps(payload.get('messages'),ensure_ascii=False),True) != 'connection':
                    raise ValueError
            except (AttributeError,TypeError,ValueError,KeyError):
                with lock:
                    denied.append(rejection)
                return self.send(403,b'{}')
            with lock:
                index = len(calls)
                call = {'http':None,'finish':None,'providerConfirmed':False,'bufferedBeforePeerSave':False}
                if index < 2:
                    calls.append(call)
                else:
                    denied.append('additional-request')
            if index >= 2:
                return self.send(403,b'{}')

            upstream = http.client.HTTPConnection(origin.hostname,origin.port,timeout=65)
            try:
                upstream.request('POST',base+'/chat/completions',json.dumps(payload,ensure_ascii=False).encode(),
                                 {**auth,'Content-Type':'application/json','Accept':'text/event-stream'})
                response = upstream.getresponse()
                call['http'] = response.status
                if response.status != 200 or 'text/event-stream' not in response.getheader('Content-Type',''):
                    return self.send(502,b'{}')
                body = response.read(max_body+1)
                if len(body) > max_body:
                    raise ValueError('Unexpected model response size')
                content = []
                complete = False
                for line in body.splitlines():
                    if not line.startswith(b'data:'):
                        continue
                    text = line[5:].strip()
                    if text == b'[DONE]':
                        complete = True
                    elif text:
                        for choice in json.loads(text).get('choices',[]):
                            part = choice.get('delta',{}).get('content')
                            if isinstance(part,str):
                                content.append(part)
                            if choice.get('finish_reason'):
                                call['finish'] = choice['finish_reason']
                answer = re.search(r'\{\s*"status"\s*:\s*"ok"\s*\}', ''.join(content))
                call['providerConfirmed'] = bool(complete and call['finish']=='stop' and answer)
                if not call['providerConfirmed']:
                    return self.send(502,b'{}')
                if index == 0:
                    call['bufferedBeforePeerSave'] = True
                    ready.set()
                    if not release.wait(12):
                        return self.send(504,b'{}')
                self.send(200,body,'text/event-stream')
            except (OSError,ValueError,http.client.HTTPException) as error:
                call['relayError'] = type(error).__name__
                self.close_connection = True
            finally:
                upstream.close()

    result = dict(model=MODEL, catalogConfirmed=True)
    with ThreadingHTTPServer(('127.0.0.1',0),Relay) as relay:
        worker = Thread(target=relay.serve_forever,daemon=True)
        worker.start()
        shared = out/'shared'
        ciphertext = shared/'llm_config'
        try:
            with (archive_api(out/'native','initial',config_directory=shared,native_runtime=True) as (native,pid),
                  archive_api(out/'peer','initial',config_directory=shared) as (peer,peer_pid)):
                assert pid != peer_pid
                status, initial = save(native,read(native,CONFIG),base_url=f'http://127.0.0.1:{relay.server_port}/v1',
                                       model=MODEL,api_key='private-loopback-fixture',timeout_seconds=45)
                assert status == 200 and initial['api_key_configured']
                before = initial['configuration_revision']
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pending = pool.submit(post_test,native,before)
                    try:
                        deadline = monotonic()+55
                        while not ready.wait(.2):
                            if pending.done():
                                result['earlyConnectionStatus'] = pending.result()[0]
                                raise RuntimeError('The backend returned before receiving the held connection result')
                            if monotonic() >= deadline:
                                raise RuntimeError('The live Qwen test did not yield a completed response')
                        assert not pending.done()
                        result['oldResponseBufferedBeforePeerSave'] = True
                        status, published = save(peer,read(peer,CONFIG),timeout_seconds=70)
                        assert status == 200 and published['model']==MODEL and published['timeout_seconds']==70
                        saved = ciphertext.read_bytes()
                    finally:
                        release.set()
                    status, stale = pending.result()
                    result['oldConnectionStatus'] = status
                    assert status==409 and stale['detail']['code']=='llm_config_revision_changed'
                reread = read(native,CONFIG)
                assert reread['timeout_seconds']==70 and reread['model']==MODEL and reread['configuration_revision']!=before
                status, current = post_test(native,reread['configuration_revision'])
                result['freshConnectionStatus'] = status
                assert status==200 and current['ok'] and current['model']==MODEL
                assert current['configuration_revision']==reread['configuration_revision']
                assert current['model_catalog_status']=='listed'
                assert ciphertext.read_bytes()==saved
                assert not read(native,'/api/sessions')['sessions'] and not read(peer,'/api/sessions')['sessions']
                assert not denied and len(calls)==2 and all(record['providerConfirmed'] for record in calls)
                result.update(freshResultBoundToLatestConfig=True, latestTimeout=70, nativeRuntimeUsed=True,
                              ciphertextUnchangedByTest=True, noArchivesCreated=True)
        finally:
            release.set()
            relay.shutdown()
            worker.join(timeout=3)
            result.update(upstreamCalls=calls, deniedRequests=len(denied), denialReasons=denied)
            (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Live Qwen: stale result rejected, fresh result accepted',flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    verify(parser.parse_args().out.resolve())
