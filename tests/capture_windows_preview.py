"""Bounded subprocess capture of a QA-owned Windows preview window."""

import ctypes
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab


def main():
    handle, expected_pid = map(int, sys.argv[1:3])
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.IsIconic.argtypes = [wintypes.HWND]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    assert pid.value == expected_pid
    if not user.IsWindowVisible(handle) or user.IsIconic(handle):
        assert user.SetWindowPos(handle, None, 0, 0, 0, 0, 0x53)
        user.ShowWindow(handle, 9)
        time.sleep(0.3)
    assert user.IsWindowVisible(handle)
    assert not user.IsIconic(handle)
    rect = wintypes.RECT()
    assert user.GetWindowRect(handle, ctypes.byref(rect))
    try:
        assert user.SetWindowPos(handle, wintypes.HWND(-1), 0, 0, 0, 0, 0x13)
        time.sleep(0.4)
        ImageGrab.grab(
            bbox=(rect.left, rect.top, rect.right, rect.bottom), all_screens=True
        ).save(sys.argv[3])
    finally:
        user.SetWindowPos(handle, wintypes.HWND(-2), 0, 0, 0, 0, 0x13)


if __name__ == "__main__":
    main()
