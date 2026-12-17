"""Send native key events only inside the isolated Linux IME test display."""

from ctypes import CDLL, c_char_p, c_int, c_uint, c_ulong, c_void_p
import os
import re
import sys
import time


def keys(names):
    if os.environ.get('GENTACTIX_QA_NATIVE_IME') != '1' or not os.environ.get('DISPLAY'):
        raise RuntimeError('Use the dedicated Xvfb IME test')
    x11=CDLL('libX11.so.6')
    xtest=CDLL('libXtst.so.6')
    x11.XOpenDisplay.argtypes=[c_char_p]
    x11.XOpenDisplay.restype=c_void_p
    x11.XStringToKeysym.argtypes=[c_char_p]
    x11.XStringToKeysym.restype=c_ulong
    x11.XKeysymToKeycode.argtypes=[c_void_p,c_ulong]
    x11.XKeysymToKeycode.restype=c_uint
    x11.XSync.argtypes=[c_void_p,c_int]
    x11.XCloseDisplay.argtypes=[c_void_p]
    xtest.XTestFakeKeyEvent.argtypes=[c_void_p,c_uint,c_int,c_ulong]
    xtest.XTestFakeKeyEvent.restype=c_int
    display=x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError('Could not open isolated X display')
    try:
        for name in names:
            symbol=x11.XStringToKeysym(name.encode('ascii'))
            code=x11.XKeysymToKeycode(display,symbol)
            if not code:
                raise ValueError('Unknown test key')
            if not xtest.XTestFakeKeyEvent(display,code,1,0) or not xtest.XTestFakeKeyEvent(display,code,0,8):
                raise RuntimeError('Could not send native X11 input')
            x11.XSync(display,0)
            time.sleep(.035)
    finally:
        x11.XCloseDisplay(display)


def focus_workbench(owner):
    if os.environ.get('GENTACTIX_QA_NATIVE_IME') != '1' or not re.fullmatch(r':\d+',os.environ.get('DISPLAY','')):
        raise RuntimeError('Use the dedicated Xvfb IME test')
    from tools.qa.x11_native_save import owned_reader_window, window_tree

    if owner:
        window = owned_reader_window(os.environ,int(owner))
    else:
        windows = re.findall(r'^\s*(0x[0-9a-f]+) "GenTactix-DSH [^"]*历史战役推演工作台 - (?:Google Chrome|Chromium)"',
                             window_tree(os.environ), re.M)
        if len(windows)!=1:
            raise RuntimeError('Expected one Chrome workbench on the private display')
        window = windows[0]
    x11=CDLL('libX11.so.6')
    x11.XOpenDisplay.argtypes=[c_char_p]
    x11.XOpenDisplay.restype=c_void_p
    x11.XSetInputFocus.argtypes=[c_void_p,c_ulong,c_int,c_ulong]
    x11.XCloseDisplay.argtypes=[c_void_p]
    x11.XSync.argtypes=[c_void_p,c_int]
    display=x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError('Could not open isolated X display')
    try:
        x11.XSetInputFocus(display,int(window,16),1,0)
        x11.XSync(display,0)
    finally:
        x11.XCloseDisplay(display)


if __name__=='__main__':
    if sys.argv[1:2]==['--focus-workbench']:
        focus_workbench(sys.argv[2])
    else:
        keys(sys.argv[1:])
