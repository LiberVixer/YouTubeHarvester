"""Explicit loopback HTTP acceptance for either Qt or Classic; never uses the internet."""
from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run_tool(command):
    return subprocess.run(command, capture_output=True, check=True, timeout=60,
                          creationflags=0x08000000 if os.name == "nt" else 0)


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    for name, source, options in (
        ("h264.mp4", "testsrc2=s=320x180:r=25:d=30", ["-c:v", "libx264", "-preset", "ultrafast", "-g", "25"]),
        ("av1.mp4", "testsrc2=s=320x180:r=25:d=30", ["-c:v", "libaom-av1", "-usage", "realtime", "-cpu-used", "8", "-lag-in-frames", "0", "-threads", "2", "-g", "25"]),
        ("vp9.webm", "testsrc2=s=320x180:r=25:d=30", ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-g", "25"]),
        ("aac.m4a", "sine=frequency=880:sample_rate=48000:duration=30", ["-c:a", "aac", "-ac", "2"]),
        ("opus.webm", "sine=frequency=880:sample_rate=48000:duration=30", ["-c:a", "libopus", "-b:a", "128k", "-ac", "2"]),
    ):
        flags = [] if name.endswith("webm") else ["-movflags", "+delay_moov+frag_keyframe+default_base_moof", "-frag_duration", "1000000"]
        run_tool(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, *options, *flags, str(root / name)])
    run_tool(["ffmpeg", "-v", "error", "-y", "-i", str(root / "h264.mp4"), "-i", str(root / "aac.m4a"),
              "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", str(root / "muxed.mp4")])
    prefixes, hashes = {}, {}
    for path in root.iterdir():
        raw = path.read_bytes()
        packets = json.loads(run_tool(["ffprobe", "-v", "quiet", "-show_packets", "-show_entries",
            "packet=pts_time,pos,size", "-of", "json", str(path)]).stdout)["packets"]
        prefixes[path.name] = max(int(p["pos"]) + int(p["size"]) for p in packets if float(p["pts_time"]) < 15)
        hashes[path.name] = hashlib.sha256(raw).hexdigest()
    (root / "subtitles.vtt").write_text("WEBVTT\n\n00:00:00.000 --> 00:00:15.000\nOffline progressive playback\n", encoding="utf-8")
    (root / "cover.png").write_bytes((ROOT / "assets/video-placeholder.png").read_bytes())
    (root / "fixtures.json").write_text(json.dumps({"prefixes": prefixes, "sha256": hashes}, indent=2) + "\n")


def close_window(pid):
    if os.name != "nt":
        import signal
        os.kill(pid, signal.SIGTERM)
        return
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL("user32", use_last_error=True)
    callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]

    @callback_type
    def visit(window, unused):
        actual = w.DWORD()
        user.GetWindowThreadProcessId(window, c.byref(actual))
        if actual.value == pid:
            user.PostMessageW(window, 0x10, 0, 0)
        return True

    user.EnumWindows(visit, 0)


