"""Read-only check of the interactive input desktop; never unlock Windows."""

import ctypes as c
import json
import sys
import time
from ctypes import wintypes as w
from pathlib import Path


def state():
    user = c.WinDLL("user32", use_last_error=True)
    user.OpenInputDesktop.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    user.OpenInputDesktop.restype = w.HANDLE
    user.CloseDesktop.argtypes = [w.HANDLE]
    user.GetUserObjectInformationW.argtypes = [
        w.HANDLE,
        c.c_int,
        c.c_void_p,
        w.DWORD,
        c.POINTER(w.DWORD),
    ]
    handle = user.OpenInputDesktop(0, False, 1)
    if not handle:
        return {"accessible": False, "winerror": c.get_last_error()}
    try:
        name = c.create_unicode_buffer(256)
        needed = w.DWORD()
        if not user.GetUserObjectInformationW(
            handle, 2, name, c.sizeof(name), c.byref(needed)
        ):
            return {"accessible": False, "winerror": c.get_last_error()}
        return {"accessible": True, "name": name.value}
    finally:
        user.CloseDesktop(handle)


if __name__ == "__main__":
    destination = Path(sys.argv[1])
    for _ in range(20):
        result = state()
        destination.write_text(json.dumps(result), encoding="utf-8")
        if result.get("name") == "Default":
            break
        time.sleep(3)
