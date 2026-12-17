"""Local QA fixture that can pause or disconnect a real fixed-archive download mid-body."""
import asyncio
from dataclasses import dataclass, field
import os
import re

from fastapi import HTTPException, Request
from starlette.responses import StreamingResponse

from backend import main


if not os.environ.get('GENTACTIX_SESSION_DIR') or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
    raise RuntimeError('Use an isolated session directory and disable the native runtime')

app = main.app


@dataclass
class DownloadHold:
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    disconnect: bool = False


_holds: dict[str, DownloadHold] = {}


@app.post('/__qa/export-hold/{session_id}')
async def hold(session_id: str):
    if not main._SESSIONS.get(session_id, {}).get('history_source_only'):
        raise HTTPException(404, 'Fixed archive required')
    if session_id in _holds:
        raise HTTPException(409, 'Export already held')
    _holds[session_id] = DownloadHold()
    return {'held': True}


@app.delete('/__qa/export-hold/{session_id}')
async def release(session_id: str, disconnect: bool = False):
    gate = _holds.pop(session_id, None)
    if gate:
        gate.disconnect = disconnect
        gate.ready.set()
    return {'released': gate is not None}


@app.middleware('http')
async def hold_download_body(request: Request, call_next):
    match = re.fullmatch(r'/api/sessions/([a-f0-9]{12})/export', request.url.path)
    gate = _holds.get(match[1]) if match and request.method == 'GET' else None
    response = await call_next(request)
    if not gate or response.status_code != 200:
        return response

    async def chunks():
        first = True
        async for chunk in response.body_iterator:
            if first and chunk:
                first = False
                cutoff = min(2 * 1024 * 1024, max(1, len(chunk) // 2))
                yield chunk[:cutoff]
                await asyncio.wait_for(gate.ready.wait(), timeout=90)
                if gate.disconnect:
                    # Keep the original Content-Length and abort after the partial
                    # response. Uvicorn closes the already-started HTTP connection.
                    raise ConnectionAbortedError('QA: interrupted archive download body')
                chunk = chunk[cutoff:]
            if chunk:
                yield chunk

    return StreamingResponse(chunks(), headers=dict(response.headers), status_code=response.status_code)
