"""Check candidate confirmation and explicit question submission in real browsers."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from threading import Thread
import time
from urllib.request import urlopen

from tools.qa.documentary_backup_transfer import ENGINES, ROOT
from tools.qa.document_commentary_receipt import StaticPreview
from verify_documentary_concurrency import backend, seeded_session


@contextmanager
def native_ime_environment(out, env, enabled, *, use_chrome):
    if not enabled:
        yield env,None
        return
    chrome = (shutil.which('google-chrome') or shutil.which('chromium')) if use_chrome else None
    if use_chrome and not chrome:
        raise RuntimeError('The native IME check needs a headful Chrome or Chromium binary')
    # The normal CLI launches this child under its own Xvfb and D-Bus session.
    # Do not touch the user's X display, profile, or input method configuration.
    env={**env,'XDG_CONFIG_HOME':str(out/'ime-config'),'XDG_CACHE_HOME':str(out/'ime-cache'),
         'XDG_DATA_HOME':str(out/'ime-data'),'XDG_RUNTIME_DIR':str(out/'ime-runtime'),
         'GDK_BACKEND':'x11','GTK_IM_MODULE':'fcitx','GIO_USE_VFS':'local','GTK_USE_PORTAL':'0','NO_AT_BRIDGE':'1',
         'XMODIFIERS':'@im=fcitx','GENTACTIX_QA_NATIVE_IME':'1'}
    (out/'ime-runtime').mkdir(mode=0o700)
    config=out/'ime-config'/'fcitx5'/'profile'
    config.parent.mkdir(parents=True)
    config.write_text('[Groups/0]\nName=Default\nDefault Layout=us\nDefaultIM=pinyin\n\n'
                      '[Groups/0/Items/0]\nName=keyboard-us\nLayout=\n\n'
                      '[Groups/0/Items/1]\nName=pinyin\nLayout=\n\n[GroupOrder]\n0=Default\n')
    with (out/'fcitx.log').open('w',encoding='utf-8') as log:
        daemon=subprocess.Popen(['fcitx5','-D','--disable','cloudpinyin,wayland,waylandim'],env=env,stdout=log,stderr=log)
        try:
            for _ in range(50):
                # Asking fcitx5-remote too early can auto-activate a second
                # service before our private, configured process starts.
                status=subprocess.run(['dbus-send','--session','--print-reply=literal',
                    '--dest=org.freedesktop.DBus','/org/freedesktop/DBus',
                    'org.freedesktop.DBus.NameHasOwner','string:org.fcitx.Fcitx5'],
                    env=env,capture_output=True,text=True,timeout=2)
                owns_name=status.returncode==0 and status.stdout.split()[-1:]==['true']
                if owns_name:
                    break
                if daemon.poll() is not None:
                    break
                time.sleep(.1)
            else:
                raise RuntimeError('The isolated input method did not start')
            if daemon.poll() is not None or not owns_name:
                raise RuntimeError('The isolated input method exited')
            yield env,chrome
        finally:
            if daemon.poll() is None:
                daemon.terminate()
                try:
                    daemon.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    daemon.kill()
                    daemon.wait(timeout=5)


@contextmanager
def native_electron(out, frontend, api, env, enabled):
    if not enabled:
        yield None
        return
    from tools.qa.fixed_reader_process_lifecycle import wait_for

    stage = out/'source-desktop'
    shutil.copytree(ROOT/'frontend/electron',stage/'electron')
    shutil.copytree(frontend,stage/'dist')
    shutil.copytree(ROOT/'frontend/public/icons',stage/'public/icons')
    shutil.copy2(ROOT/'frontend/package.json',stage/'package.json')
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        debug_port = listener.getsockname()[1]
    target = (stage/'dist/index.html').as_uri()
    debug = f'http://127.0.0.1:{debug_port}'
    electron = ROOT/'frontend/node_modules/electron/dist/electron'
    options = [str(electron),f'--remote-debugging-port={debug_port}','--ozone-platform=x11',
               '--proxy-server=http://127.0.0.1:9','--password-store=basic',str(stage)]
    shell_env = {**env,'GENTACTIX_PORT':api.rsplit(':',1)[1],'GENTACTIX_NATIVE_RUNTIME':'0',
                 'GENTACTIX_PYTHON':sys.executable,'GENTACTIX_PROJECT_ROOT':str(out),
                 'GENTACTIX_DESKTOP_DATA':str(out/'desktop-data')}
    shell_env.pop('VITE_DEV_SERVER_URL',None)
    with (out/'electron.log').open('wb') as log:
        process = subprocess.Popen(options,env=shell_env,cwd=ROOT,stdout=log,stderr=log)
        try:
            def rendered():
                if process.poll() is not None:
                    raise RuntimeError(f'Private Electron exited before page load ({process.returncode})')
                try:
                    with urlopen(debug+'/json/list',timeout=1) as response:
                        return any(frame.get('url')==target for frame in json.load(response))
                except OSError:
                    return False
            wait_for(rendered,seconds=22)
            yield {'debug':debug,'page':target,'owner':process.pid}
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def verify(out,frontend,engines,cache,baseline,native_ime=False,electron_ime=False):
    out.mkdir(parents=True,exist_ok=False)
    cli=shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli available before running this test')
    playwright=Path(cli).resolve().parent/'node_modules/playwright-core'
    env={**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    results=[]
    with (ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web,
          native_ime_environment(out,env,native_ime or electron_ime,use_chrome=native_ime) as (browser_env,chrome)):
        worker=Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder=out/engine
                folder.mkdir()
                with backend(folder,'archive') as api:
                    sid=seeded_session(api)
                    with native_electron(folder,frontend,api,browser_env,electron_ime) as desktop:
                        scope=dict(front=f'http://127.0.0.1:{web.server_port}',api=api,sid=sid,engine=engine,baseline=baseline,
                                   nativeChrome=chrome if not desktop else None,nativeDesktop=desktop,python=sys.executable)
                        run=subprocess.run(['node',str(ROOT/'tools/qa/documentary_question_ime.mjs'),str(playwright),
                                            json.dumps(scope)],env=browser_env,capture_output=True,text=True,timeout=90)
                    (folder/'browser.log').write_text(run.stdout+run.stderr,encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} IME test failed, see {folder/"browser.log"}')
                    results.append(json.loads(run.stdout))
                    print(engine+' question input checked',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    native = parser.add_mutually_exclusive_group()
    native.add_argument('--native-ime', action='store_true', help='Use Fcitx5 Pinyin with a private X11 display and headful Chrome')
    native.add_argument('--native-electron', action='store_true', help='Use Fcitx5 Pinyin with the source Electron desktop')
    parser.add_argument('--ime-child', action='store_true', help=argparse.SUPPRESS)
    args=parser.parse_args()
    if (args.native_ime or args.native_electron) and not args.ime_child:
        command=['xvfb-run','-a','-s','-screen 0 1280x900x24','dbus-run-session','--',sys.executable,'-m',
                 'tools.qa.documentary_question_ime',*sys.argv[1:],'--ime-child']
        raise SystemExit(subprocess.run(command,check=False).returncode)
    verify(args.out.resolve(),args.frontend.resolve(),('chromium',) if args.native_ime or args.native_electron else args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,args.baseline,args.native_ime,args.native_electron)
