"""Show a file in Explorer, on top of the other windows."""
import ctypes, time
from ctypes import wintypes
from pathlib import Path

user, shell, ole = ctypes.WinDLL('user32'), ctypes.WinDLL('shell32'), ctypes.WinDLL('ole32')
shell.ILCreateFromPathW.restype, shell.ILCreateFromPathW.argtypes = ctypes.c_void_p, [wintypes.LPCWSTR]
shell.ILFree.argtypes = [ctypes.c_void_p]
shell.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD]
user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
RESTORE, KEEP_PLACE = 9, 0x1 | 0x2 | 0x40       # not the size, not the position, and make it visible
TOP, NOT_TOP = -1, -2


def window(folder):
    """The Explorer window that shows this folder, or None. The one that was used last comes first."""
    found = []

    def look(handle, _):
        kind, title = ctypes.create_unicode_buffer(99), ctypes.create_unicode_buffer(500)
        user.GetClassNameW(handle, kind, 99); user.GetWindowTextW(handle, title, 500)
        if kind.value == 'CabinetWClass' and user.IsWindowVisible(handle) and folder.name in title.value:
            found.append(handle)
        return True
    user.EnumWindows(CALLBACK(look), 0)
    return found[0] if found else None


def show(file):
    file = Path(file)
    ole.CoInitialize(None)
    item = shell.ILCreateFromPathW(str(file))
    try:
        if not item or shell.SHOpenFolderAndSelectItems(item, 0, None, 0):         # it uses a window that shows the folder already
            raise ValueError(f'Windows could not show {file}')
    finally:
        shell.ILFree(item)
        ole.CoUninitialize()
    for _ in range(30):
        if handle := window(file.parent):
            if user.IsIconic(handle):
                user.ShowWindow(handle, RESTORE)
            for place in (TOP, NOT_TOP):        # Windows does not let a program in the background take the focus, but it may put a window on top
                user.SetWindowPos(handle, place, 0, 0, 0, 0, KEEP_PLACE)
            return
        time.sleep(0.1)
