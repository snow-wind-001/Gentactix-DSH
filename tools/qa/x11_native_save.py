"""Operate owned desktop dialogs on a private Xvfb display."""
import ctypes
from pathlib import Path
import re
import subprocess
import time


def window_tree(env):
    # A dialog can close between the X server's window listing and xwininfo
    # querying that ID. Retry the snapshot when that specific race occurs.
    for _ in range(4):
        result = subprocess.run(['xwininfo','-root','-tree'],env=env,text=True,capture_output=True,timeout=5)
        if result.returncode==0:
            return result.stdout
        if 'Bad Drawable' not in result.stderr and 'Bad Window' not in result.stderr:
            break
        time.sleep(0.035)
    result.check_returncode()


def _owned_dialog(env, owner, pattern):
    matches = []
    for match in re.finditer(pattern,window_tree(env),re.M):
        window = match.group(1)
        properties = subprocess.run(['xprop','-id',window,'_NET_WM_PID','WM_TRANSIENT_FOR','_NET_WM_WINDOW_TYPE'],
                                    env=env,text=True,capture_output=True,timeout=5)
        if properties.returncode:
            continue
        pid = re.search(r'_NET_WM_PID\(CARDINAL\) = (\d+)',properties.stdout)
        if pid and int(pid.group(1))==owner and '_NET_WM_WINDOW_TYPE_DIALOG' in properties.stdout:
            matches.append((int(window,16),properties.stdout))
    if len(matches)>1:
        raise AssertionError('More than one matching owned X11 dialog')
    return matches[0] if matches else None


def save_dialog(env, owner):
    return _owned_dialog(env,owner,r'^\s*(0x[0-9a-f]+) "(保存战局备份|Save As|Save File|blob:file:///[^"]+)"')


def overwrite_dialog(env, owner):
    return _owned_dialog(env,owner,r'^\s*(0x[0-9a-f]+) "确认覆盖备份"')


def save_error_dialog(env, owner, title=None):
    if title is not None:
        return _owned_dialog(env,owner,r'^\s*(0x[0-9a-f]+) "'+re.escape(title)+r'"')
    return _owned_dialog(env,owner,
        r'^\s*(0x[0-9a-f]+) "(备份未保存|目标备份已变化|备份目录不可写|备份磁盘空间不足|备份磁盘写入失败|'
        r'备份已保存，存储同步未确认|备份目标不可用|此位置无法安全新建备份|保存战局备份)"')


def renderer_recovery_dialog(env, owner):
    return _owned_dialog(env,owner,r'^\s*(0x[0-9a-f]+) "GenTactix-DSH 窗口恢复"')


def owned_reader_window(env, owner):
    name = env.get('DISPLAY', '')
    if not re.fullmatch(r':\d+', name):
        raise ValueError('Use the private test display')
    candidates = []
    for match in re.finditer(r'^\s*(0x[0-9a-f]+) "GenTactix-DSH [^"]*历史战役推演工作台"',
                             window_tree(env), re.M):
        window = match[1]
        properties = subprocess.check_output(['xprop', '-id', window, '_NET_WM_PID', '_NET_WM_WINDOW_TYPE'],
                                             env=env, text=True, timeout=5)
        pid = re.search(r'_NET_WM_PID\(CARDINAL\) = (\d+)', properties)
        if pid and int(pid[1]) == owner and '_NET_WM_WINDOW_TYPE_NORMAL' in properties:
            candidates.append(window)
    if len(candidates) != 1:
        raise RuntimeError('Expected exactly one app-owned reader window on the private display')
    return candidates[0]


