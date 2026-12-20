"""A Windows desktop for the tests alone.

A window takes the focus even when it is never shown, as soon as something in it is
given the focus, and screen readers follow. On a desktop of their own the windows
of the tests cannot reach whoever is working: not the screen, the focus or NVDA.
The tests also let every other program go first.
"""

import ctypes
from ctypes import wintypes

NAME = "Manga reader tests"
_GENERIC_ALL = 0x10000000
_UOI_NAME = 2
_BELOW_NORMAL = 0x4000


def move_there() -> None:
    """Before this thread opens its first window; Windows refuses it afterwards."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.restype = wintypes.HANDLE
    user32.SetThreadDesktop.argtypes = [wintypes.HANDLE]
    desktop = user32.CreateDesktopW(NAME, None, None, 0, _GENERIC_ALL, None)
    if not desktop or not user32.SetThreadDesktop(desktop):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), _BELOW_NORMAL)


def where_am_i() -> str:
    """The name of the desktop this thread opens its windows on."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetThreadDesktop.restype = wintypes.HANDLE
    thread = ctypes.WinDLL("kernel32").GetCurrentThreadId()
    name = ctypes.create_unicode_buffer(256)
    user32.GetUserObjectInformationW.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    user32.GetUserObjectInformationW(
        user32.GetThreadDesktop(thread), _UOI_NAME, name, ctypes.sizeof(name), None
    )
    return name.value
