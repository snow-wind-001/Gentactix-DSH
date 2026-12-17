#!/usr/bin/env python3
"""Linux compatibility entry for upstream AFSIM_MCP's executable-path setting."""
import os
from pathlib import Path
import sys
from launch import PROJECT, configured_timeout_seconds, layout, run_mission


if __name__ == '__main__':
    try:
        paths = layout(Path(os.environ.get('GENTACTIX_PROJECT_ROOT', PROJECT)))
        timeout = configured_timeout_seconds()
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(run_mission(sys.argv[1:], paths=paths, timeout=timeout))
