"""Windows ACL/process checks and cross-platform edition selection."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import time

from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient, player_environment
from scripts.foxicmp_preview import bundled_player


class EditionTests(unittest.TestCase):
    def test_classic_activation_reveals_only_its_owned_child_after_playback(self):
        client = object.__new__(ProgressiveClient)
        client.info = {"edition": "classic"}
        client.launched_process = Mock(pid=1234)
        client.launched_process.poll.return_value = None
        session = {"sessionId": "test", "generation": "1"}
        opening = dict(session, ok=True, active=True, state="opening")
        playing = dict(opening, state="playing", positionSeconds=1)
        with patch.object(client, "_request_once", side_effect=[opening, playing, playing]), \
                patch("scripts.foxicmp.progressive_client.os.name", "nt"), \
                patch("scripts.foxicmp.progressive_windows.show_owned_classic_window") as show:
            client.start(session)
            show.assert_not_called()
            client.command("heartbeat", "test")
            show.assert_called_once_with(client.launched_process)
            client.command("heartbeat", "test")
            self.assertEqual(show.call_count, 1)

    def test_qt_activation_waits_for_playback_and_runs_only_once(self):
        client = object.__new__(ProgressiveClient)
        client.info = {}
        client.launched_process = Mock(pid=1234)
        client.launched_process.poll.return_value = None
        session = {"sessionId": "test", "generation": "1"}
        opening = dict(session, ok=True, active=True, state="opening")
        playing = dict(opening, state="playing", positionSeconds=1)
        with patch.object(client, "_request_once", side_effect=[opening, playing, playing]), \
                patch("scripts.foxicmp.progressive_client.os.name", "nt"), \
                patch("scripts.foxicmp.progressive_windows.show_owned_qt_window") as show:
            client.start(session)
            show.assert_not_called()
            client.command("heartbeat", "test")
            show.assert_called_once_with(client.launched_process)
            client.command("heartbeat", "test")
            self.assertEqual(show.call_count, 1)

    def test_activation_never_changes_another_or_expired_session(self):
        client = object.__new__(ProgressiveClient)
        client.launched_process = Mock(pid=1234)
        client.launched_process.poll.return_value = None
        playing = dict(sessionId="test", generation="1", state="playing", positionSeconds=1)
        with patch("scripts.foxicmp.progressive_windows.show_owned_qt_window") as show:
            for changed in ({"sessionId": "other"}, {"generation": "2"}):
                client._window_activation = ("test", "1", time.monotonic() + 30)
                client._finish_window_activation(dict(playing, **changed))
            client._window_activation = ("test", "1", time.monotonic() - 1)
            client._finish_window_activation(playing)
            self.assertIsNone(client._window_activation)
            client._window_activation = ("test", "1", time.monotonic() + 30)
            client.launched_process.poll.return_value = 0
            client._finish_window_activation(playing)
            self.assertIsNone(client._window_activation)
            show.assert_not_called()

    def test_activation_requires_explicit_qt_click_and_owned_child(self):
        client = object.__new__(ProgressiveClient)
        session = {"sessionId": "test", "generation": "1"}
        reply = dict(session, active=True, state="playing", positionSeconds=1)
        with patch.object(client, "_request_once", return_value=reply), \
                patch("scripts.foxicmp.progressive_windows.show_owned_qt_window") as show:
            for edition, activate, platform in (("classic", True, "nt"),
                    ("qt", False, "nt"), ("qt", True, "posix"), ("qt", True, "nt")):
                client.info = {"edition": edition}
                with patch("scripts.foxicmp.progressive_client.os.name", platform):
                    client.start(session, activate=activate)
            show.assert_not_called()

    def test_stopped_reader_cancels_pending_activation(self):
        client = object.__new__(ProgressiveClient)
        client.launched_process = Mock(pid=1234)
        client.launched_process.poll.return_value = None
        client._window_activation = ("test", "1", time.monotonic() + 30)
        with patch("scripts.foxicmp.progressive_windows.show_owned_qt_window") as show:
            client._finish_window_activation(dict(sessionId="test", generation="1", active=False))
            self.assertIsNone(client._window_activation)
            show.assert_not_called()

    def test_closing_instance_is_not_replaced_before_its_endpoint_closes(self):
        client = object.__new__(ProgressiveClient)
        client.info = {"edition": "classic"}
        client.player = "C:/private/FoxicMP64.exe"
        error = ApiError({"code": "player_closing"})
        with patch.object(client, "request", side_effect=error), \
                patch("scripts.foxicmp.progressive_client.subprocess.Popen") as spawn:
            with self.assertRaises(TimeoutError):
                client.ensure_running(timeout=0)
            spawn.assert_not_called()
        with patch.object(client, "request", side_effect=[error, OSError("closed"), {"ok": True}]), \
                patch("scripts.foxicmp.progressive_client.subprocess.Popen") as spawn:
            client.ensure_running()
            self.assertEqual(spawn.call_count, 1)

    def test_closing_retries_only_readonly_requests(self):
        client = object.__new__(ProgressiveClient)
        error = ApiError({"code": "player_closing", "error": "Player is closing its graph"})
        for action in ("status", "capabilities", "readerStatus", "readers"):
            with patch.object(client, "_request_once", side_effect=[error, {"ok": True}]) as request:
                self.assertTrue(client.request({"action": action})["ok"])
                self.assertEqual(request.call_count, 2)
        for action in ("start", "update", "complete", "cancel", "release", "readerRelease"):
            with patch.object(client, "_request_once", side_effect=error) as request:
                with self.assertRaises(ApiError):
                    client.request({"action": action})
                self.assertEqual(request.call_count, 1)

    def test_classic_start_does_not_forward_into_another_installation(self):
        client = object.__new__(ProgressiveClient)
        client.info = {"edition": "classic"}
        client.player = "C:/private/FoxicMP64.exe"
        with patch.object(client, "request", side_effect=[OSError("not started"), {"ok": True}]), \
                patch("scripts.foxicmp.progressive_client.subprocess.Popen") as spawn:
            client.ensure_running()
        self.assertEqual(spawn.call_args.args[0], [client.player, "/new", "/nofocus"])
        if os.name == "nt":
            startup = spawn.call_args.kwargs["startupinfo"]
            self.assertTrue(startup.dwFlags & __import__("subprocess").STARTF_USESHOWWINDOW)
            self.assertEqual(startup.wShowWindow, 4)

    def test_only_readonly_pipe_queries_retry_a_disconnect(self):
        client = object.__new__(ProgressiveClient)
        client.info = {"transport": "windows-pipe-json-lines"}
        error = BrokenPipeError("previous connection closed")
        error.winerror = 109
        for action in ("status", "capabilities", "readerStatus", "readers"):
            with patch.object(client, "_request_once", side_effect=[error, {"ok": True}]) as request:
                self.assertTrue(client.request({"action": action})["ok"])
                self.assertEqual(request.call_count, 2)
        for action in ("start", "update", "complete", "cancel", "release"):
            with patch.object(client, "_request_once", side_effect=error) as request:
                with self.assertRaises(BrokenPipeError):
                    client.request({"action": action})
                self.assertEqual(request.call_count, 1)

    def test_player_does_not_inherit_harvester_qt5_plugins(self):
        with patch.dict(os.environ, {"QT_PLUGIN_PATH": "old-qt5", "QT_QPA_PLATFORM_PLUGIN_PATH": "old-platform",
                                    "QML2_IMPORT_PATH": "old-qml", "QT_QPA_PLATFORM": "windows"}):
            env = player_environment()
            self.assertNotIn("QT_PLUGIN_PATH", env)
            self.assertNotIn("QT_QPA_PLATFORM_PLUGIN_PATH", env)
            self.assertNotIn("QML2_IMPORT_PATH", env)
            self.assertEqual(env["QT_QPA_PLATFORM"], "windows")
            self.assertEqual(player_environment(discovery=True)["QT_QPA_PLATFORM"], "offscreen")

    def test_named_pipe_transport_is_imported_from_the_package(self):
        client = object.__new__(ProgressiveClient)
        client.info = {"transport": "windows-pipe-json-lines"}
        client.endpoint = r"\\.\pipe\private-test"
        with patch("scripts.foxicmp.progressive_windows.exchange", return_value=b'{"version":1,"ok":true}\n') as exchange:
            self.assertTrue(client.request({"version": 1, "action": "capabilities"})["ok"])
        self.assertEqual(json.loads(exchange.call_args.args[1]), {"version": 1, "action": "capabilities"})

    def test_explicit_player_does_not_fall_back_to_another_edition(self):
        with tempfile.TemporaryDirectory() as root:
            player = Path(root) / "player.exe"
            player.touch()
            with patch.dict(os.environ, {"YTD_FOXICMP_PLAYER": str(player)}):
                self.assertEqual(bundled_player(root), player.resolve())
                player.unlink()
                self.assertIsNone(bundled_player(root))

    def test_frozen_player_lookup_includes_executable_directory(self):
        with tempfile.TemporaryDirectory() as root:
            install = Path(root)
            internal = install / "_internal"
            internal.mkdir()
            name = "FoxicMP/FoxicMP64.exe" if os.name == "nt" else "FoxicMP/foxicmp-qt"
            player = install / name
            player.parent.mkdir()
            player.touch(mode=0o700)
            with (patch.dict(os.environ, {"YTD_FOXICMP_PLAYER": "", "YTD_FOXICMP_EDITION": "classic"}),
                  patch("scripts.foxicmp_preview.sys.frozen", True, create=True),
                  patch("scripts.foxicmp_preview.sys.executable", str(install / "YouTubeHarvester.exe"))):
                self.assertEqual(bundled_player(internal), player.resolve())

    @unittest.skipUnless(os.name == "nt", "Windows executable lookup")
    def test_qt_classic_and_auto_lookup(self):
        with tempfile.TemporaryDirectory() as root:
            qt = Path(root) / "FoxicMPq" / "FoxicMPq.exe"
            classic = Path(root) / "FoxicMP" / "FoxicMP64.exe"
            for exe in (qt, classic):
                exe.parent.mkdir()
                exe.touch()
            for edition, expected in (("auto", qt), ("qt", qt), ("classic", classic)):
                with patch.dict(os.environ, {"YTD_FOXICMP_PLAYER": "", "YTD_FOXICMP_EDITION": edition}):
                    self.assertEqual(bundled_player(root), expected.resolve())


@unittest.skipUnless(os.name == "nt", "Windows ACL checks")
class WindowsSecurityTests(unittest.TestCase):
    def test_native_hidden_window_recovery_is_pid_scoped_and_idempotent(self):
        import ctypes as c
        from ctypes import wintypes as w
        from scripts.foxicmp.progressive_windows import show_owned_classic_window, show_owned_qt_window
        api = c.WinDLL("user32", use_last_error=True)
        api.GetProcessWindowStation.restype = w.HANDLE
        api.GetUserObjectInformationW.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
        flags, needed = (w.DWORD * 3)(), w.DWORD()
        if (not api.GetUserObjectInformationW(api.GetProcessWindowStation(), 1, c.byref(flags),
                c.sizeof(flags), c.byref(needed)) or not flags[2] & 1):
            self.skipTest("Requires an interactive Windows window station; run the separate GUI regression")
        callback = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        api.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        api.DefWindowProcW.restype = c.c_ssize_t
        procedure = callback(api.DefWindowProcW)
        class WindowClass(c.Structure):
            _fields_ = [("style", w.UINT), ("procedure", callback), ("classExtra", c.c_int),
                ("windowExtra", c.c_int), ("instance", w.HINSTANCE), ("icon", w.HANDLE),
                ("cursor", w.HANDLE), ("background", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]
        api.RegisterClassW.argtypes = [c.POINTER(WindowClass)]
        api.UnregisterClassW.argtypes = [w.LPCWSTR, w.HINSTANCE]
        api.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int,
            c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p]
        api.CreateWindowExW.restype = w.HWND
        api.DestroyWindow.argtypes = [w.HWND]
        api.IsWindowVisible.argtypes = [w.HWND]
        api.ShowWindow.argtypes = [w.HWND, c.c_int]
        api.PeekMessageW.argtypes = [c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
        api.DispatchMessageW.argtypes = [c.POINTER(w.MSG)]
        api.DispatchMessageW.restype = c.c_ssize_t
        name = "QtHarvesterActivationTestQWindowIcon"
        klass = WindowClass(procedure=procedure, name=name)
        self.assertTrue(api.RegisterClassW(c.byref(klass)))
        handle = api.CreateWindowExW(0, name, "FoxicMP private activation regression", 0x00CF0000,
                                    0, 0, 320, 180, None, None, None, None)
        try:
            self.assertTrue(handle)
            api.ShowWindow(handle, 0)  # Consume the SSH host's first-show startup policy.
            owned = Mock(pid=os.getpid())
            owned.poll.return_value = None
            other = Mock(pid=os.getpid() + 100000)
            other.poll.return_value = None
            for show in (show_owned_qt_window, show_owned_classic_window):
                with self.subTest(helper=show.__name__):
                    api.ShowWindow(handle, 0)
                    self.assertFalse(show(other))
                    self.assertFalse(api.IsWindowVisible(handle))
                    self.assertTrue(show(owned))
                    message = w.MSG()
                    deadline = time.monotonic() + 2
                    while not api.IsWindowVisible(handle) and time.monotonic() < deadline:
                        while api.PeekMessageW(c.byref(message), None, 0, 0, 1):
                            api.DispatchMessageW(c.byref(message))
                        time.sleep(.01)
                    self.assertTrue(api.IsWindowVisible(handle))
                    self.assertFalse(show(owned))
        finally:
            if handle:
                api.DestroyWindow(handle)
            api.UnregisterClassW(name, None)

    def test_private_acl_ownership_manifest_and_live_process(self):
        from scripts.foxicmp_preview import WriterSession, checked_session
        from scripts.foxicmp_windows import private_root, process_alive, require_private
        with tempfile.TemporaryDirectory() as temporary:
            root = private_root(Path(temporary) / "foxicmp-sessions")
            self.assertEqual(require_private(root), root)
            session = WriterSession(root / ("a" * 32), ["v.mp4", "a.m4a"], [10, 10], 10000000)
            self.assertEqual(checked_session(session.path, temporary), session.path.resolve())
            self.assertTrue(process_alive(os.getpid()))
            self.assertTrue(process_alive(os.getpid()))

    def test_public_directory_is_not_silently_repermissioned(self):
        from scripts.foxicmp_windows import require_private
        with self.assertRaises(ValueError):
            require_private(Path(os.environ["WINDIR"]))


if __name__ == "__main__":
    unittest.main()
