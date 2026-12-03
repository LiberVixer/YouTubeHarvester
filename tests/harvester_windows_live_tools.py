"""Native Windows primitives for the explicitly authorized, private Classic QA."""

import atexit
import ctypes as c
import threading
import time
from ctypes import wintypes as w

import psutil

from tests.run_harvester_installed_acceptance import Windows

_kernel = c.WinDLL("kernel32", use_last_error=True)
_kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
_kernel.OpenProcess.restype = w.HANDLE
_kernel.GetExitCodeProcess.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
_kernel.CloseHandle.argtypes = [w.HANDLE]
_handles = {}


def pin(pid):
    if pid not in _handles:
        handle = _kernel.OpenProcess(0x100000 | 0x1000, False, pid)
        if not handle:
            raise c.WinError(c.get_last_error())
        _handles[pid] = handle


def exit_code(pid):
    pin(pid)
    value = w.DWORD()
    if not _kernel.GetExitCodeProcess(_handles[pid], c.byref(value)):
        raise c.WinError(c.get_last_error())
    return None if value.value == 259 else value.value


@atexit.register
def close_handles():
    for handle in _handles.values():
        _kernel.CloseHandle(handle)


def processes():
    result = {}
    for p in psutil.process_iter(["pid", "ppid", "cmdline", "create_time"]):
        try:
            if p.info["cmdline"]:
                result[p.pid] = {
                    "pid": p.pid,
                    "ppid": p.info["ppid"],
                    "args": p.info["cmdline"],
                    "created": p.info["create_time"],
                }
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return result


def descendants(pid):
    rows = processes()
    owned = {pid}
    while True:
        expanded = owned | {p for p, row in rows.items() if row["ppid"] in owned}
        if expanded == owned:
            return [row for p, row in rows.items() if p in owned]
        owned = expanded


def pause(pid, stopped):
    proc = psutil.Process(pid)
    if stopped:
        proc.suspend()
    else:
        proc.resume()


def input_tick():
    class Info(c.Structure):
        _fields_ = [("size", w.UINT), ("tick", w.DWORD)]

    info = Info(c.sizeof(Info), 0)
    if not c.windll.user32.GetLastInputInfo(c.byref(info)):
        raise c.WinError()
    return info.tick


