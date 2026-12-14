"""Platform for Simple Folder Gallery."""
import math
import os
import sys
from PySide6.QtWidgets import QApplication, QMainWindow
from sfg.dialogs import notice


def protect_password(data, decrypt=False):
    # DPAPI uses the current Windows account; never fall back to plaintext.
    if sys.platform != 'win32':
        raise OSError('Persistent password storage requires Windows DPAPI.')
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel.LocalFree(output.pbData)


MIB = 1024 * 1024


MAX_CACHE = 512 * MIB


def memory_budget():
    if sys.platform == 'win32':
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ('total', 'available', 'page_total',
                'page_available', 'virtual_total', 'virtual_available', 'extended')]
        try:
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return min(MAX_CACHE, status.available // 10)
        except (OSError, AttributeError):
            pass
    return 256 * MIB


def boundary_beep():
    if sys.platform == "win32":
        import winsound
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except RuntimeError:
            QApplication.beep()
    else:
        QApplication.beep()


class PlatformMixin:
    """Main-window operations for platform; state is owned by Window."""

    def update_fixed_stacking(self, active):
        if sys.platform != 'win32':
            return
        import ctypes
        from ctypes import wintypes
        fn = ctypes.windll.user32.SetWindowPos
        fn.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT
        ]
        fn.restype = wintypes.BOOL
        fn(int(self.winId()), -1 if active else -2, 0, 0, 0, 0, 0x0013)

    def enable_native_resize(self):
        # Frameless Qt windows can lack the Win32 sizing style even when
        # WM_NCHITTEST returns a sizing edge. Keep the custom client frame.
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        get_style = user32.GetWindowLongW
        get_style.argtypes = [wintypes.HWND, ctypes.c_int]
        get_style.restype = ctypes.c_long
        set_style = user32.SetWindowLongW
        set_style.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        set_style.restype = ctypes.c_long
        hwnd = int(self.winId())
        style = get_style(hwnd, -16)
        desired = style & ~0x00040000 if self.fixed_mode else style | 0x00040000
        if desired != style:  # WS_THICKFRAME
            set_style(hwnd, -16, desired)
            refresh = user32.SetWindowPos
            refresh.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
            refresh.restype = wintypes.BOOL
            refresh(hwnd, None, 0, 0, 0, 0, 0x0037)  # FRAMECHANGED, no move/size/z-order/activation

    def nativeEvent(self, event_type, message):
        if sys.platform == 'win32':
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if self.fixed_mode and msg.message == 0x0024:  # WM_GETMINMAXINFO
                class MINMAXINFO(ctypes.Structure):
                    _fields_ = [(name, wintypes.POINT) for name in (
                        'ptReserved', 'ptMaxSize', 'ptMaxPosition',
                        'ptMinTrackSize', 'ptMaxTrackSize')]
                info = MINMAXINFO.from_address(int(msg.lParam))
                dpi = self.devicePixelRatioF()
                minimum = math.ceil(self.base_min_height * dpi)
                info.ptMinTrackSize.x = max(1, round(minimum * self.fixed_ratio))
                info.ptMinTrackSize.y = minimum
                # Override Windows' monitor-sized tracking limit, not the
                # separate double-click fit-to-screen calculation.
                limit = 16777215
                max_h = max(1, int(limit / max(1.0, self.fixed_ratio)))
                info.ptMaxTrackSize.x = max(1, round(max_h * self.fixed_ratio))
                info.ptMaxTrackSize.y = max_h
                return True, 0
            if self.fixed_mode and msg.message == 0x0112 and (int(msg.wParam) & 0xfff0) not in (0xf000, 0xf010):
                return True, 0
            if msg.message == 0x0083 and not self.isMaximized() and not self.isFullScreen():
                # The entire normal window remains client area, including
                # the existing custom one-pixel border.
                return True, 0
            if self.fixed_mode and msg.message == 0x0084:
                return True, 1  # HTCLIENT: custom mouse resizing, no native Snap
            if msg.message == 0x0084 and not self.isMaximized() and not self.isFullScreen():  # WM_NCHITTEST
                rect = wintypes.RECT()
                if ctypes.windll.user32.GetWindowRect(msg.hWnd, ctypes.byref(rect)):
                    x = ctypes.c_short(msg.lParam & 0xffff).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
                    border = max(8, round(8 * self.devicePixelRatioF()))
                    left, right = x < rect.left + border, x >= rect.right - border
                    top, bottom = y < rect.top + border, y >= rect.bottom - border
                    hit = (13 if left else 14 if right else 12) if top else (16 if left else 17 if right else 15) if bottom else 10 if left else 11 if right else 0
                    if hit:
                        return True, hit
        return QMainWindow.nativeEvent(self, event_type, message)

    def open_in_explorer(self):
        if self.fixed_mode or sys.platform != 'win32' or not 0 <= self.index < len(self.pages):
            return
        path = self.pages[self.index].path
        if not path.is_file():
            notice(self, 'Open in Explorer', 'The original file no longer exists.')
            return
        try:
            # Select the source file using its native Windows Shell item ID.
            # Every virtual PDF page points to the same original document.
            import ctypes
            from ctypes import wintypes

            shell = ctypes.windll.shell32
            ole = ctypes.windll.ole32
            parse = shell.SHParseDisplayName
            parse.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                              ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD)]
            parse.restype = ctypes.c_long
            select = shell.SHOpenFolderAndSelectItems
            select.argtypes = [ctypes.c_void_p, wintypes.UINT,
                               ctypes.c_void_p, wintypes.DWORD]
            select.restype = ctypes.c_long
            free = ole.CoTaskMemFree
            free.argtypes = [ctypes.c_void_p]
            free.restype = None
            initialize = ole.CoInitializeEx
            initialize.argtypes = [ctypes.c_void_p, wintypes.DWORD]
            initialize.restype = ctypes.c_long
            uninitialize = ole.CoUninitialize
            uninitialize.argtypes = []
            uninitialize.restype = None

            status = initialize(None, 2)
            if status < 0 and status != -2147417850:  # RPC_E_CHANGED_MODE
                raise OSError(f'COM initialization failed (0x{status & 0xffffffff:08X})')
            pidl = ctypes.c_void_p()
            try:
                result = parse(os.path.normpath(os.path.abspath(path)), None,
                               ctypes.byref(pidl), 0, None)
                if result < 0 or not pidl.value:
                    raise OSError(f'Could not resolve file (0x{result & 0xffffffff:08X})')
                result = select(pidl, 0, None, 0)
                if result < 0:
                    raise OSError(f'Could not select file (0x{result & 0xffffffff:08X})')
            finally:
                if pidl.value:
                    free(pidl)
                if status >= 0:
                    uninitialize()
        except OSError as exc:
            notice(self, 'Open in Explorer', f'Could not open Explorer: {exc}')

