"""Hold only the progress GET of an isolated, offline QA archive."""

import asyncio
import os
from pathlib import Path
import re
from typing import Literal

from fastapi import Path as ApiPath
from starlette.responses import JSONResponse

from backend.main import app as core

root = Path(os.environ['GENTACTIX_SESSION_DIR'])
if (os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0' or
        not any(part.startswith('progress-reload-') for part in root.parts)):
    raise RuntimeError('Use a private no-model archive profile for this fixture')

gates = {}


@core.post('/__qa/progress-reload/{sid}')
async def set_gate(action: Literal['hold', 'fail', 'pass'], sid: str = ApiPath(pattern=r'^[a-f0-9]{12}$')):
    if action == 'hold':
        gates[sid] = {'mode':'hold','started':0,'waiting':0,'disconnected':0,'release':asyncio.Event()}
    else:
        gate = gates[sid]
        gate['mode'] = action
        gate['release'].set()
    return {'mode':gates[sid]['mode']}


@core.get('/__qa/progress-reload/{sid}')
async def read_gate(sid: str = ApiPath(pattern=r'^[a-f0-9]{12}$')):
    return {key:value for key,value in gates[sid].items() if key != 'release'}


async def _disconnect(receive):
    # GET first delivers its empty request body, then a real disconnect.
    while (await receive())['type'] != 'http.disconnect':
        pass


async def app(scope, receive, send):
    match = (scope['type'] == 'http' and scope['method'] == 'GET' and
             re.fullmatch(r'/api/sessions/([a-f0-9]{12})/progress',scope['path']))
    gate = gates.get(match[1]) if match else None
    if gate is not None:
        gate['started'] += 1
        if gate['mode'] == 'hold':
            gate['waiting'] += 1
            released = asyncio.create_task(gate['release'].wait())
            disconnected = asyncio.create_task(_disconnect(receive))
            tasks = (released,disconnected)
            try:
                finished,_ = await asyncio.wait(tasks,timeout=25,return_when=asyncio.FIRST_COMPLETED)
                if disconnected in finished:
                    gate['disconnected'] += 1
                    return
                if not finished:
                    await JSONResponse({'detail':'isolated gate timed out'},status_code=504)(scope,receive,send)
                    return
            finally:
                gate['waiting'] -= 1
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
        if gate['mode'] == 'fail':
            # Preserve the live route's CORS behavior when testing a real 503.
            origin = dict(scope.get('headers',[])).get(b'origin',b'').decode('ascii')
            headers = {'Access-Control-Allow-Origin':origin} if re.fullmatch(r'http://127\.0\.0\.1:\d+',origin) else {}
            await JSONResponse({'detail':'isolated progress service unavailable'},
                               status_code=503,headers=headers)(scope,receive,send)
            return
    await core(scope,receive,send)