def resize_owned_reader(env, owner, width, height):
    """Resize only the reader belonging to the test process on its Xvfb display."""
    if not (900 <= width <= 1530 and 650 <= height <= 980):
        raise ValueError('Use a supported reader size')
    window = owned_reader_window(env, owner)
    name = env['DISPLAY']
    x11 = ctypes.CDLL('libX11.so.6')
    pointer = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = pointer
    x11.XCloseDisplay.argtypes = [pointer]
    x11.XResizeWindow.argtypes = [pointer, ctypes.c_ulong, ctypes.c_uint, ctypes.c_uint]
    x11.XSync.argtypes = [pointer, ctypes.c_int]
    display = x11.XOpenDisplay(name.encode('ascii'))
    if not display:
        raise RuntimeError('Could not open the private display')
    try:
        x11.XResizeWindow(display, int(window, 16), width, height)
        x11.XSync(display, 0)
    finally:
        x11.XCloseDisplay(display)
    info = subprocess.check_output(['xwininfo', '-id', window], env=env, text=True, timeout=5)
    dimensions = dict(re.findall(r'^\s*(Width|Height):\s*(\d+)\s*$', info, re.M))
    if dimensions != {'Width':str(width), 'Height':str(height)}:
        raise RuntimeError('The native window did not reach the requested client size')
    return {'window':window, 'width':width, 'height':height}


