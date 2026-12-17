"""QA-only interrupted-output fixture for documentary commentary."""
import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from backend import harness_engine, main
from fastapi import HTTPException


root = Path(os.environ['GENTACTIX_SESSION_DIR']).resolve()
if not any(path.name.startswith('gtx-doc-commentary-') for path in root.parents) or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
    raise RuntimeError('Use the isolated documentary QA store with the native runtime off')

app = main.app
entered = Event()
release = Event()


@app.post('/__qa/release-interrupted-commentary')
def release_interrupted_commentary():
    if not entered.is_set():
        raise HTTPException(409,'fixture has not entered commentary')
    release.set()
    return {'released':True}


def commentary(_history, world, _messages, _question, *, observer=None, **_kwargs):
    archive = world.get('history_replay') or {}
    if '受降总览' not in (archive.get('battle') or ''):
        raise AssertionError('fixture is limited to the documentary archive')
    if archive['cursor'] == 1 and not entered.is_set():
        entered.set()
        if not release.wait(40):
            raise RuntimeError('documentary fixture timeout')
        return harness_engine._gate(SimpleNamespace(finish_reason='max-tokens',events=[],
            final_response='不得保存的半句夹具'))
    if observer:
        observer.last_finish = 'completed'
    return '', f'夹具讲解第 {archive["cursor"]+1} 条，以固定史料原文和出处为准。'


harness_engine.ask_xuanji = commentary
