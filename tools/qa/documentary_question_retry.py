"""Verify documentary receipts and cancellation in isolated browser engines."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import StaticPreview, seeded_session, submit
from verify_documentary_concurrency import backend, read


def verify(frontend, out, baseline=False, trimmed=False, restarted=False, drafts=False, launch=False,
           cancel_launch=False, cancel_question=False, review_receipt=False, review_source=False,
           reload_questions=False, parallel_import=False, parallel_delete=False, retry_stop=False, progress_loss_cancel=False,
           parallel_question=False, browser=None, after_conflict=False):
    out.mkdir(parents=True, exist_ok=False)
    runner = ['playwright-cli', '-s=documentary-question-retry-' + str(os.getpid()) + '-' + (browser or 'chromium'), '--raw']
    with (backend(out, 'archive', hold_launch=cancel_launch,
                  hold_question=cancel_question or parallel_import or parallel_delete or parallel_question,
                  review_receipt=review_receipt or review_source, release_question=after_conflict) as api,
          ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview):
        front = f'http://127.0.0.1:{preview.server_port}'
        serving = Thread(target=preview.serve_forever, daemon=True)
        serving.start()
        try:
            data = dict(front=front, api=api, baseline=baseline, reloadQuestions=reload_questions, retryStop=retry_stop,
                        progressLossCancel=progress_loss_cancel,afterConflict=after_conflict)
            if cancel_launch:
                data['shot'] = str(out / 'launch-cancel-controls.png')
            if cancel_question:
                data['shot'] = str(out / 'cancelled-question.png')
            if review_source:
                data['shot'] = str(out / 'review-source.png')
            if not (launch or cancel_launch):
                data['sid'] = seeded_session(api)
            if restarted:
                submit(api, '/api/sessions/' + data['sid'] + '/init', {})
            if drafts:
                data['otherSid'] = seeded_session(api)
            if review_receipt:
                data['manualSid'] = seeded_session(api)
                data['supersededSid'] = seeded_session(api)
                data['reloadSid'] = seeded_session(api)
            if parallel_import:
                data['importSid'] = seeded_session(api)
                path = '/api/sessions/' + data['importSid']
                portable = read(api, path+'/export?compact=true')
                if not read(api, path, method='DELETE')['ok']:
                    raise RuntimeError('Could not prepare an unregistered documentary archive')
                saved = out/'backup.json'
                saved.write_text(json.dumps(portable,ensure_ascii=False),encoding='utf-8')
                data['backupPath'] = str(saved)
            if parallel_delete:
                data['deleteSid'] = seeded_session(api)
            engine = ['--browser', browser] if browser else []
            # Each fixture navigates with its private API address. Opening the
            # build first without that address would touch the default backend.
            opened = subprocess.run([*runner, 'open', 'about:blank', *engine], capture_output=True, text=True, timeout=20)
            (out / 'browser-open.log').write_text(opened.stdout + opened.stderr, encoding='utf-8')
            opened.check_returncode()
            test = ('documentary_parallel_question_browser.js' if parallel_question else
                    'documentary_parallel_delete_browser.js' if parallel_delete else
                    'documentary_parallel_import_browser.js' if parallel_import else
                    'documentary_review_source_browser.js' if review_source else
                    'documentary_review_receipt_browser.js' if review_receipt else
                    'documentary_question_cancel_browser.js' if cancel_question else
                    'documentary_launch_cancel_browser.js' if cancel_launch else
                    'documentary_first_launch_browser.js' if launch else
                    'documentary_question_draft_browser.js' if drafts else
                    'documentary_restart_window_browser.js' if restarted else
                    'documentary_question_trimmed_browser.js' if trimmed else 'documentary_question_retry_browser.js')
            code = Path(__file__).with_name(test).read_text(encoding='utf-8')
            check = subprocess.run([*runner, 'run-code', f'async page => ({code})(page,{json.dumps(data)})'],
                                   capture_output=True, text=True, timeout=70)
            (out / 'browser.log').write_text(check.stdout + check.stderr, encoding='utf-8')
            check.check_returncode()
            if '### Error' in check.stdout:
                raise RuntimeError(f'Browser verification failed. See {out / "browser.log"}')
            result = json.loads(check.stdout)
            (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
            print(result, flush=True)
            return result
        finally:
            subprocess.run([*runner, 'close'], capture_output=True, timeout=15)
            preview.shutdown()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    engine_mode = parser.add_mutually_exclusive_group()
    engine_mode.add_argument('--browser', choices=('firefox', 'webkit'))
    engine_mode.add_argument('--engines', nargs='+', choices=('chromium', 'firefox', 'webkit'))
    parser.add_argument('--after-conflict', action='store_true',
                        help='Check the second window after its concurrency refusal arrives')
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument('--trimmed', action='store_true')
    variants.add_argument('--restarted', action='store_true')
    variants.add_argument('--drafts', action='store_true')
    variants.add_argument('--launch', action='store_true')
    variants.add_argument('--cancel-launch', action='store_true')
    variants.add_argument('--cancel-question', action='store_true')
    cancel_modes=parser.add_mutually_exclusive_group()
    cancel_modes.add_argument('--retry-stop', action='store_true', help='Show a model retry stage before cancelling the question')
    cancel_modes.add_argument('--progress-loss-cancel', action='store_true',
                              help='Check cancellation with and without a confirmed operation ID when status reads fail')
    variants.add_argument('--review-receipt', action='store_true')
    variants.add_argument('--review-source', action='store_true')
    variants.add_argument('--reload-questions', action='store_true')
    variants.add_argument('--parallel-import', action='store_true')
    variants.add_argument('--parallel-delete', action='store_true')
    variants.add_argument('--parallel-question', action='store_true')
    args = parser.parse_args()
    if (args.retry_stop or args.progress_loss_cancel) and not args.cancel_question:
        parser.error('--retry-stop and --progress-loss-cancel require --cancel-question')
    if args.after_conflict and not args.parallel_question:
        parser.error('--after-conflict requires --parallel-question')
    if args.engines and len(set(args.engines)) != len(args.engines):
        parser.error('--engines must not contain duplicates')
    frontend, out = args.frontend.resolve(), args.out.resolve()

    def run(target, browser):
        return verify(frontend, target, args.baseline, args.trimmed, args.restarted, args.drafts,
                      args.launch, args.cancel_launch, args.cancel_question, args.review_receipt, args.review_source,
                      args.reload_questions, args.parallel_import, args.parallel_delete,args.retry_stop,args.progress_loss_cancel,
                      args.parallel_question,browser,args.after_conflict)

    if args.engines:
        out.mkdir(parents=True, exist_ok=False)
        rows = [{**run(out/engine, None if engine == 'chromium' else engine), 'engine':engine} for engine in args.engines]
        (out/'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    else:
        run(out, args.browser)
