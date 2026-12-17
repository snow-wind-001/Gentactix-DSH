"""Verify desktop annotation receipts with the local Qwen service and one public document."""

import argparse
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
import json
from pathlib import Path
import re
import socket
import sqlite3
from threading import Event, Lock, Thread
from urllib.parse import urlsplit

from tools.qa.desktop_documentary_launch_reopen import verify

MODEL = 'qwen3.8-flash-next-iq3_s'
QUESTION = '请核对这份课堂用公开文书的出处。'
REVIEW = '复核当前封存条目的文献出处、记载日期及文书能直接证实的范围。'
CONNECTION_TEST = '连接测试：不要调用工具，只回复JSON'
FIRST_ENTRY_QUESTION = '简明说明当前封存史料条目记载了什么、出处和日期能证实的范围。'
FIRST_ENTRY_BOUNDARY = '只返回讲解正文，不输出行动建议、命令、部署方案或 JSON。'


def documentary_stage(prompt, first_launch, advance_cancel=False):
    if advance_cancel:
        if all(marker in prompt for marker in (FIRST_ENTRY_QUESTION, FIRST_ENTRY_BOUNDARY, '终战诏书', '受降总览')):
            return 'advance'
        return None
    if first_launch:
        if CONNECTION_TEST in prompt:
            return 'connection'
        if all(marker in prompt for marker in (FIRST_ENTRY_QUESTION, FIRST_ENTRY_BOUNDARY,
                                               '发布对日最后一战声明', '受降总览')):
            return 'first-documentary'
        return None
    if '终战诏书' not in prompt:
        return None
    return 'review' if REVIEW in prompt else 'question' if QUESTION in prompt else None


def relay_denial(cold, previous):
    """Bound the QA run by its stages, not by a duplicate model-step limit."""
    if cold:
        return 'coldDenied'
    if previous and previous[-1].get('finish') != 'tool_calls':
        return 'postFinishDenied'
    return None


def model_call_totals(progress):
    completed_path = len(progress['calls'])
    if 'interruptedCalls' not in progress:
        return {'upstreamCalls':completed_path}
    interrupted_path = len(progress['interruptedCalls'])
    return {'upstreamCalls':interrupted_path+completed_path, 'upstreamInterruptedAttemptCalls':interrupted_path,
            'upstreamAfterExplicitRetryCalls':completed_path}


def cancelled_advance_body_proven(progress):
    calls = progress['interruptedCalls']
    if not calls or not progress['interruptionReleased'] or progress['blockedAfterInterruption']:
        return False
    previous, cut = calls[:-1], calls[-1]
    return (all(call['stage']=='advance' and call.get('finish')=='tool_calls' and call.get('doneSeen') and
                not call.get('cutAfterBody') and not call.get('relayError') for call in previous) and
            cut['stage']=='advance' and cut.get('bodySeen') is True and cut.get('cutAfterBody') is True and
            not cut.get('doneSeen') and not cut.get('finish') and not cut.get('relayError'))


def local_qwen_service():
    """Read the selected local profile without exposing it or changing CC Switch."""
    with sqlite3.connect((Path.home()/'.cc-switch'/'cc-switch.db').as_uri()+'?mode=ro', uri=True) as db:
        row=db.execute('SELECT settings_config FROM providers WHERE app_type=? AND name=?',
                       ('claude','Strata')).fetchone()
    if not row:
        raise RuntimeError('The requested local CC Switch profile was not found')
    profile=json.loads(row[0])['env']
    origin=urlsplit(profile['ANTHROPIC_BASE_URL'])
    if (origin.scheme!='http' or not ip_address(origin.hostname).is_private or origin.username or origin.password
            or origin.query or origin.fragment or profile['ANTHROPIC_MODEL']!=MODEL):
        raise RuntimeError('The profile does not select the expected private Qwen service')
    auth={'Authorization':'Bearer '+profile['ANTHROPIC_AUTH_TOKEN']}
    base=origin.path.rstrip('/') or '/v1'
    catalog=http.client.HTTPConnection(origin.hostname,origin.port,timeout=12)
    try:
        catalog.request('GET',base+'/models',headers=auth)
        response=catalog.getresponse()
        if response.status!=200 or not any(item['id']==MODEL for item in json.loads(response.read())['data']):
            raise RuntimeError('The local model service did not list the required model')
    finally:
        catalog.close()
    print('Local model catalog confirmed the exact requested model',flush=True)
    return origin, base, auth


