"""Exercise the installed Windows GUI/backend on a held loopback download."""
from __future__ import annotations

import argparse
import ctypes as c
from ctypes import wintypes as w
import hashlib
import http.server
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
from scripts.progressive_session import read_json
from tests.run_foxicmp_offline_acceptance import close_window
from tests.harvester_format_matrix import CASES, formats as case_formats


class Windows:
    def __init__(self):
        self.user = c.WinDLL("user32", use_last_error=True)
        self.kernel = c.WinDLL("kernel32", use_last_error=True)
        self.user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        self.user.IsWindowVisible.argtypes = [w.HWND]
        self.user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        self.user.GetClientRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
        self.user.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
        self.kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        self.kernel.OpenProcess.restype = w.HANDLE
        self.kernel.GetExitCodeProcess.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
        self.kernel.CloseHandle.argtypes = [w.HANDLE]
        self.user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
        self.user.ShowWindow.argtypes = [w.HWND, c.c_int]

    def player_windows(self, pid):
        records = []
        callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        @callback_type
        def visit(handle, unused):
            actual = w.DWORD()
            self.user.GetWindowThreadProcessId(handle, c.byref(actual))
            if actual.value == pid:
                title = c.create_unicode_buffer(1000)
                self.user.GetWindowTextW(handle, title, len(title))
                rect = w.RECT()
                self.user.GetClientRect(handle, c.byref(rect))
                records.append({"handle": int(handle), "title": title.value,
                                "visible": bool(self.user.IsWindowVisible(handle)),
                                "size": [rect.right, rect.bottom]})
            return True
        self.user.EnumWindows(visit, 0)
        return records

    def window(self, pid, minimum=(800, 500)):
        found = []
        callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        @callback_type
        def visit(handle, unused):
            actual = w.DWORD()
            self.user.GetWindowThreadProcessId(handle, c.byref(actual))
            rect = w.RECT()
            self.user.GetClientRect(handle, c.byref(rect))
            if (actual.value == pid and self.user.IsWindowVisible(handle)
                    and rect.right >= minimum[0] and rect.bottom >= minimum[1]):
                found.append(handle)
            return True
        self.user.EnumWindows(visit, 0)
        return found[0] if found else None

    def click(self, handle, x, y):
        rect = w.RECT()
        assert self.user.GetClientRect(handle, c.byref(rect))
        assert (rect.right, rect.bottom) == (900, 620), (rect.right, rect.bottom)
        location = (y << 16) | x
        for message, buttons in ((0x200, 0), (0x201, 1), (0x202, 0)):
            assert self.user.PostMessageW(handle, message, buttons, location)
            time.sleep(.08)

    def snapshot_processes(self):
        command = ("Get-CimInstance Win32_Process | Where-Object {$_.Name -eq 'YouTubeHarvester.exe'} | "
                   "Select ProcessId,ParentProcessId,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", command],
                                capture_output=True, text=True, timeout=15)
        result.check_returncode()
        rows = json.loads(result.stdout)
        return rows if isinstance(rows, list) else [rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harvester", type=Path, required=True)
    parser.add_argument("--classic", type=Path, help="Legacy alias for --player with the Classic edition")
    parser.add_argument("--player", type=Path)
    parser.add_argument("--edition", choices=("classic", "qt"), default="classic")
    parser.add_argument("--case", choices=tuple(CASES), default="h264-aac")
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--hide-player-once", action="store_true", help="Inject native Qt visibility loss after opening")
    args = parser.parse_args()
    if args.edition != "classic":
        parser.error("Windows download acceptance is Classic-only; Qt is tested only on Linux")
    if args.hide_player_once:
        parser.error("The Windows Qt visibility scenario is historical and outside the active scope")
    player = args.player or args.classic
    if player is None:
        parser.error("--player is required")
    root = args.work.resolve()
    root.mkdir(parents=True, exist_ok=False)
    fixture = json.loads((args.fixtures / "fixtures.json").read_text())
    rows = CASES[args.case]
    media_files = {row[0] for row in rows}
    separate_input = len(rows) == 2
    live_subtitles = True
    for filename, expected in fixture["sha256"].items():
        assert hashlib.sha256((args.fixtures / filename).read_bytes()).hexdigest() == expected
    tails = threading.Event()
    requests = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            filename = self.path.lstrip("/")
            if filename not in media_files | {"subtitles.vtt", "cover.png"}:
                self.send_error(404)
                return
            data = (args.fixtures / filename).read_bytes()
            requests.append(filename)
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            prefix = fixture["prefixes"].get(filename, len(data))
            try:
                self.wfile.write(data[:prefix])
                self.wfile.flush()
                if prefix < len(data):
                    if not tails.wait(150):
                        return
                    self.wfile.write(data[prefix:])
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *unused):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    media_id = f"qaFmt{list(CASES).index(args.case):06d}"
    info = {"id": media_id, "title": "Installed Harvester " + args.case, "uploader": "Local QA",
            "extractor": "youtube", "extractor_key": "Youtube", "duration": 30, "is_live": False,
            "webpage_url": base, "chapters": [
                {"start_time": 0, "end_time": 15, "title": "First"},
                {"start_time": 15, "end_time": 30, "title": "Second"}],
            "subtitles": {"en": [{"url": base + "/subtitles.vtt", "ext": "vtt"}]},
            "thumbnails": [{"id": "0", "url": base + "/cover.png"}],
            "formats": case_formats(args.case, base)}
    info_path = root / "fixture.info.json"
    info_path.write_text(json.dumps(info), encoding="utf-8")
    for name in ("data", "config", "cache", "temp", "final", "locks"):
        (root / name).mkdir()
    (root / "data/queue.txt").write_text(f"https://www.youtube.com/watch?v={media_id}\n", encoding="utf-8")
    (root / "data/channels.txt").touch()
    (root / "config/settings.json").write_text(json.dumps({
        "language": "ru", "temp_dir": str(root / "temp"), "download_dir": str(root / "final"),
        "cleanup_temp": False, "clipboard_watch_enabled": False, "telegram_enabled": False,
        "startup_display_mode": "taskbar", "foxicmp_edition": args.edition,
        "quick_download_hotkey": "Ctrl+Alt+Shift+F24", "system_notifications_enabled": False,
    }), encoding="utf-8")
    env = os.environ.copy()
    for name in list(env):
        if name.startswith("YTD_") or name in {"QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "PYTHONPATH"}:
            env.pop(name, None)
    env.update({"QT_QPA_PLATFORM": "windows", "YTD_DATA_DIR": str(root / "data"),
        "YTD_CONFIG_DIR": str(root / "config"), "YTD_CACHE_DIR": str(root / "cache"),
        "YTD_LOCK_DIR": str(root / "locks"), "YTD_SKIP_USAGE_RULES": "1", "YTD_SKIP_CHANNEL_METADATA": "1",
        "YTD_SOCKET_TIMEOUT": "120",
        "YTD_AUDIO_FORMAT_ID": "1" if separate_input else "0",
        "YTD_AUDIO_FORMAT_KIND": "audio" if separate_input else "combined",
        "YTD_SUBTITLE_SELECTIONS_JSON": '["manual:en"]', "HTTP_PROXY": "", "HTTPS_PROXY": "", "ALL_PROXY": "",
        "NO_PROXY": "127.0.0.1,localhost", "YTD_YT_DLP_COMMAND_JSON": json.dumps([
            str(args.harvester), "--run-yt-dlp", "--ignore-config", "--proxy", "", "--no-update", "--load-info-json", str(info_path)])})
    assert "YTD_FOXICMP_PLAYER" not in env and "YTD_APP_DIR" not in env
    windows = Windows()
    from PyQt5.QtWidgets import QApplication
    app = QApplication([])
    child = player_pid = backend_handle = None
    result = {"passed": False, "installedHarvester": str(args.harvester), "player": str(player), "edition": args.edition,
              "case": args.case, "liveSubtitlesExpected": live_subtitles,
              "source": "generated loopback fixtures loaded through normal --load-info-json", "internetRequired": False,
              "sourceGuiImported": False, "statusSynthesized": False, "playerOverride": False}
    phase = "startup"

    def wait(label, read, valid, timeout=45):
        end, last = time.monotonic() + timeout, None
        while time.monotonic() < end:
            app.processEvents()
            if child is not None and child.poll() is not None:
                raise RuntimeError(f"Harvester exited: {child.returncode}")
            try:
                last = read()
                if valid(last):
                    return last
            except (FileNotFoundError, ConnectionRefusedError, BrokenPipeError):
                pass
            except ApiError as error:
                if error.code != "unknown_session":
                    raise
            time.sleep(.2)
        raise TimeoutError(f"{label}: {last}")

    def screenshot(handle, name):
        picture = app.primaryScreen().grabWindow(int(handle))
        assert not picture.isNull() and picture.save(str(root / name))

    def incomplete(manifest):
        writer = read_json(manifest)
        tracks = [{"available": t["availablePrefixBytes"], "expected": t["expectedTotalBytes"]}
                  for t in writer["tracks"].values()]
        assert not tails.is_set() and all(t["available"] < t["expected"] for t in tracks)
        return tracks

    try:
        client = ProgressiveClient(str(player))
        try:
            client.request({"version": 1, "action": "capabilities"}, timeout=.3)
        except OSError:
            pass
        else:
            raise RuntimeError("Installed player is already running; do not interrupt it")
        child = subprocess.Popen([str(args.harvester), "--start-window"], env=env, cwd=args.harvester.parent,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result["guiPid"] = child.pid
        handle = wait("installed GUI", lambda: windows.window(child.pid), bool)
        assert windows.user.SetWindowPos(handle, 0, 60, 60, 900, 620, 0x14)
        time.sleep(1)
        screenshot(handle, "harvester-before.png")
        phase = "download-button"
        windows.click(handle, 48, 72)
        status_file = root / "data/status.json"
        state = wait("real downloader manifest", lambda: read_json(status_file), lambda s: bool(s.get("foxicmp_manifest")))
        manifest = Path(state["foxicmp_manifest"])
        if args.edition == "qt":
            from scripts.foxicmp_preview import player_profile
            profile = player_profile(manifest.parent)
            client = ProgressiveClient(str(player), profile=str(profile))
            result["privatePlayerProfile"] = str(profile)
        phase = "preview-readiness"
        wait("preview ready", lambda: read_json(manifest.parent / "preview.json"), lambda s: s.get("ready") is True)
        time.sleep(1.5)
        result["initialClickPrefixes"] = incomplete(manifest)
        screenshot(handle, "harvester-ready.png")
        phase = "play-button"
        windows.click(handle, 158, 524)
        wait("GUI Play accepted", lambda: read_json(manifest.parent / "preview.json"),
             lambda s: s.get("state") in {"opening", "playing"})
        sid = wait("native session", lambda: read_json(manifest.parent / "snapshot.json"), bool)["sessionId"]
        status = lambda: client.command("status", sid)
        player_pid = int(wait("native player PID", lambda: client.request({"version": 1, "action": "capabilities"}),
                              lambda value: bool(value.get("pid")))["pid"])
        result["nativePlayerPid"] = player_pid
        if args.hide_player_once:
            assert args.edition == "qt", "Native visibility injection is Qt-only"
            early = wait("early native playback", status, lambda s: s.get("state") == "playing"
                         and 0 < s.get("positionSeconds", 0) < .5)
            hidden = windows.window(player_pid, (200, 100))
            assert hidden, "Expected an initially visible native window"
            windows.user.ShowWindow(hidden, 0)
            assert not windows.user.IsWindowVisible(hidden)
            result["injectedNativeWindowHide"] = True
            result["nativePositionAtHide"] = early["positionSeconds"]
        playing = wait("installed player playback", status, lambda s: s.get("state") == "playing"
                       and s.get("positionSeconds", 0) > 1 and (not live_subtitles
                           or any(t.get("loaded") for t in s.get("subtitleTracks", []))))
        result["startObservation"] = playing
        incomplete(manifest)
        assert len(playing["appliedMetadata"]["chapters"]) == 2
        assert not any(t.get("backendErrorCode") or t.get("errorCode") for t in playing["subtitleTracks"])
        result["playerWindowsBeforeCapture"] = windows.player_windows(player_pid)
        player_window = wait("player window", lambda: windows.window(player_pid, (200, 100)), bool, timeout=15)
        result["windowShownWithoutTestAssistance"] = True
        picture_name = args.edition + ("-subtitles.png" if live_subtitles else "-video.png")
        screenshot(player_window, picture_name)
        result.update(previewPassed=True, progressiveSubtitlesLoaded=any(
            t.get("loaded") for t in playing.get("subtitleTracks", [])), previewScreenshot=picture_name)
        if not live_subtitles:
            result["liveSubtitleLimitation"] = "The installed Harvester muxed profile does not publish separate subtitles"
        processes = windows.snapshot_processes()
        own = [p for p in processes if p["ExecutablePath"] and Path(p["ExecutablePath"]).resolve() == args.harvester.resolve()]
        backend = next(p for p in own if "--run-script downloader.py" in p["CommandLine"])
        assert any("--run-script progressive_download.py" in p["CommandLine"] and "--load-info-json" in p["CommandLine"] for p in own)
        assert any("--v2-provider" in p["CommandLine"] for p in own)
        result["installedProcessTree"] = own
        backend_handle = windows.kernel.OpenProcess(0x1000 | 0x100000, False, backend["ProcessId"])
        assert backend_handle
        phase = "reopen"
        previous = player_pid
        close_window(previous)
        wait("Play ready again", lambda: read_json(manifest.parent / "preview.json"), lambda s: s.get("ready") is True)
        time.sleep(1.5)
        result["reopenClickPrefixes"] = incomplete(manifest)
        windows.click(handle, 158, 524)
        player_pid = int(wait("new player PID", lambda: client.request({"version": 1, "action": "capabilities"}),
                              lambda s: s.get("pid") and int(s["pid"]) != previous)["pid"])
        wait("reopened subtitles", status, lambda s: s.get("state") == "playing" and s.get("positionSeconds", 0) > 1
             and (not live_subtitles or any(t.get("loaded") for t in s.get("subtitleTracks", []))))
        reopened_window = wait("reopened player window", lambda: windows.window(player_pid, (200, 100)),
                               bool, timeout=15)
        screenshot(reopened_window, args.edition + "-reopened-subtitles.png")
        result["reopenWindowShownWithoutTestAssistance"] = True
        result["reopenVerified"] = True
        phase = "buffering"
        paused = wait("buffer exhaustion", status, lambda s: s.get("state") == "buffering", timeout=35)
        tails.set()
        wait("resume", status, lambda s: s.get("state") == "playing" and
             s.get("positionSeconds", 0) > paused["positionSeconds"] + .2)
        result["bufferingAndResumeVerified"] = True
        phase = "finalizing"
        final_status = wait("completed run", lambda: read_json(status_file), lambda s: s.get("last_run_completed_at", 0) > 0)
        result["finalStatus"] = final_status
        assert final_status["last_run_failed_count"] == 0, final_status
        assert final_status["last_run_new_count"] == 1, final_status
        receipt = wait("explicit reader release", lambda: read_json(manifest.parent / "release.json"),
                       lambda value: value.get("released") is True)
        assert receipt.get("released") is True and receipt.get("reader", {}).get("filesClosed") is True
        exit_code = w.DWORD()
        def backend_exit():
            assert windows.kernel.GetExitCodeProcess(backend_handle, c.byref(exit_code))
            return exit_code.value
        wait("backend exit", backend_exit, lambda code: code != 259)
        assert exit_code.value == 0
        final_files = [p for p in (root / "final").rglob("*") if p.suffix.lower() in {".mp4", ".mkv"}]
        assert len(final_files) == 1, final_files
        final = final_files[0]
        probe = args.harvester.parent / "_internal/ffmpeg/ffprobe.exe"
        details = json.loads(subprocess.check_output([str(probe), "-v", "quiet", "-show_streams", "-show_chapters", "-of", "json", str(final)]))
        assert len(details["chapters"]) == 2
        assert any(t.get("codec_type") == "subtitle" for t in details["streams"])
        assert any(t.get("disposition", {}).get("attached_pic") or
                   t.get("codec_type") == "attachment" and t.get("tags", {}).get("mimetype", "").startswith("image/")
                   for t in details["streams"])
        assert (root / "data/yt_archive.txt").read_text().count(media_id) == 1
        assert (root / "data/queue.txt").read_text().strip() == ""
        assert all(requests.count(filename) == 1 for filename in media_files)
        writer = read_json(manifest)
        for track, row in zip(writer["tracks"].values(), rows):
            assert hashlib.sha256((manifest.parent / track["path"]).read_bytes()).hexdigest() == fixture["sha256"][row[0]]
        result.update(passed=True, backendExitCode=exit_code.value, visibleSrtScreenshot=picture_name,
                      reopenVerified=True, bufferingAndResumeVerified=True, explicitFilesClosed=True,
                      finalChapters=2, finalSubtitle=True, finalCover=True, finalArchiveExactlyOnce=True,
                      requests=requests, finalStatus=final_status, finalFile=str(final), originalsUnchanged=True)
    except Exception as error:
        result.update(phase=phase, errorType=type(error).__name__, error=str(error)[:2000],
                      traceback=traceback.format_exc())
    finally:
        tails.set()
        (root / "data/stop_requested").touch()
        if player_pid:
            close_window(player_pid)
        if child is not None and child.poll() is None:
            close_window(child.pid)
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=10)
            result["guiExitCode"] = child.returncode
            if child.returncode != 0:
                result.update(passed=False, shutdownError="Installed GUI did not exit cleanly")
        if backend_handle:
            windows.kernel.CloseHandle(backend_handle)
        server.shutdown()
        server.server_close()
        (root / "result.json").write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n")
        print(json.dumps(result, ensure_ascii=True), flush=True)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
