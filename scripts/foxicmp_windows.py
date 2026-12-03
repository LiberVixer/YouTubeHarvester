"""Windows local-session ownership, ACL and fixed-drive guards."""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
from pathlib import Path

from scripts.progressive_pipe import Win32


def writer_termination_script(pid):
    """Scope forced cancellation to one writer tree, excluding reader brokers."""
    if type(pid) is not int or pid<=0:
        raise ValueError('Invalid writer PID')
    return r'''
$ErrorActionPreference='Stop'
$rows=@(Get-CimInstance Win32_Process)
$owned=New-Object 'System.Collections.Generic.HashSet[int]'
[void]$owned.Add(ROOT_PID)
do {
    $changed=$false
    foreach($p in $rows) {
        if($owned.Contains([int]$p.ParentProcessId) -and $owned.Add([int]$p.ProcessId)) {$changed=$true}
    }
} while($changed)
$keep=New-Object 'System.Collections.Generic.HashSet[int]'
foreach($p in $rows) {
    if($owned.Contains([int]$p.ProcessId) -and $p.CommandLine -match '--v2-provider') {[void]$keep.Add([int]$p.ProcessId)}
}
do {
    $changed=$false
    foreach($p in $rows) {
        if($keep.Contains([int]$p.ParentProcessId) -and $keep.Add([int]$p.ProcessId)) {$changed=$true}
    }
} while($changed)
foreach($p in ($rows | Where-Object {$owned.Contains([int]$_.ProcessId) -and -not $keep.Contains([int]$_.ProcessId)} | Sort-Object ProcessId -Descending)) {
    $now=Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ProcessId)"
    if($null -ne $now -and $now.CreationDate -eq $p.CreationDate) {Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue}
}
'''.replace('ROOT_PID',str(pid))


def terminate_writer(pid):
    import base64
    import subprocess
    encoded=base64.b64encode(writer_termination_script(pid).encode('utf-16-le')).decode('ascii')
    try:
        result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            timeout=15,creationflags=0x08000000)
    except subprocess.TimeoutExpired as error:
        raise OSError('Preview writer termination timed out; retain the source files') from error
    if result.returncode:
        raise OSError('Cannot safely terminate the preview writer tree')


@lru_cache(maxsize=1)
def _api():
    return Win32()


def fixed_path(path):
    """Reject network/removable volumes and every reparse-point ancestor."""
    path = Path(path).absolute()
    api = _api().k
    api.GetDriveTypeW.argtypes = [w.LPCWSTR]
    api.GetFileAttributesW.argtypes = [w.LPCWSTR]
    api.GetFileAttributesW.restype = w.DWORD
    if not path.drive or path.drive.startswith("\\") or api.GetDriveTypeW(path.anchor) != 3:
        raise ValueError("Preview requires a local fixed drive")
    for item in (path, *path.parents):
        attributes = api.GetFileAttributesW(str(item))
        if attributes == 0xFFFFFFFF:
            raise c.WinError(c.get_last_error())
        if attributes & 0x400:
            raise ValueError("Preview paths cannot contain reparse points")
    return path


def _token_sid(kind=1):
    win = _api()
    token = w.HANDLE()
    if not win.a.OpenProcessToken(win.k.GetCurrentProcess(), 8, c.byref(token)):
        raise c.WinError(c.get_last_error())
    try:
        size = w.DWORD()
        win.a.GetTokenInformation(token, kind, None, 0, c.byref(size))
        data = c.create_string_buffer(size.value)
        if not win.a.GetTokenInformation(token, kind, data, size, c.byref(size)):
            raise c.WinError(c.get_last_error())
        sid = c.cast(data, c.POINTER(c.c_void_p))[0]
        win.a.GetLengthSid.argtypes = [c.c_void_p]
        win.a.GetLengthSid.restype = w.DWORD
        return c.string_at(sid, win.a.GetLengthSid(sid))
    finally:
        win.k.CloseHandle(token)


def require_private(path):
    path = fixed_path(path)
    win = _api()
    owner, acl, descriptor = c.c_void_p(), c.c_void_p(), c.c_void_p()
    win.a.GetNamedSecurityInfoW.argtypes = [w.LPWSTR, c.c_int, w.DWORD, c.POINTER(c.c_void_p),
        c.c_void_p, c.POINTER(c.c_void_p), c.c_void_p, c.POINTER(c.c_void_p)]
    win.a.GetNamedSecurityInfoW.restype = w.DWORD
    error = win.a.GetNamedSecurityInfoW(str(path), 1, 5, c.byref(owner), None, c.byref(acl), None, c.byref(descriptor))
    if error:
        raise c.WinError(error)
    try:
        user = _token_sid()
        # Elevated tokens may create files owned by their TokenOwner group.
        # The DACL below must still grant access only to the exact user SID.
        owners = {user, _token_sid(4)}
        if not owner or c.string_at(owner, win.a.GetLengthSid(owner)) not in owners or not acl:
            raise ValueError("Preview must be owned by the current Windows user")
        header = c.string_at(acl, 8)
        count = int.from_bytes(header[4:6], "little")
        win.a.GetAce.argtypes = [c.c_void_p, w.DWORD, c.POINTER(c.c_void_p)]
        allowed = False
        for index in range(count):
            ace = c.c_void_p()
            if not win.a.GetAce(acl, index, c.byref(ace)):
                raise c.WinError(c.get_last_error())
            kind = c.string_at(ace, 1)[0]
            if kind != 0:
                raise ValueError("Unexpected preview ACL entry")
            sid = ace.value + 8
            if c.string_at(sid, win.a.GetLengthSid(sid)) != user:
                raise ValueError("Preview ACL grants another account access")
            allowed = True
        if not allowed:
            raise ValueError("Preview ACL has no current-user access")
    finally:
        win.k.LocalFree(descriptor)
    return path


def private_root(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fixed_path(path.parent)
    try:
        path.mkdir()
    except FileExistsError:
        pass
    else:
        _api().protect_directory(path)
    return require_private(path)


def process_alive(pid):
    # os.kill(pid, 0) is not a Windows existence query: use a query-only handle.
    return _api().identity(pid) != 0
