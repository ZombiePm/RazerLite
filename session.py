"""Foreground detection + Windows-key-only hook, no injection into games."""
import ctypes as c
from ctypes import wintypes as w
import json, pathlib, threading, time, queue, logging, logging.handlers
from key_filter import KeyFilter
import color_worker
ROOT=pathlib.Path(__file__).resolve().parent
SESSION_DIR=pathlib.Path('C:/ProgramData/RazerLite/session')
u=c.WinDLL('user32',use_last_error=True); k=c.WinDLL('kernel32',use_last_error=True)
LRESULT=c.c_ssize_t
HOOK=c.WINFUNCTYPE(LRESULT,c.c_int,w.WPARAM,w.LPARAM)
u.GetForegroundWindow.restype=w.HWND
u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
u.GetWindowRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
u.MonitorFromWindow.argtypes=[w.HWND,w.DWORD];u.MonitorFromWindow.restype=w.HANDLE
class Monitor(c.Structure): _fields_=[('size',w.DWORD),('rect',w.RECT),('work',w.RECT),('flags',w.DWORD)]
u.GetMonitorInfoW.argtypes=[w.HANDLE,c.POINTER(Monitor)]
k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
k.CloseHandle.argtypes=[w.HANDLE]
k.GetModuleHandleW.argtypes=[w.LPCWSTR];k.GetModuleHandleW.restype=w.HMODULE
u.SetWindowsHookExW.argtypes=[c.c_int,HOOK,w.HINSTANCE,w.DWORD];u.SetWindowsHookExW.restype=w.HANDLE
u.CallNextHookEx.argtypes=[w.HANDLE,c.c_int,w.WPARAM,w.LPARAM];u.CallNextHookEx.restype=LRESULT
u.UnhookWindowsHookEx.argtypes=[w.HANDLE]
u.GetMessageW.argtypes=[c.POINTER(w.MSG),w.HWND,w.UINT,w.UINT]
u.SetTimer.argtypes=[w.HWND,c.c_size_t,w.UINT,c.c_void_p];u.SetTimer.restype=c.c_size_t
u.KillTimer.argtypes=[w.HWND,c.c_size_t]
k.CreateMutexW.argtypes=[w.LPVOID,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE
mutex=k.CreateMutexW(None,False,'Local\\RazerLiteSession')
if not mutex or c.get_last_error()==183: raise SystemExit(0)
gaming=False;last_update=0.0
color_enabled=False
color_presses=queue.SimpleQueue()
key_filter=KeyFilter()

def foreground(cfg):
    hwnd=u.GetForegroundWindow()
    if not hwnd:return False
    pid=w.DWORD();u.GetWindowThreadProcessId(hwnd,c.byref(pid))
    h=k.OpenProcess(0x1000,False,pid.value)
    if not h:return False
    try:
        buf=c.create_unicode_buffer(32768);length=w.DWORD(len(buf))
        if not k.QueryFullProcessImageNameW(h,0,buf,c.byref(length)):return False
        name=pathlib.PureWindowsPath(buf.value).name.lower()
    finally:k.CloseHandle(h)
    if cfg['mode']=='always':return True
    if name in [x.lower() for x in cfg['exclude']]:return False
    if name in [x.lower() for x in cfg['games']]:return True
    if cfg['mode']!='fullscreen':return False
    rect=w.RECT();mi=Monitor();mi.size=c.sizeof(mi)
    if not u.GetWindowRect(hwnd,c.byref(rect)):return False
    if not u.GetMonitorInfoW(u.MonitorFromWindow(hwnd,2),c.byref(mi)):return False
    return rect.left<=mi.rect.left and rect.top<=mi.rect.top and rect.right>=mi.rect.right and rect.bottom>=mi.rect.bottom

def watch():
    global gaming,last_update,color_enabled
    while True:
        try:
            cfg=json.loads((ROOT/'config.json').read_text())
            gaming=foreground(cfg);last_update=time.monotonic()
            color_enabled=bool(cfg.get('color_button',False)) and not cfg.get('profile_sync',False)
        except Exception:
            gaming=False
            logging.exception('Foreground monitor failed')
        time.sleep(.25)

class Key(c.Structure): _fields_=[('vk',w.DWORD),('scan',w.DWORD),('flags',w.DWORD),('time',w.DWORD),('extra',c.c_size_t)]
@HOOK
def callback(code,msg,data):
    if code>=0:
        event=c.cast(data,c.POINTER(Key)).contents
        suppress,color_event=key_filter.handle(
            event.vk,msg,gaming and time.monotonic()-last_update<2,
            color_enabled,bool(event.flags & 0x10))
        if color_event is not None:
            color_presses.put((color_event,time.time_ns()))
        if suppress:return 1
    return u.CallNextHookEx(None,code,msg,data)

def renew_hook(previous=None):
    # Windows can silently remove WH_KEYBOARD_LL after a timeout. Install the
    # replacement first, on the message-loop thread, and retain press pairing.
    replacement=u.SetWindowsHookExW(13,callback,k.GetModuleHandleW(None),0)
    if not replacement:
        raise c.WinError(c.get_last_error())
    if previous:
        if not u.UnhookWindowsHookEx(previous):
            logging.warning('Replaced keyboard hook whose old handle was no longer active')
    return replacement

def run_hook_loop():
    hook=renew_hook()
    timer=0
    try:
        timer=u.SetTimer(None,0,2000,None)
        if not timer:raise c.WinError(c.get_last_error())
        msg=w.MSG()
        while True:
            result=u.GetMessageW(c.byref(msg),None,0,0)
            if result==-1:raise c.WinError(c.get_last_error())
            if result==0:break
            if msg.message==0x113 and msg.wParam==timer and not msg.hWnd:
                try:hook=renew_hook(hook)
                except OSError:logging.exception('Keyboard hook renewal failed; retrying on next timer')
            else:
                u.TranslateMessage(c.byref(msg));u.DispatchMessageW(c.byref(msg))
    finally:
        if timer:u.KillTimer(None,timer)
        u.UnhookWindowsHookEx(hook)

if __name__=='__main__':
    from tray_icon import dpi_awareness
    dpi_awareness()
    SESSION_DIR.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,handlers=[logging.handlers.RotatingFileHandler(SESSION_DIR/'session.log',maxBytes=262144,backupCount=2)])
    color_stop=threading.Event()
    threading.Thread(target=color_worker.run,args=(color_presses,SESSION_DIR/'color.json',color_stop),daemon=True).start()
    threading.Thread(target=watch,daemon=True).start()
    try:
        # GUI work must never occupy the keyboard-hook message-loop thread.
        import os
        def hook_thread():
            try:run_hook_loop()
            except Exception:
                logging.exception('Keyboard hook thread failed')
                os._exit(1) # Task Scheduler restarts the complete helper.
        threading.Thread(target=hook_thread,name='RazerLite keys',daemon=True).start()
        import tray_panel
        logging.info('Session helper started; tray DPI panel and keyboard hook renewal enabled')
        tray_panel.run(SESSION_DIR)
    finally:
        color_stop.set()