def run(out, frontend, archive, *, bundled=None, appimage_launcher=None, evidence_navigation=False, interrupt_question=False,
        stop_question_retry=False, lose_question_progress=False, parallel_conflict=False, first_launch=False,
        check_first_focus=False, advance_cancel=False, drop_cancel_ack=False):
    if lose_question_progress and not stop_question_retry:
        raise ValueError('A question progress outage requires the stop-retry probe')
    if parallel_conflict and (not stop_question_retry or lose_question_progress):
        raise ValueError('The parallel refusal probe uses a visible peer status and the stop-retry transport')
    interrupt_question = interrupt_question or stop_question_retry
    if first_launch and (archive is not None or interrupt_question or evidence_navigation or parallel_conflict):
        raise ValueError('First launch starts from the empty library without an annotation fault probe')
    if check_first_focus and not first_launch:
        raise ValueError('The first-focus check requires --first-launch')
    if advance_cancel and (first_launch or evidence_navigation or interrupt_question):
        raise ValueError('The isolated advance cancellation requires only --archive')
    if drop_cancel_ack and not advance_cancel:
        raise ValueError('Dropping the cancel acknowledgement requires --cancel-advance')
    if not first_launch and (archive is None or not re.fullmatch(r'[0-9a-f]{12}\.json', archive.name) or not archive.is_file()):
        raise ValueError('Use a saved session checkpoint named for its 12-character session ID, not an exported backup')
    out.mkdir(parents=True)
    origin, base, auth = local_qwen_service()

    lock=Lock()
    question_delivery=Event()
    advance_body_ready, advance_release = Event(), Event()
    progress={'calls':[],'coldDenied':0,'outOfScope':0,'postFinishDenied':0,'cold':False}
    if interrupt_question or advance_cancel:
        progress.update(interruptedCalls=[], interruptionReleased=False, blockedAfterInterruption=0)

    class Relay(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'

        def log_message(self,*_args):
            pass

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError,ConnectionResetError):
                # Closing the isolated desktop can reset an idle keep-alive connection.
                pass

        def respond(self,status,value):
            body=json.dumps(value).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',len(body))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path=='/v1/models':
                return self.respond(200,{'data':[{'id':MODEL}]})
            if parallel_conflict and self.path=='/qa/release-documentary-stream':
                question_delivery.set()
                return self.respond(200,{'ok':True})
            if advance_cancel and self.path=='/qa/advance-body-ready':
                return self.respond(200,{'ready':advance_body_ready.wait(timeout=55)})
            if advance_cancel and self.path=='/qa/release-cancelled-advance':
                with lock:
                    if not advance_body_ready.is_set() or progress['interruptionReleased']:
                        return self.respond(409,{'ok':False})
                    progress['interruptionReleased']=True
                    advance_release.set()
                return self.respond(200,{'ok':True})
            return self.respond(404,{})

        def do_POST(self):
            try:
                size=int(self.headers.get('Content-Length','0'))
                if self.path!='/v1/chat/completions' or not 0<size<=1_048_576:
                    raise ValueError
                payload=json.loads(self.rfile.read(size))
                prompt=json.dumps(payload.get('messages'),ensure_ascii=False)
                stage=documentary_stage(prompt,first_launch,advance_cancel)
                if not stage or payload.get('model')!=MODEL or payload.get('stream') is not True:
                    raise ValueError
            except (ValueError,AttributeError):
                with lock:
                    progress['outOfScope']+=1
                self.close_connection=True
                return self.respond(403,{'error':'Only the designated public document is permitted'})
            with lock:
                fault_requested=((interrupt_question and stage=='question' or advance_cancel and stage=='advance')
                                 and not progress['interruptionReleased'] and not progress['cold'])
                calls=progress['interruptedCalls'] if fault_requested else progress['calls']
                previous=[call for call in calls if call['stage']==stage]
                # Let the application's own runtime budget govern tool
                # continuations. The harness must not fail a legitimate
                # review by imposing a second, smaller request limit.
                denied=relay_denial(progress['cold'],previous)
                if first_launch and stage=='first-documentary' and not any(
                        attempt['stage']=='connection' and attempt.get('finish')=='stop' for attempt in calls):
                    denied=denied or 'outOfScope'
                if fault_requested and denied:
                    denied='blockedAfterInterruption'
                if denied:
                    progress[denied]+=1
                else:
                    call={'stage':stage,'bodySeen':False,'doneSeen':False}
                    calls.append(call)
            if denied:
                return self.respond(503,{'error':'Unexpected additional model submission'})
            if parallel_conflict and fault_requested and not question_delivery.wait(timeout=30):
                return self.respond(504,{'error':'Desktop QA never released the interrupted question'})
            upstream=http.client.HTTPConnection(origin.hostname,origin.port,timeout=65)
            try:
                upstream.request('POST',base+'/chat/completions',json.dumps(payload,ensure_ascii=False).encode(),
                                 {**auth,'Content-Type':'application/json','Accept':'text/event-stream'})
                response=upstream.getresponse()
                call['http']=response.status
                if response.status!=200 or 'text/event-stream' not in response.headers.get('Content-Type',''):
                    return self.respond(502,{'error':'The local model did not return a stream'})
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                self.send_header('Transfer-Encoding','chunked')
                self.end_headers()
                while (line:=response.readline()):
                    if line.startswith(b'data:'):
                        value=line[5:].strip()
                        if value==b'[DONE]':
                            call['doneSeen']=True
                        elif value:
                            for choice in json.loads(value).get('choices',[]):
                                if (choice.get('delta') or {}).get('content'):
                                    call['bodySeen']=True
                                if choice.get('finish_reason'):
                                    call['finish']=choice['finish_reason']
                    self.wfile.write(f'{len(line):X}\r\n'.encode()+line+b'\r\n')
                    self.wfile.flush()
                    if (fault_requested and call['bodySeen'] and not call['doneSeen'] and
                            not call.get('finish') and line in (b'\n',b'\r\n')):
                        # Close after forwarding a complete nonempty SSE event, before either
                        # the model finish marker or the HTTP chunked body terminator.
                        with lock:
                            call['cutAfterBody']=True
                        if advance_cancel:
                            advance_body_ready.set()
                            if not advance_release.wait(timeout=35):
                                raise TimeoutError('Desktop did not acknowledge the cancellation')
                        self.close_connection=True
                        self.connection.shutdown(socket.SHUT_WR)
                        return
                self.wfile.write(b'0\r\n\r\n')
            except (OSError,ValueError,http.client.HTTPException) as error:
                call['relayError']=type(error).__name__
                self.close_connection=True
            finally:
                upstream.close()

    def before_cold():
        with lock:
            expected = ('advance',) if advance_cancel else (
                ('connection','first-documentary') if first_launch else ('question','review'))
            for stage in expected:
                matches=[call for call in progress['calls'] if call['stage']==stage]
                if not matches or not matches[-1]['bodySeen'] or not matches[-1]['doneSeen'] or matches[-1].get('finish')!='stop':
                    raise RuntimeError(f'The real model did not complete the expected {stage} operation')
            if advance_cancel and not cancelled_advance_body_proven(progress):
                raise RuntimeError('The provider must deliver an incomplete body exactly once before the explicit retry')
            progress['cold']=True

    def release_question_interruption():
        with lock:
            calls=progress['interruptedCalls']
            cut=[call for call in calls if call.get('cutAfterBody')]
            if len(cut)!=1 or not cut[0]['bodySeen'] or cut[0]['doneSeen'] or cut[0].get('finish'):
                raise RuntimeError('The fault did not interrupt a real incomplete question after body content')
            progress['interruptionReleased']=True
            return {'nonemptyProviderBodyForwarded':True,'noProviderFinishBeforeCut':True,
                    'providerCutCount':len(cut),'blockedUpstreamRetries':progress['blockedAfterInterruption']}

    server=ThreadingHTTPServer(('127.0.0.1',0),Relay)
    worker=Thread(target=server.serve_forever,daemon=True)
    worker.start()
    try:
        result=verify(out/'desktop-qa',frontend,annotations=not (first_launch or advance_cancel),bundled=bundled,appimage_launcher=appimage_launcher,
                      evidence_navigation=evidence_navigation,live={
            'archive':archive,'first_launch':first_launch,'advance_cancel':advance_cancel,'drop_cancel_ack':drop_cancel_ack,
            'relay':f'http://127.0.0.1:{server.server_port}/v1',
            'model':MODEL,'before_cold':before_cold,'check_first_focus':check_first_focus,
            'release_question_interruption':release_question_interruption if interrupt_question else None,
            'stop_question_retry':stop_question_retry,'lose_question_progress':lose_question_progress,
            'parallel_conflict':parallel_conflict})
        if progress['coldDenied'] or progress['outOfScope'] or progress['postFinishDenied']:
            raise RuntimeError('The model relay recorded an unexpected call')
        result.update(catalogConfirmed=True,noModelCallsAfterReopen=True,**model_call_totals(progress))
        (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    finally:
        advance_release.set()
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)
        (out/'model-calls.json').write_text(json.dumps(progress,indent=2,ensure_ascii=False)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    target=parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--frontend',type=Path,help='Source frontend production build')
    target.add_argument('--bundled',type=Path,help='Executable from an extracted Linux desktop package')
    target.add_argument('--appimage-launcher',type=Path,help='Launcher from an isolated AppImage test installation')
    fixture=parser.add_mutually_exclusive_group(required=True)
    fixture.add_argument('--archive',type=Path)
    fixture.add_argument('--first-launch',action='store_true',help='Test real connection and first public document from an empty library')
    parser.add_argument('--check-first-focus',action='store_true',help='Check the accessible focus label before opening the commentary drawer')
    parser.add_argument('--cancel-advance',action='store_true',help='Cancel a known public-document advance during status loss and then retry explicitly')
    parser.add_argument('--drop-cancel-ack',action='store_true',help='With --cancel-advance, lose its accepted reply in the renderer')
    parser.add_argument('--evidence-navigation',action='store_true',help='Follow both citation links after recovering the real outputs')
    parser.add_argument('--interrupt-question',action='store_true',help='Cut the first real question stream after body text and retry explicitly')
    parser.add_argument('--stop-question-retry',action='store_true',help='Cut the first real question stream and stop during native backoff')
    parser.add_argument('--lose-question-progress',action='store_true',help='Also fail renderer status reads before stopping the known question')
    parser.add_argument('--parallel-conflict',action='store_true',
                        help='Submit from the desktop while a separate client owns the archive annotation')
    args=parser.parse_args()
    run(args.out.resolve(),args.frontend.resolve() if args.frontend else None,args.archive.resolve() if args.archive else None,
        bundled=args.bundled.resolve() if args.bundled else None,
        appimage_launcher=args.appimage_launcher.resolve() if args.appimage_launcher else None,
        evidence_navigation=args.evidence_navigation,
        interrupt_question=args.interrupt_question,stop_question_retry=args.stop_question_retry,
        parallel_conflict=args.parallel_conflict,
        lose_question_progress=args.lose_question_progress,first_launch=args.first_launch,
        check_first_focus=args.check_first_focus,advance_cancel=args.cancel_advance,drop_cancel_ack=args.drop_cancel_ack)
