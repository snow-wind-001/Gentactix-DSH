"""Return one guarded-read outage per fixed archive on a QA-only backend."""

import os
import re
from urllib.parse import parse_qs

from fastapi.responses import JSONResponse

from backend.main import app as production_app


if not os.environ.get('GENTACTIX_SESSION_DIR') or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
    raise RuntimeError('Use an isolated session directory and disable the native runtime')

_failed = set()


async def app(scope, receive, send):
    if scope['type'] == 'http' and scope.get('method') == 'GET':
        match = re.fullmatch(r'/api/sessions/([0-9a-f]{12})',scope['path'])
        query = parse_qs(scope['query_string'])
        if match and query.get(b'check') == [b'advance'] and match[1] not in _failed:
            _failed.add(match[1])
            origin = dict(scope['headers']).get(b'origin',b'')
            headers = {'Access-Control-Allow-Origin':origin.decode()} if re.fullmatch(rb'http://127\.0\.0\.1:\d+',origin) else {}
            await JSONResponse({'detail':'QA terminal read unavailable'},status_code=503,headers=headers)(scope,receive,send)
            return
    await production_app(scope,receive,send)
