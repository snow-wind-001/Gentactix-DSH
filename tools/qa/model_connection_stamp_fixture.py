"""Private ASGI fixture: pause the test result without running a model."""

import os
from threading import Event, Lock
from types import SimpleNamespace

from fastapi import HTTPException

from backend import harness_engine, llm_transport, main

if os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0' or not all(os.environ.get(key) for key in (
    'GENTACTIX_LLM_CONFIG','GENTACTIX_VAULT_KEY_FILE','GENTACTIX_SESSION_DIR',
)):
    raise RuntimeError('Use an isolated backend with the native runtime disabled')

app = main.app
lock = Lock()
arm = None
called_models = []


@app.post('/__qa/model-test-hold')
def hold(value: dict):
    global arm
    outcome = value.get('outcome')
    if outcome not in ('success', 'failure'):
        raise HTTPException(422, 'Invalid fixture outcome')
    with lock:
        if arm is not None:
            raise HTTPException(409, 'A fixture request is already armed')
        arm = SimpleNamespace(outcome=outcome, entered=Event(), released=Event())
    return {'armed':True}


@app.get('/__qa/model-test-state')
def state():
    with lock:
        return {'waiting': arm is not None and arm.entered.is_set(), 'calls':list(called_models)}


@app.post('/__qa/model-test-release')
def release():
    with lock:
        if arm is None or not arm.entered.is_set():
            raise HTTPException(409, 'No held fixture request')
        arm.released.set()
    return {'released':True}


def model_test_response(*_args, role, **_kwargs):
    global arm
    if role != 'connection-test':
        raise RuntimeError('The fixture only handles a model connection test')
    with lock:
        called_models.append(harness_engine.LLM_MODEL)
        current = arm
        if current is not None:
            current.entered.set()
    if current is not None:
        try:
            if not current.released.wait(12):
                raise RuntimeError('Fixture wait expired')
            if current.outcome == 'failure':
                raise harness_engine.HarnessRunError('隔离测试服务的连接失败')
        finally:
            with lock:
                arm = None
    return SimpleNamespace(final_response='{"status":"ok"}', finish_reason='completed')


harness_engine._run_brain = model_test_response
llm_transport.model_catalog_status = lambda *_: 'listed'
