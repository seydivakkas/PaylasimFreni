"""Native Windows drag-and-drop (Win32 WM_DROPFILES via ctypes) for Tkinter."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import sys


def enable_file_drop(widget, callback: Callable[[list[Path]], None]) -> bool:
    """Enable OS file/folder drag-and-drop onto a Tk top-level window.

    Uses pure-Python Win32 DragAcceptFiles/WM_DROPFILES on Windows (zero external
    dependencies, fully compatible with Python 3.11-3.13 and PyInstaller).
    Returns True if drag-and-drop was successfully enabled.
    """
    if sys.platform != "win32":
        return False

    try:
        import ctypes
        from ctypes import wintypes

        WM_DROPFILES = 0x0233
        GWLP_WNDPROC = -4
        is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
        LRESULT = ctypes.c_longlong if is_64 else ctypes.c_long
        WPARAM = ctypes.c_uint64 if is_64 else ctypes.c_uint32
        LPARAM = ctypes.c_int64 if is_64 else ctypes.c_int32
        LONG_PTR = ctypes.c_longlong if is_64 else ctypes.c_long

        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32

        set_wnd_long = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW
        set_wnd_long.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
        set_wnd_long.restype = LONG_PTR

        call_wnd_proc = user32.CallWindowProcW
        call_wnd_proc.argtypes = [LONG_PTR, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
        call_wnd_proc.restype = LRESULT

        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = [wintypes.HANDLE]

        widget.update_idletasks()
        hwnd = widget.winfo_id()
        top_hwnd = user32.GetParent(hwnd) or hwnd
        shell32.DragAcceptFiles(top_hwnd, True)

        prev_proc = 0

        def _wnd_proc(h: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_DROPFILES:
                hdrop = wintypes.HANDLE(wparam)
                try:
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    dropped: list[Path] = []
                    for idx in range(count):
                        length = shell32.DragQueryFileW(hdrop, idx, None, 0)
                        if length > 0:
                            buf = ctypes.create_unicode_buffer(length + 1)
                            shell32.DragQueryFileW(hdrop, idx, buf, length + 1)
                            dropped.append(Path(buf.value))
                finally:
                    shell32.DragFinish(hdrop)
                if dropped:
                    widget.after(0, lambda paths=dropped: callback(paths))
                return 0
            return call_wnd_proc(prev_proc, h, msg, wparam, lparam)

        cb_ref = WNDPROC(_wnd_proc)
        prev_proc = set_wnd_long(top_hwnd, GWLP_WNDPROC, ctypes.cast(cb_ref, ctypes.c_void_p).value)
        # Keep strong reference on widget to prevent GC of the WNDPROC trampoline.
        widget._win32_dnd_ref = (cb_ref, prev_proc, top_hwnd)
        return True
    except Exception:
        return False