def reader_menu_shortcut(env, owner, window, key):
    """Exercise only the two documented menu accelerators on our X11 reader."""
    if key not in ('n', 'comma') or owned_reader_window(env, owner) != window:
        raise ValueError('Use an allowed accelerator in the owned reader window')
    x11 = ctypes.CDLL('libX11.so.6')
    xtest = ctypes.CDLL('libXtst.so.6')
    pointer = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = pointer
    x11.XCloseDisplay.argtypes = [pointer]
    x11.XSetInputFocus.argtypes = [pointer,ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong]
    x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XKeysymToKeycode.argtypes = [pointer,ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XSync.argtypes = [pointer,ctypes.c_int]
    xtest.XTestFakeKeyEvent.argtypes = [pointer,ctypes.c_uint,ctypes.c_int,ctypes.c_ulong]
    display = x11.XOpenDisplay(env['DISPLAY'].encode('ascii'))
    if not display:
        raise RuntimeError('Could not open the private display')
    pressed = []
    try:
        x11.XSetInputFocus(display,int(window,16),1,0)
        for name in ('Control_L', key):
            code = x11.XKeysymToKeycode(display,x11.XStringToKeysym(name.encode('ascii')))
            if not code or not xtest.XTestFakeKeyEvent(display,code,True,0):
                raise RuntimeError(f'Could not send X11 key {name}')
            pressed.append(code)
    finally:
        for code in reversed(pressed):
            xtest.XTestFakeKeyEvent(display,code,False,0)
        x11.XSync(display,0)
        x11.XCloseDisplay(display)


def dialog_keys(env, window, *, destination=None, owner, overwrite=False, replace=False, save_error=False,
                renderer_reopen=False, save_error_title=None):
    """Send keys only to an identified owned dialog on the selected display."""
    name = env.get('DISPLAY','')
    if not re.fullmatch(r':\d+',name):
        raise AssertionError('Use the private Xvfb display for this test')
    if renderer_reopen and (destination is not None or overwrite or replace or save_error):
        raise ValueError('The renderer recovery action opens only the owned application window')
    probe = (renderer_recovery_dialog if renderer_reopen else save_error_dialog if save_error else
             overwrite_dialog if overwrite else save_dialog)
    if save_error_title is not None and not save_error:
        raise ValueError('A save error title selects only an owned save error dialog')
    owned = save_error_dialog(env,owner,save_error_title) if save_error_title is not None else probe(env,owner)
    if not owned or owned[0]!=window:
        raise AssertionError('The identified private desktop dialog was not found')
    if replace and (not overwrite or destination is not None):
        raise ValueError('Replace is only available in the test overwrite confirmation')
    x = ctypes.CDLL('libX11.so.6')
    xtest = ctypes.CDLL('libXtst.so.6')
    pointer = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XOpenDisplay.restype = pointer
    x.XCloseDisplay.argtypes = [pointer]
    x.XSetInputFocus.argtypes = [pointer,ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong]
    x.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x.XStringToKeysym.restype = ctypes.c_ulong
    x.XKeysymToKeycode.argtypes = [pointer,ctypes.c_ulong]
    x.XKeysymToKeycode.restype = ctypes.c_ubyte
    x.XSync.argtypes = [pointer,ctypes.c_int]
    window_ref = ctypes.POINTER(ctypes.c_ulong)
    int_ref = ctypes.POINTER(ctypes.c_int)
    x.XQueryPointer.argtypes = [pointer,ctypes.c_ulong,window_ref,window_ref,int_ref,int_ref,
                               int_ref,int_ref,ctypes.POINTER(ctypes.c_uint)]
    x.XDefaultRootWindow.argtypes = [pointer]
    x.XDefaultRootWindow.restype = ctypes.c_ulong
    xtest.XTestFakeKeyEvent.argtypes = [pointer,ctypes.c_uint,ctypes.c_int,ctypes.c_ulong]
    xtest.XTestFakeMotionEvent.argtypes = [pointer,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_ulong]
    xtest.XTestFakeButtonEvent.argtypes = [pointer,ctypes.c_uint,ctypes.c_int,ctypes.c_ulong]
    display = x.XOpenDisplay(name.encode('ascii'))
    if not display:
        raise AssertionError('Could not open the private Xvfb display')

    def toggle(key, pressed):
        code = x.XKeysymToKeycode(display,x.XStringToKeysym(key.encode('ascii')))
        if not code or not xtest.XTestFakeKeyEvent(display,code,pressed,0):
            raise AssertionError(f'Could not send X11 key {key}')

    def press(key, modifier=None):
        if modifier:
            toggle(modifier,True)
        toggle(key,True)
        toggle(key,False)
        if modifier:
            toggle(modifier,False)

    def click_button(width,height,x_offset,y_offset):
        result = subprocess.check_output(['xwininfo','-id',hex(window)],env=env,text=True,timeout=5)
        properties = dict(re.findall(r'^\s*(Absolute upper-left [XY]|Width|Height):\s*(\d+)\s*$',
                                     result,re.M))
        if (properties.get('Width'),properties.get('Height'))!=(str(width),str(height)):
            raise AssertionError('Unexpected size for the private GTK save dialog')
        # The test display has no desktop window manager. Verify the pointer
        # resolves to this exact top-level window before clicking its Save button.
        column = int(properties['Absolute upper-left X']) + x_offset
        row = int(properties['Absolute upper-left Y']) + y_offset
        if not xtest.XTestFakeMotionEvent(display,-1,column,row,0):
            raise AssertionError('Could not move the test pointer')
        x.XSync(display,0)
        root = ctypes.c_ulong()
        child = ctypes.c_ulong()
        positions = [ctypes.c_int() for _ in range(4)]
        mask = ctypes.c_uint()
        if not x.XQueryPointer(display,x.XDefaultRootWindow(display),ctypes.byref(root),
                               ctypes.byref(child),*(ctypes.byref(pos) for pos in positions),
                               ctypes.byref(mask)) or child.value!=window:
            raise AssertionError('The native save button is not under the test pointer')
        if not all(xtest.XTestFakeButtonEvent(display,1,state,0) for state in (1,0)):
            raise AssertionError('Could not click the native save button')

    try:
        x.XSetInputFocus(display,window,2,0)
        x.XSync(display,0)
        if renderer_reopen:
            press('Return')
        elif replace:
            click_button(438,130,327,107)
        elif destination is None:
            press('Escape')
        else:
            target = Path(destination)
            if target.parent!=Path(env['HOME']) or not re.fullmatch(r'[-A-Za-z0-9 ._]+',target.name):
                raise ValueError('Choose an ASCII filename in the private desktop home')
            # GTK opens with its filename field selected in this disposable
            # home. Enter a filename, not a path into the name field.
            press('a','Control_L')
            aliases = {'.':'period',' ':'space','-':'minus','_':'minus'}
            for char in target.name:
                press(aliases.get(char,char.lower()),'Shift_L' if char.isupper() or char=='_' else None)
            x.XSync(display,0)
            time.sleep(0.2)
            if target.is_file():
                # GTK suggests the existing file in a completion popup.
                # Leave the name entry before clicking Save so the popup's
                # grab does not consume the click intended for the button.
                press('Tab')
                x.XSync(display,0)
                time.sleep(0.15)
            click_button(1124,822,1075,799)
        x.XSync(display,0)
    finally:
        x.XCloseDisplay(display)