class InputMonitor:
    """Count physical vs injected events without retaining keys or coordinates."""

    def __init__(self, track_foreground=False):
        self.ready = threading.Event()
        self.error = None
        self.thread_id = None
        self.counts = {"physical": 0, "injected": 0, "mouseMoves": 0}
        self.track_foreground = track_foreground
        self.foreground_counts = {}
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self.ready.wait(5) or self.error:
            raise RuntimeError(
                "Cannot start the private QA input monitor: " + str(self.error)
            )

    def _run(self):
        user = c.WinDLL("user32", use_last_error=True)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        proc = c.WINFUNCTYPE(c.c_ssize_t, c.c_int, w.WPARAM, w.LPARAM)

        class Key(c.Structure):
            _fields_ = [
                ("key", w.DWORD),
                ("scan", w.DWORD),
                ("flags", w.DWORD),
                ("time", w.DWORD),
                ("extra", c.c_size_t),
            ]

        class Mouse(c.Structure):
            _fields_ = [
                ("point", w.POINT),
                ("data", w.DWORD),
                ("flags", w.DWORD),
                ("time", w.DWORD),
                ("extra", c.c_size_t),
            ]

        user.SetWindowsHookExW.argtypes = [c.c_int, proc, w.HINSTANCE, w.DWORD]
        user.SetWindowsHookExW.restype = w.HANDLE
        user.CallNextHookEx.argtypes = [w.HANDLE, c.c_int, w.WPARAM, w.LPARAM]
        user.CallNextHookEx.restype = c.c_ssize_t
        user.UnhookWindowsHookEx.argtypes = [w.HANDLE]
        user.GetMessageW.argtypes = [c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
        user.GetForegroundWindow.restype = w.HWND
        user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        kernel.GetModuleHandleW.argtypes = [w.LPCWSTR]
        kernel.GetModuleHandleW.restype = w.HMODULE
        hooks = []
        callbacks = []

        def callback(kind):
            @proc
            def handle(code, message, pointer):
                if code >= 0:
                    flags = c.cast(
                        pointer, c.POINTER(Key if kind == 13 else Mouse)
                    ).contents.flags
                    if kind == 14 and message == 0x200:
                        self.counts["mouseMoves"] += 1
                    else:
                        self.counts[
                            "injected"
                            if flags & (0x10 if kind == 13 else 1)
                            else "physical"
                        ] += 1
                        if self.track_foreground:
                            pid = w.DWORD()
                            user.GetWindowThreadProcessId(
                                user.GetForegroundWindow(), c.byref(pid)
                            )
                            key = str(pid.value)
                            self.foreground_counts[key] = (
                                self.foreground_counts.get(key, 0) + 1
                            )
                return user.CallNextHookEx(None, code, message, pointer)

            return handle

        try:
            self.thread_id = kernel.GetCurrentThreadId()
            for kind in (13, 14):
                callbacks.append(callback(kind))
                handle = user.SetWindowsHookExW(
                    kind, callbacks[-1], kernel.GetModuleHandleW(None), 0
                )
                if not handle:
                    raise c.WinError(c.get_last_error())
                hooks.append(handle)
            self.ready.set()
            message = w.MSG()
            while user.GetMessageW(c.byref(message), None, 0, 0) > 0:
                user.TranslateMessage(c.byref(message))
                user.DispatchMessageW(c.byref(message))
        except Exception as error:  # noqa: BLE001 - Propagate monitor failures without allowing a clean PASS.
            self.error = str(error)
            self.ready.set()
        finally:
            for handle in hooks:
                user.UnhookWindowsHookEx(handle)

    def stop(self):
        if self.thread_id:
            c.windll.user32.PostThreadMessageW(self.thread_id, 0x12, 0, 0)
        self.thread.join(5)
        return {
            **self.counts,
            **(
                {"foregroundPids": dict(self.foreground_counts)}
                if self.track_foreground
                else {}
            ),
            "monitorStopped": not self.thread.is_alive(),
            "error": self.error,
        }


def audio_outputs():
    import soundcard as sc

    default = sc.default_speaker()
    devices = sc.all_speakers()
    devices.sort(key=lambda device: device.id != default.id)
    return [
        {"id": device.id, "name": device.name, "default": device.id == default.id}
        for device in devices
    ]


def audio_capture(path, device_id=None):
    import numpy as np
    import soundcard as sc

    speaker = sc.get_speaker(device_id) if device_id else sc.default_speaker()
    microphone = sc.get_microphone(speaker.id, include_loopback=True)
    with microphone.recorder(samplerate=48000, channels=2) as recorder:
        data = recorder.record(numframes=48000)
    assert np.isfinite(data).all()
    samples = (np.clip(data, -1, 1) * 32767).astype("<i2")
    path.write_bytes(samples.tobytes())
    return float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))


class Desktop:
    def __init__(self):
        self.native = Windows()
        self.last_windows = {}

    def windows(self, pid, minimum=(200, 100)):
        records = self.native.player_windows(pid)
        self.last_windows[pid] = records
        return [
            r["handle"]
            for r in sorted(
                records,
                key=lambda r: r["size"][0] * r["size"][1],
                reverse=True,
            )
            if r["visible"] and all(a >= b for a, b in zip(r["size"], minimum))
        ]

    def command(self, action, handle, *values):
        if action == "windowsize":
            assert self.native.user.SetWindowPos(handle, 0, 30, 30, *values, 0x14)
        elif action == "windowmove":
            assert self.native.user.SetWindowPos(handle, 0, *values, 0, 0, 0x15)
        elif action in {"windowraise", "windowfocus"}:
            self.native.user.ShowWindow(handle, 5)
            self.native.user.SetForegroundWindow(w.HWND(handle))
        else:
            raise ValueError("Unsupported Windows QA command: " + action)

    def click(self, handle, x, y):
        self.native.click(handle, x, y)

    def owner(self, handle):
        pid = w.DWORD()
        self.native.user.GetWindowThreadProcessId(w.HWND(handle), c.byref(pid))
        return pid.value

    def reveal_owned_harvester(self, pid):
        for row in self.native.player_windows(pid):
            if (
                row["title"].startswith("YouTube Harvester ")
                and row["title"].endswith(" - YouTube Harvester")
                and row["size"] == [900, 620]
                and not row["visible"]
            ):
                assert self.native.user.SetWindowPos(row["handle"], 0, 0, 0, 0, 0, 0x53)
                self.native.user.ShowWindow(row["handle"], 9)

    def close(self, handle):
        self.native.user.PostMessageW(handle, 0x10, 0, 0)
        time.sleep(0.1)
