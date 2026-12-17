"""Inject failures only at the file/directory syncs of private public archives."""

import errno
from hashlib import sha256
import os
from pathlib import Path
import re
from threading import Lock
from typing import Literal

from backend import harness_engine, main, session_store
from tools.qa.document_commentary_receipt import BATTLE


directory = Path(os.environ['GENTACTIX_SESSION_DIR']).resolve()
if (os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0' or not any(
        part.startswith('documentary-sync-') for part in directory.parts)):
    raise RuntimeError('Use an isolated source archive and disable the native runtime')

app = main.app
_file_sync = os.fsync
_directory_sync = session_store._sync_archive_directory
_lock = Lock()
_armed = {}
_events = []


@app.post('/__qa/documentary-sync/{sid}')
def arm(sid: str, phase: Literal['file','directory']):
    if not re.fullmatch(r'[a-f0-9]{12}',sid) or not (directory/(sid+'.json')).is_file():
        raise ValueError('Expected a saved archive in the QA directory')
    with _lock:
        _armed[sid] = phase
    return {'armed':phase}


@app.get('/__qa/documentary-sync/{sid}')
def probe(sid: str):
    with _lock:
        return {'events':[row for row in _events if row['sid']==sid],'armed':_armed.get(sid)}


def record(sid, phase, before):
    path = directory/(sid+'.json')
    digest = sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    with _lock:
        failed = _armed.get(sid)==phase
        if failed:
            _armed.pop(sid)
        _events.append(dict(sid=sid,phase=phase,failed=failed,visibleDigest=digest,candidatePresent=before))
    return failed


def file_sync(descriptor):
    path = Path(os.readlink(f'/proc/self/fd/{descriptor}'))
    match = re.fullmatch(r'([a-f0-9]{12})\.documentary\.tmp',path.name)
    if path.parent==directory and match and record(match[1],'file',True):
        raise OSError(errno.ENOSPC,'isolated QA checkpoint',str(path))
    return _file_sync(descriptor)


def directory_sync(parent):
    sid = getattr(session_store._ARCHIVE_WRITE_SCOPE,'session_id',None)
    if Path(parent)==directory and sid and record(sid,'directory',(directory/(sid+'.documentary.tmp')).exists()):
        raise OSError(errno.EIO,'isolated QA directory sync')
    return _directory_sync(parent)


def public_answer(_history, world, _messages, question, *, observer=None, **_kwargs):
    frame = world['history_replay']
    if frame['battle']!=BATTLE or frame['cursor'] not in (0,1):
        raise AssertionError('QA fixture only reads the first two designated public documents')
    observer.last_finish = 'completed'
    if observer.label=='璇玑问答':
        return '', '请在封存原文的日期与出处字段核对。'
    return '', f'公开文书第 {frame["cursor"]+1} 条的测试讲解。'


session_store.os.fsync = file_sync
session_store._sync_archive_directory = directory_sync
harness_engine.ask_xuanji = public_answer
