"""Whether the app is open. Then a command keeps off its books: each saves a book as a whole, so
one would undo what the other did."""

import ctypes
from ctypes import wintypes

_NAME = "AccessibleMangaReader is open"
_SYNCHRONIZE = 0x00100000

_kernel32 = ctypes.WinDLL("kernel32")
_kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.OpenMutexW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def say_so() -> None:
    """Until this program ends: Windows takes the mark away with it."""
    _kernel32.CreateMutexW(None, False, _NAME)


def is_open() -> bool:
    mark = _kernel32.OpenMutexW(_SYNCHRONIZE, False, _NAME)
    if mark:
        _kernel32.CloseHandle(mark)
    return bool(mark)
