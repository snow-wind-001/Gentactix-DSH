"""Return blank-looking successful completions for isolated public reading QA."""

from collections import Counter
import os
from pathlib import Path
from types import SimpleNamespace

from backend import harness_engine, main


directory = Path(os.environ['GENTACTIX_SESSION_DIR'])
if os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0' or not any(
        part.startswith('documentary-hidden-body-') for part in directory.parts):
    raise RuntimeError('Use a private public-documentary fixture directory')

app = main.app
attempts = Counter()
visible = {
    '史料事件重现':'公开文书讲解。这里只说明原文和出处。',
    '璇玑问答':'公开文书回答。原文的日期可在出处中核对。',
    '战略复盘':'公开文书复盘。原文与讲解分别保存。',
}


def reply(_prompt, *_args, observer=None, native_context=None, **_kwargs):
    world = (native_context or {}).get('session', {}).get('war_state', {})
    frame = world.get('history_replay') or {}
    if '受降总览' not in frame.get('battle', '') or observer is None or observer.label not in visible:
        raise AssertionError('Fixture is limited to reading the public surrender documents')
    label = observer.label
    attempts[label] += 1
    body = '\ufeff \u200b\n' if attempts[label] % 2 else visible[label]
    with (directory.parent/'fixture-calls.log').open('a', encoding='utf-8') as log:
        log.write(label+'\n')
    observer.last_finish = 'completed'
    return harness_engine._gate(SimpleNamespace(finish_reason='completed', final_response=body, events=[]))


harness_engine._run_brain = reply
# Review also prepares a role before requesting its body. Keep it offline.
harness_engine.get_role_session = lambda _role_id: SimpleNamespace()
