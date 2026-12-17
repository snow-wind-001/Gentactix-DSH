"""Hold one public-document narration before its checkpoint is written."""

import os
from pathlib import Path
from threading import Event

from backend import harness_engine, main
from tools.qa.document_commentary_receipt import BATTLE

if (os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0' or not any(
        part.startswith('documentary-advance-wait-') for part in Path(os.environ['GENTACTIX_SESSION_DIR']).parts)):
    raise RuntimeError('Use an isolated public-documentary fixture directory')

app = main.app
entered, release = Event(), Event()


@app.get('/__qa/documentary-wait')
def wait_state():
    return {'entered':entered.is_set(), 'released':release.is_set()}


@app.post('/__qa/documentary-wait')
def release_wait():
    release.set()
    return {'released':True}


@app.post('/__qa/documentary-wait/reset')
def reset_wait():
    if not release.is_set():
        raise RuntimeError('Release the previous fixture before resetting it')
    release.clear()
    entered.clear()
    return {'reset':True}


def commentary(_history, world, _messages, _question, *, observer=None, **_kwargs):
    frame = world['history_replay']
    if frame['battle'] != BATTLE or frame['cursor'] not in (0, 1):
        raise AssertionError('Only the designated public documentary is allowed')
    if frame['cursor'] == 1:
        entered.set()
        if not release.wait(35):
            raise RuntimeError('QA timed out waiting for the document fixture')
    if observer:
        if observer.cancel_requested:
            raise RuntimeError('harness 未完成（finish_reason=aborted），本次输出已拒收')
        observer.last_finish = 'completed'
    return '', f'公开文书第 {frame["cursor"]+1} 条的测试讲解。'


harness_engine.ask_xuanji = commentary