class HarvesterGui:
    """The real main window and Play signal, with private test data only."""
    def __init__(self, root, edition):
        from unittest.mock import patch
        os.environ.update({
            "YTD_DATA_DIR": str(root / "data"), "YTD_CONFIG_DIR": str(root / "config"),
            "YTD_SETTINGS_FILE": str(root / "settings.json"), "YTD_FINAL_DIR": str(root / "final"),
            "YTD_ENV_FILE": str(root / "config/.env"), "YTD_SKIP_USAGE_RULES": "1",
            "YTD_SKIP_CHANNEL_METADATA": "1", "YTD_PROGRESSIVE_PLAYBACK": "1",
            "YTD_FOXICMP_EDITION": edition,
        })
        from tray_launcher import TrayLauncher, MainWindow
        with (patch.object(TrayLauncher, "setup_global_hotkey"),
              patch.object(TrayLauncher, "cleanup_cache"),
              patch.object(MainWindow, "set_autostart_enabled")):
            self.launcher = TrayLauncher()
            self.launcher.app_settings["progressive_playback"] = True
            self.window = MainWindow(self.launcher)
        self.launcher.is_running = True
        for timer in (self.launcher.timer, self.launcher.schedule_timer,
                      self.launcher.clipboard_timer, self.window.log_timer):
            timer.stop()
        if hasattr(self.window, "foxicmp_edition_combo"):
            combo = self.window.foxicmp_edition_combo
            combo.setCurrentIndex(combo.findData(edition))
        self.root = root
        self.clicks = []
        self.window.show()
        self.pump()

    def report(self, path=None, ready=False, reason="", **details):
        from scripts.progressive_session import atomic_json
        self.launcher.status_file.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(self.launcher.status_file, {
            "state": "downloading", "foxicmp_manifest": str(path or ""),
            "foxicmp_ready": ready, "foxicmp_reason": reason,
            "video_title": details.get("title", "Offline progressive acceptance"),
            "video_thumbnail": details.get("thumbnail", str(ROOT / "fixtures/cover.png")),
            "download_percent": (str(round(100 * details.get("downloaded", 0) /
                details["total"])) if details.get("total") else ""),
        })

    def pump(self):
        self.launcher.app.processEvents()
        self.window.refresh_overview()

    def click(self):
        from scripts.progressive_session import read_json
        self.pump()
        button = self.window.preview_overlay
        assert button.mode == "ready" and button.isVisible() and button.isEnabled()
        writer = read_json(self.window._foxicmp_manifest)
        prefixes = [{"available": t["availablePrefixBytes"], "expected": t["expectedTotalBytes"]}
                    for t in writer["tracks"].values()]
        assert all(t["available"] < t["expected"] for t in prefixes)
        self.clicks.append(prefixes)
        assert self.window.grab().save(str(self.root / f"harvester-ready-{len(self.clicks)}.png"))
        button.click()
        assert button.mode == "opening"

    def close(self):
        self.launcher.is_running = False
        self.window.close()
        self.launcher.app.quit()


