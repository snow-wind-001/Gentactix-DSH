"""Offline backend for the managed desktop's first documentary receipt test."""

import os

from backend import harness_engine, main
from tools.qa.document_commentary_receipt import BATTLE

if os.environ.get('GENTACTIX_QA_DOCUMENTARY_DESKTOP') != '1' or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
    raise RuntimeError('Use this fixture only with an isolated offline desktop')


def commentary(_history, world, _messages, _question, *, observer=None, **_kwargs):
    frame = world['history_replay']
    permitted = (0, 1, 2) if os.environ.get('GENTACTIX_QA_DOCUMENTARY_RECONNECT') == '1' else (0,)
    if frame['battle'] != BATTLE or frame['cursor'] not in permitted:
        raise AssertionError('Only the fixture source commentary may be generated')
    if observer:
        observer.last_finish = 'completed'
    return '', '隔离课堂档案验收。原始史料与测试解读分开呈现。'


harness_engine.ask_xuanji = commentary


def public_review(_history, world, *, observer=None, **_kwargs):
    frame = world['history_replay']
    if frame['battle'] != BATTLE or frame['cursor'] != 0:
        raise AssertionError('Only the fixture source review may be generated')
    if observer:
        observer.last_finish = 'completed'
    return '', '隔离课堂复盘验收。核对文书的出处和记录日期。'


harness_engine.get_strategic_review = public_review
app = main.app
