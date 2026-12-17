"""Local QA only: temporarily block access to a dedicated checkpoint directory."""
import os
from pathlib import Path
from threading import Lock

from backend import main
from fastapi import HTTPException


root = Path(os.environ['GENTACTIX_SESSION_DIR']).resolve()
if (root.parent.parent != Path('/tmp') or not root.parent.name.startswith('gtx-save-management-')
        or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0'):
    raise RuntimeError('Use an isolated temporary QA directory with the native runtime off')

app = main.app
guard = Lock()
held = root.with_name(root.name + '.qa-held')
marker = b'QA checkpoint directory blocker'


@app.post('/__qa/block-checkpoints')
def block_checkpoints():
    with guard:
        if held.exists() or (root.exists() and not root.is_dir()):
            raise HTTPException(409, 'QA directory already blocked')
        root.mkdir(parents=True, exist_ok=True)
        root.rename(held)
        try:
            root.write_bytes(marker)
        except OSError:
            held.rename(root)
            raise
    return {'blocked':True}


@app.delete('/__qa/block-checkpoints')
def release_checkpoints():
    with guard:
        if not held.exists():
            return {'restored':False}
        if not root.is_file() or root.read_bytes() != marker:
            raise HTTPException(409, 'QA blocker has changed')
        root.unlink()
        held.rename(root)
    return {'restored':True}