def exercise(args, name, rows):
    import yt_dlp

    from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
    from scripts.foxicmp_preview import player_profile, preview_status, request_playback
    from scripts.progressive_download import make_downloader_class
    from scripts.progressive_session import atomic_json, read_json

    root = args.work / name
    root.mkdir(mode=0o700)
    tails = threading.Event()
    failures, requests, adapters = [], [], []
    fixture = json.loads((args.fixtures / "fixtures.json").read_text())
    for file, expected in fixture["sha256"].items():
        if hashlib.sha256((args.fixtures / file).read_bytes()).hexdigest() != expected:
            raise ValueError("Fixture hash mismatch: " + file)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            filename = self.path.lstrip("/")
            if filename not in set(fixture["prefixes"]) | {"subtitles.vtt", "cover.png"}:
                self.send_error(404)
                return
            data = (args.fixtures / filename).read_bytes()
            requests.append(filename)
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                prefix = fixture["prefixes"].get(filename, len(data))
                self.wfile.write(data[:prefix])
                self.wfile.flush()
                if prefix < len(data):
                    tails.wait(90)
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
    formats = [{"format_id": str(i), "url": base + "/" + file, "protocol": "http", "ext": ext,
                "vcodec": vc, "acodec": ac} for i, (file, ext, vc, ac) in enumerate(rows)]
    info = {"id": name, "title": "Offline acceptance " + name, "duration": 30, "extractor": "test", "extractor_key": "Test",
            "webpage_url": base, "formats": formats,
            "chapters": [{"start_time": 0, "end_time": 15, "title": "First"}, {"start_time": 15, "end_time": 30, "title": "Second"}],
            "subtitles": {"en": [{"url": base + "/subtitles.vtt", "ext": "vtt"}]},
            "thumbnails": [{"id": "0", "url": base + "/cover.png"}]}
    params = yt_dlp.parse_options(["--ignore-config", "--proxy", "", "--no-update", "--socket-timeout", "75",
        "-f", "+".join(str(i) for i in range(len(rows))), "--write-thumbnail", "--embed-thumbnail", "--convert-thumbnails", "jpg",
        "--write-subs", "--sub-langs", "en", "--sub-format", "vtt", "--embed-subs", "--embed-metadata", "--embed-chapters",
        "--merge-output-format", "mp4", "--download-archive", str(root / "archive.txt"), "-o", str(root / "finished.%(ext)s")])[3]
    params.update(quiet=True, noprogress=True)
    env = {"YTD_TEMP_DIR": str(root), "YTD_CACHE_DIR": str(root / "cache"), "YTD_FOXICMP_PLAYER": str(args.player),
           "YTD_APP_DIR": str(ROOT), "YTD_STOP_FILE": str(root / "stop_requested"), "YTD_FFMPEG_DIR": str(Path(args.ffmpeg).parent)}
    os.environ.update(env)
    client, pid, manifest, worker = None, None, None, None
    pulse = snapshot_timer = debugger = gui = None
    result = {"case": name, "passed": False, "source": "generated-fixtures-loopback-http", "internetRequired": False}
    if args.diagnostic_no_live_subtitles:
        result["diagnosticNoLiveSubtitles"] = True
    if args.diagnostic_late_subtitles:
        result["diagnosticLateSubtitles"] = True
    if args.diagnostic_classic_srt:
        result["diagnosticClassicSrt"] = True
    phase = "readiness"

    def wait(label, read, predicate, timeout=40):
        end, last = time.monotonic() + timeout, None
        while time.monotonic() < end:
            if gui:
                gui.pump()
            if failures:
                raise failures[0]
            process = getattr(client, "launched_process", None)
            if process is not None and process.pid == pid and process.poll() is not None and label not in {
                    "Play after closing native player", "new player instance", "reopened playback"}:
                result["nativePlayerExit"] = process.returncode
                raise RuntimeError(f"Native player exited during {label}: 0x{process.returncode & 0xffffffff:08x}")
            try:
                last = read()
                if predicate(last):
                    return last
            except (FileNotFoundError, ConnectionRefusedError):
                pass
            except BrokenPipeError:
                pass  # Every wait callback is a read-only query, never a start/update.
            except ApiError as error:
                if error.code not in {"unknown_session", "preparation_busy"}:
                    raise
            time.sleep(.2)
        result["lastObservation"] = last
        raise TimeoutError(label + ": " + str(last)[:800])

    def download():
        try:
            with make_downloader_class(yt_dlp, schema2=True)(params) as ydl:
                adapters.append(ydl)
                ydl.process_ie_result(info, download=True)
        except (OSError, RuntimeError, ValueError, yt_dlp.utils.DownloadError) as error:
            failures.append(error)

    try:
        if args.harvester_gui:
            from scripts import progressive_download
            gui = HarvesterGui(root, "classic" if args.installed_player else "auto")
            original_report = progressive_download.report
            def gui_report(*arguments, **keywords):
                original_report(*arguments, **keywords)
                gui.report(*arguments, **keywords)
            progressive_download.report = gui_report
        worker = threading.Thread(target=download, daemon=True)
        worker.start()

        def ready():
            for path in (root / "foxicmp-sessions").glob("*/session.json"):
                state = preview_status(path, root)
                if state.get("state") in {"unsupported", "unavailable"}:
                    raise RuntimeError("Preview failed: " + str(state.get("error")))
                if state.get("ready"):
                    return path
            return None

        manifest = wait("ready before HTTP tail", ready, bool)
        directory = manifest.parent
        if args.subtitle_label is not None and len(rows) == 2:
            auxiliary = read_json(directory / "auxiliary.json")
            for track in auxiliary.get("tracks", []):
                track["label"] = args.subtitle_label
            atomic_json(directory / "auxiliary.json", auxiliary)
            for adapter in adapters:
                with adapter._session.lock:
                    adapter._session.publish()
            wait("subtitle label publication", lambda: read_json(directory / "snapshot.json"),
                 lambda s: any(t.get("label") == args.subtitle_label for t in s["tracks"] if t["kind"] == "subtitle"))
        phase = "discovery"
        discovery = ProgressiveClient(str(args.player))
        if discovery.info.get("profileSelectable") is False:
            client = discovery
            if os.name == "nt" and discovery.info.get("edition") == "classic" and not args.installed_player:
                import ctypes
                ini = args.player.with_suffix(".ini")
                read = ctypes.WinDLL("kernel32").GetPrivateProfileIntW
                read.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_wchar_p]
                if (read("Settings", "ContextMenuPrompted", 0, str(ini)) != 1
                        or read("Settings", "ContextMenuEnabled", 1, str(ini)) != 0):
                    raise RuntimeError("Classic QA requires a private INI with context-menu registration disabled")
        else:
            profile = player_profile(directory)
            (profile / "FoxicMPQt.ini").write_text("[integration]\nprompted=true\n[audio]\nmute=true\n[video]\noutput=software\n")
            client = ProgressiveClient(str(args.player), profile=str(profile))
        phase = "startup"
        if gui:
            assert not (directory / "play-request.json").exists()
            gui.click()
            capabilities = wait("GUI-launched player", lambda: client.request({"version": 1, "action": "capabilities"}),
                                lambda value: bool(value.get("pid")))
            result.update(launchedByHarvesterGui=True, playerPath=str(args.player),
                          harvesterSource=str(ROOT), privateHarvesterProfile=True)
        else:
            client.ensure_running()
            capabilities = client.request({"version": 1, "action": "capabilities"})
        pid = int(capabilities["pid"])
        result["nativePlayerPid"] = pid
        if args.exception_debugger:
            marker = root / "debugger-ready.txt"
            log = (root / "debugger.log").open("wb")
            debugger = subprocess.Popen([str(args.exception_debugger), str(pid), str(args.player),
                str(args.player.parent), str(marker), str(root / "exception-threads.json")], stdout=log, stderr=log)
            log.close()
            wait("owned debugger ready", lambda: marker.exists() or debugger.poll() is not None, bool, timeout=15)
            if not marker.exists():
                raise RuntimeError("Owned exception debugger could not attach")
        phase = "native-probe"
        probe = client.probe(read_json(directory / "snapshot.json"), str(directory))
        result["nativeProbe"] = {k: probe.get(k) for k in ("supported", "mode", "reasonCode", "reason")}
        if not probe.get("supported"):
            raise RuntimeError("Native probe rejected fixture: " + str(probe.get("reason")))
        phase = "start"
        if not gui:
            request_playback(manifest, root)
        if args.thread_snapshot:
            def capture_threads():
                try:
                    from scripts.progressive_pipe import Win32
                    processes = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object {$_.Name -eq 'FoxicMP64.exe'} | "
                        "Select ProcessId,ParentProcessId,ExecutablePath | ConvertTo-Json -Compress"],
                        capture_output=True, timeout=10, check=False)
                    (root / "native-process.json").write_text(json.dumps({"pid": pid, "birth": Win32().identity(pid),
                        "processes": processes.stdout.decode("utf-8", errors="replace")}))
                    diagnostic = subprocess.run([str(args.thread_snapshot), str(pid), str(args.player), str(args.player.parent)],
                                                capture_output=True, timeout=90, check=False)
                    (root / "native-threads.json").write_bytes(diagnostic.stdout)
                    (root / "native-threads-error.txt").write_bytes(diagnostic.stderr)
                except (OSError, subprocess.SubprocessError) as error:
                    (root / "native-threads-error.txt").write_text(str(error), encoding="utf-8")
            snapshot_timer = threading.Timer(5, capture_threads)
            snapshot_timer.start()
        if args.manifest_pulse:
            def publish_unchanged():
                for adapter in adapters:
                    session = adapter._session
                    if session:
                        with session.lock:
                            session.publish()
            pulse = threading.Timer(2, publish_unchanged)
            pulse.start()
            result["diagnosticUnchangedManifestPulse"] = True
        sid = read_json(manifest)["sessionId"]
        status = lambda: client.command("status", sid)
        playing = wait("native playback", status, lambda s: s.get("state") == "playing" and s.get("positionSeconds", 0) > 1)
        result["startObservation"] = playing
        if gui:
            gui.pump()
            assert gui.window.grab().save(str(root / "harvester-playing.png"))
        if args.diagnostic_late_subtitles:
            atomic_json(directory / "auxiliary.json", read_json(directory / "late-auxiliary.json"))
            for adapter in adapters:
                with adapter._session.lock:
                    adapter._session.publish()
            playing = wait("late subtitle attachment", status,
                           lambda s: any(t.get("loaded") for t in s.get("subtitleTracks", [])))
        writer = read_json(manifest)
        live_subtitles = len(rows) == 2 and writer.get("previewPlan", {}).get("liveSubtitles", True)
        result["liveSubtitlesExpected"] = live_subtitles
        if len(rows) == 2 and not live_subtitles:
            result["liveSubtitleLimitation"] = "Classic SRT graph/update stall; final embedding preserved"
        assert all(t["availablePrefixBytes"] < t["expectedTotalBytes"] for t in writer["tracks"].values())
        assert len(playing.get("appliedMetadata", {}).get("chapters", [])) == 2
        if live_subtitles and not args.diagnostic_no_live_subtitles:
            assert any(t.get("loaded") for t in playing.get("subtitleTracks", []))
            assert all(not t.get("backendErrorCode") for t in playing.get("subtitleTracks", []))
            assert all(t.get("label", "") == (args.subtitle_label or "") for t in playing.get("subtitleTracks", []))
        if args.player_screenshot and os.name == "nt":
            import ctypes as c
            from ctypes import wintypes as w
            from PyQt5.QtWidgets import QApplication
            app = QApplication.instance() or QApplication([])
            user = c.WinDLL("user32")
            user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
            user.IsWindowVisible.argtypes = [w.HWND]
            windows = []
            callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
            @callback_type
            def owned_window(window, unused):
                owner = w.DWORD()
                user.GetWindowThreadProcessId(window, c.byref(owner))
                if owner.value == pid and user.IsWindowVisible(window):
                    windows.append(window)
                return True
            user.EnumWindows(owned_window, 0)
            assert windows, "Visible owned player window"
            picture = app.primaryScreen().grabWindow(int(windows[0]))
            assert not picture.isNull() and picture.save(str(root / "player.png"))
            result["playerScreenshot"] = str(root / "player.png")
        if args.reopen and name == "h264-aac":
            phase = "reopen"
            previous_pid = pid
            close_window(pid)
            wait("Play after closing native player", lambda: preview_status(manifest, root), lambda s: s.get("ready") is True)
            if gui:
                gui.click()
            else:
                request_playback(manifest, root)
            pid = int(wait("new player instance", lambda: client.request({"version": 1, "action": "capabilities"}),
                           lambda s: s.get("pid") and int(s["pid"]) != previous_pid)["pid"])
            playing = wait("reopened playback", status, lambda s: s.get("state") == "playing" and s.get("positionSeconds", 0) > 1)
            result["reopenVerified"] = True
        phase = "buffering"
        paused = wait("buffer exhaustion", status, lambda s: s.get("state") == "buffering", timeout=35)
        tails.set()
        resumed = wait("resume after HTTP tail", status, lambda s: s.get("state") == "playing"
                       and s.get("positionSeconds", 0) > paused.get("positionSeconds", 0) + .2)
        worker.join(timeout=30)
        if worker.is_alive() or failures:
            raise RuntimeError("Final download failed: " + str(failures))
        phase = "files-closed"
        receipt = wait("explicit files-closed receipt", lambda: read_json(directory / "release.json"), lambda r: r.get("released") is True)
        assert receipt.get("reader", {}).get("filesClosed") is True
        phase = "final-media"
        final = root / "finished.mp4"
        details = json.loads(run_tool([args.ffprobe, "-v", "quiet", "-show_streams", "-show_chapters", "-of", "json", str(final)]).stdout)
        assert len(details.get("chapters", [])) == 2, "Final chapter count"
        assert any(s.get("codec_type") == "subtitle" for s in details["streams"]), "Final subtitles"
        assert any(s.get("disposition", {}).get("attached_pic") for s in details["streams"]), "Final cover disposition"
        assert (root / "archive.txt").read_text().count(name) == 1, "Archive registration exactly once"
        assert all(requests.count(file) == 1 for file, *_ in rows), "Single GET per original"
        for track, row in zip(writer["tracks"].values(), rows):
            assert hashlib.sha256((directory / track["path"]).read_bytes()).hexdigest() == fixture["sha256"][row[0]], "Unchanged original " + row[0]
        result.update(passed=True, bothStreamsIncompleteAtStart=True, startPosition=playing["positionSeconds"],
                      bufferedPosition=paused["positionSeconds"], resumedPosition=resumed["positionSeconds"],
                      appliedChapterCount=2, progressiveSubtitlesLoaded=any(t.get("loaded") for t in playing.get("subtitleTracks", [])),
                      progressiveSubtitleLabels=[t.get("label", "") for t in playing.get("subtitleTracks", [])],
                      decoderIoBytes=playing.get("decoderIoBytes"), mediaTracks=playing.get("mediaTracks"),
                      explicitFilesClosed=True, finalChapterCount=2, finalSubtitle=True, finalCover=True,
                      finalArchiveExactlyOnce=True, originalsUnchanged=True, requests=requests)
        if gui:
            result["guiClickIncompletePrefixes"] = gui.clicks
    except Exception as error:  # noqa: BLE001 - Persist diagnostics for any native acceptance failure.
        result.update(errorType=type(error).__name__, error=str(error)[:1200], phase=phase)
        if args.thread_snapshot and pid and not (root / "native-threads.json").exists():
            diagnostic = subprocess.run([str(args.thread_snapshot), str(pid), str(args.player), str(args.player.parent)],
                                        capture_output=True, timeout=90, check=False)
            (root / "native-threads.json").write_bytes(diagnostic.stdout)
            result["threadSnapshotExit"] = diagnostic.returncode
            result["threadSnapshotError"] = diagnostic.stderr.decode("utf-8", errors="replace")[:800]
    finally:
        if pulse:
            pulse.cancel()
        if snapshot_timer:
            snapshot_timer.cancel()
            snapshot_timer.join(timeout=95)
        (root / "stop_requested").touch()
        tails.set()
        for adapter in adapters:
            adapter._cancel.set()
        if worker:
            worker.join(timeout=30)
        if client and manifest:
            try:
                client.release(read_json(manifest)["sessionId"])
            except (OSError, RuntimeError):
                pass
        if pid:
            close_window(pid)
        if debugger:
            try:
                debugger.wait(timeout=10)
            except subprocess.TimeoutExpired:
                debugger.terminate()
                debugger.wait(timeout=5)
        for adapter in adapters:
            provider = getattr(adapter, "_provider", None)
            if provider:
                try:
                    provider.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    provider.terminate()
                    provider.wait(timeout=5)
        if gui:
            from scripts import progressive_download
            progressive_download.report = original_report
            gui.close()
        server.shutdown()
        server.server_close()
        (root / "result.json").write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--player", type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--cases", default="h264-aac,vp9-opus,av1-opus,muxed")
    parser.add_argument("--reopen", action="store_true")
    parser.add_argument("--manifest-pulse", action="store_true", help="Diagnostic only: publish the same confirmed bytes after start")
    parser.add_argument("--diagnostic-no-live-subtitles", action="store_true",
                        help="Diagnostic only: omit preview SRT while preserving final subtitle embedding")
    parser.add_argument("--diagnostic-late-subtitles", action="store_true",
                        help="Diagnostic only: publish SRT after native playback starts")
    parser.add_argument("--diagnostic-classic-srt", action="store_true",
                        help="Diagnostic only: bypass the Classic live-SRT compatibility workaround")
    parser.add_argument("--thread-snapshot", type=Path, help="Optional guarded Windows thread-snapshot helper")
    parser.add_argument("--exception-debugger", type=Path, help="Optional debugger for a directly owned private Classic child")
    parser.add_argument("--subtitle-label", help="Optional explicit display label for the SRT acceptance case")
    parser.add_argument("--provider-diagnostics", action="store_true", help="Use the private broker traceback wrapper")
    parser.add_argument("--player-screenshot", action="store_true", help="Capture only the owned Windows player window")
    parser.add_argument("--harvester-gui", action="store_true", help="Click the actual Harvester cover Play control")
    parser.add_argument("--installed-player", action="store_true", help="Use the preserved installed Classic profile, not a private player INI")
    args = parser.parse_args()
    if args.installed_player and not args.harvester_gui:
        parser.error("--installed-player requires --harvester-gui")
    if args.harvester_gui and "," in args.cases:
        parser.error("Use one case per GUI process")
    if args.provider_diagnostics:
        from scripts import progressive_download
        original_provider_command = progressive_download.provider_command
        def diagnostic_provider(path, owner=0, *, schema2=False):
            if schema2:
                return [sys.executable, str(ROOT / "tests/foxicmp_provider_qa.py"), str(path), str(owner)]
            return original_provider_command(path, owner, schema2=schema2)
        progressive_download.provider_command = diagnostic_provider
    if args.diagnostic_late_subtitles or args.diagnostic_classic_srt:
        from scripts import foxicmp_profiles
        select_profile = foxicmp_profiles.select_profile
        def diagnostic_profile(*arguments):
            plan = select_profile(*arguments)
            if plan is not None and "liveSubtitles" in plan:
                plan["liveSubtitles"] = True
            return plan
        foxicmp_profiles.select_profile = diagnostic_profile
    if args.diagnostic_no_live_subtitles or args.diagnostic_late_subtitles:
        from scripts import foxicmp_preview
        from scripts.progressive_session import atomic_json, read_json
        save_auxiliary = foxicmp_preview.save_auxiliary
        def without_live_subtitles(root, info, ffmpeg):
            if args.diagnostic_late_subtitles:
                save_auxiliary(root, info, ffmpeg)
                atomic_json(root / "late-auxiliary.json", read_json(root / "auxiliary.json"))
            save_auxiliary(root, {**info, "requested_subtitles": {}}, ffmpeg)
        foxicmp_preview.save_auxiliary = without_live_subtitles
    if args.prepare:
        prepare(args.prepare)
        return 0
    if not all((args.fixtures, args.player, args.work)):
        parser.error("--fixtures, --player and --work are required")
    os.environ.update(HTTP_PROXY="", HTTPS_PROXY="", ALL_PROXY="", NO_PROXY="127.0.0.1,localhost")
    args.work.mkdir(parents=True, mode=0o700, exist_ok=False)
    args.fixtures, args.player = args.fixtures.resolve(), args.player.resolve()
    if args.ffmpeg != "ffmpeg":
        os.environ["PATH"] = str(Path(args.ffmpeg).parent) + os.pathsep + os.environ["PATH"]
    # Guard the Python downloader against accidental external service access.
    original_connect = socket.socket.connect
    def loopback_only(stream, address):
        if isinstance(address, tuple) and address[0] not in {"127.0.0.1", "localhost", "::1"}:
            raise RuntimeError("Offline acceptance attempted external networking")
        return original_connect(stream, address)
    socket.socket.connect = loopback_only
    cases = {
        "h264-aac": [("h264.mp4", "mp4", "avc1", "none"), ("aac.m4a", "m4a", "none", "mp4a.40.2")],
        "vp9-opus": [("vp9.webm", "webm", "vp9", "none"), ("opus.webm", "webm", "none", "opus")],
        "av1-opus": [("av1.mp4", "mp4", "av01.0.00M.08", "none"), ("opus.webm", "webm", "none", "opus")],
        "muxed": [("muxed.mp4", "mp4", None, None)],
    }
    results = []
    for name in args.cases.split(","):
        result = exercise(args, name, cases[name])
        results.append(result)
        print(json.dumps(result), flush=True)
    (args.work / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
