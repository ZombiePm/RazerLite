"""Small native notification icon; callbacks only enqueue UI actions."""
import ctypes as c
from ctypes import wintypes as w
import queue
import threading

u = c.WinDLL('user32', use_last_error=True)
k = c.WinDLL('kernel32', use_last_error=True)
shell = c.WinDLL('shell32', use_last_error=True)
PROC = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WindowClass(c.Structure):
    _fields_ = [('style', w.UINT), ('proc', PROC), ('class_extra', c.c_int),
                ('window_extra', c.c_int), ('instance', w.HINSTANCE), ('icon', w.HICON),
                ('cursor', w.HANDLE), ('background', w.HBRUSH), ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]


class NotifyData(c.Structure):
    _fields_ = [('size', w.DWORD), ('hwnd', w.HWND), ('identifier', w.UINT), ('flags', w.UINT),
                ('message', w.UINT), ('icon', w.HICON), ('tip', w.WCHAR * 128),
                ('state', w.DWORD), ('state_mask', w.DWORD), ('info', w.WCHAR * 256),
                ('version', w.UINT), ('title', w.WCHAR * 64), ('info_flags', w.DWORD),
                ('guid', c.c_byte * 16), ('balloon_icon', w.HICON)]


class Monitor(c.Structure):
    _fields_ = [('size', w.DWORD), ('rect', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]


k.GetModuleHandleW.argtypes = [w.LPCWSTR]; k.GetModuleHandleW.restype = w.HMODULE
u.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]; u.DefWindowProcW.restype = c.c_ssize_t
u.RegisterClassW.argtypes = [c.POINTER(WindowClass)]
u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
u.CreateWindowExW.restype = w.HWND
u.RegisterWindowMessageW.argtypes = [w.LPCWSTR]
u.SetTimer.argtypes = [w.HWND, c.c_size_t, w.UINT, c.c_void_p]; u.SetTimer.restype = c.c_size_t
u.KillTimer.argtypes = [w.HWND, c.c_size_t]
u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
u.DestroyWindow.argtypes = [w.HWND]
u.DestroyIcon.argtypes = [w.HICON]
u.CreateIcon.argtypes = [w.HINSTANCE, c.c_int, c.c_int, w.BYTE, w.BYTE, c.c_void_p, c.c_void_p]; u.CreateIcon.restype = w.HICON
u.GetMessageW.argtypes = [c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
u.TranslateMessage.argtypes = [c.POINTER(w.MSG)]
u.DispatchMessageW.argtypes = [c.POINTER(w.MSG)]; u.DispatchMessageW.restype = c.c_ssize_t
shell.Shell_NotifyIconW.argtypes = [w.DWORD, c.POINTER(NotifyData)]
u.GetCursorPos.argtypes = [c.POINTER(w.POINT)]
u.MonitorFromPoint.argtypes = [w.POINT, w.DWORD]; u.MonitorFromPoint.restype = w.HANDLE
u.GetMonitorInfoW.argtypes = [w.HANDLE, c.POINTER(Monitor)]
u.GetAncestor.argtypes = [w.HWND, w.UINT]; u.GetAncestor.restype = w.HWND
u.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
u.SetForegroundWindow.argtypes = [w.HWND]
u.GetForegroundWindow.restype = w.HWND


def dpi_awareness():
    try:
        u.SetProcessDpiAwarenessContext.argtypes = [c.c_void_p]
        u.SetProcessDpiAwarenessContext(c.c_void_p(-4))
    except AttributeError:
        u.SetProcessDPIAware()


def cursor_monitor():
    point = w.POINT()
    u.GetCursorPos(c.byref(point))
    handle = u.MonitorFromPoint(point, 2)
    info = Monitor(); info.size = c.sizeof(info)
    if not u.GetMonitorInfoW(handle, c.byref(info)):
        raise c.WinError(c.get_last_error())
    scale = 1.
    try:
        dpi_x, dpi_y = w.UINT(), w.UINT()
        shcore = c.WinDLL('shcore')
        shcore.GetDpiForMonitor.argtypes = [w.HANDLE, c.c_int, c.POINTER(w.UINT), c.POINTER(w.UINT)]
        if shcore.GetDpiForMonitor(handle, 0, c.byref(dpi_x), c.byref(dpi_y)) == 0:
            scale = dpi_x.value / 96
    except (AttributeError, OSError):
        pass
    return info.work, scale


def native_window(root):
    return u.GetAncestor(root.winfo_id(), 2)


def make_icon(instance):
    # Original 32px mouse silhouette with a cyan speed stripe, drawn as pixels.
    pixels = bytearray()
    mask = bytearray([255] * 128)
    for y in range(32):
        for x in range(32):
            body = ((x - 16) / 10) ** 2 + ((y - 16) / 14) ** 2 <= 1
            stripe = body and (abs(x - 16) <= 1 and 5 <= y <= 13 or 19 <= y <= 22 and 10 <= x <= 22)
            if body:
                mask[y * 4 + x // 8] &= ~(128 >> (x % 8))
            pixels.extend((220, 220, 220, 255) if body and not stripe else (220, 210, 45, 255) if stripe else (0, 0, 0, 0))
    return u.CreateIcon(instance, 32, 32, 1, 32, bytes(mask), bytes(pixels))


class TrayIcon:
    def __init__(self):
        self.events = queue.SimpleQueue()
        self.tooltip = 'RazerLite · Настроить DPI'
        self.hwnd = None
        self.ready = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self._run, name='RazerLite tray', daemon=True)
        self.thread.start()
        if not self.ready.wait(5):
            raise RuntimeError('Tray window startup timed out')
        if self.error:
            raise self.error

    def _run(self):
        icon = None
        try:
            instance = k.GetModuleHandleW(None)
            taskbar_created = u.RegisterWindowMessageW('TaskbarCreated')
            added = False
            data = NotifyData(); data.size = c.sizeof(data)
            data.identifier = 1; data.flags = 7; data.message = 0x8001
            icon = make_icon(instance)
            if not icon:raise c.WinError(c.get_last_error())
            data.icon = icon

            @PROC
            def proc(hwnd, message, wp, lp):
                nonlocal added
                if message == taskbar_created:
                    added = False
                if message == 0x8001 and lp in (0x202, 0x205, 0x400, 0x401):
                    self.events.put('toggle')
                    return 0
                if message == 0x10:
                    u.DestroyWindow(hwnd)
                    return 0
                if message == 2:
                    u.PostQuitMessage(0)
                    return 0
                if message == 0x113 or message == taskbar_created:
                    data.tip = self.tooltip[:127]
                    added = bool(shell.Shell_NotifyIconW(1 if added else 0, c.byref(data)))
                    return 0
                return u.DefWindowProcW(hwnd, message, wp, lp)

            wc = WindowClass(); wc.proc = proc; wc.instance = instance; wc.name = 'RazerLiteTrayWindow'
            if not u.RegisterClassW(c.byref(wc)):raise c.WinError(c.get_last_error())
            self.hwnd = u.CreateWindowExW(0, wc.name, 'RazerLite Tray', 0, 0, 0, 0, 0, None, None, instance, None)
            if not self.hwnd:raise c.WinError(c.get_last_error())
            data.hwnd = self.hwnd; data.tip = self.tooltip
            added = bool(shell.Shell_NotifyIconW(0, c.byref(data)))
            u.SetTimer(self.hwnd, 1, 1000, None)
            self.ready.set()
            msg = w.MSG()
            while u.GetMessageW(c.byref(msg), None, 0, 0) > 0:
                u.TranslateMessage(c.byref(msg)); u.DispatchMessageW(c.byref(msg))
            u.KillTimer(self.hwnd, 1)
            shell.Shell_NotifyIconW(2, c.byref(data))
        except Exception as error:
            self.error = error
            self.ready.set()
        finally:
            if icon:u.DestroyIcon(icon)

    def close(self):
        if self.hwnd:u.PostMessageW(self.hwnd, 0x10, 0, 0)
        self.thread.join(2)
