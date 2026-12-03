"""Real Linux Harvester GUI and bundled Qt player, isolated loopback acceptance."""

from __future__ import annotations

import argparse
import array
import ctypes as c
import ctypes.util
import hashlib
import http.server
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
from scripts.foxicmp_preview import bundled_player
from scripts.progressive_session import read_json
from tests.harvester_format_matrix import CASES, formats
from yth_updater import managed_yt_dlp_path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def processes():
    result = {}
    for path in Path("/proc").iterdir():
        if not path.name.isdigit():
            continue
        try:
            stat = (path / "stat").read_text().rsplit(")", 1)[1].split()
            args = (
                (path / "cmdline")
                .read_bytes()
                .decode(errors="replace")
                .strip("\0")
                .split("\0")
            )
            if stat[0] != "Z" and args != [""]:
                result[int(path.name)] = {
                    "pid": int(path.name),
                    "ppid": int(stat[1]),
                    "args": args,
                }
        except (OSError, ValueError, IndexError):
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


class Desktop:
    def __init__(self):
        self.env = os.environ.copy()
        self.env["LD_LIBRARY_PATH"] = os.environ["YTH_XDO_LIB"]
        self.xdo = os.environ["YTH_XDO"]

    def command(self, *args, optional=False):
        p = subprocess.run(
            [self.xdo, *map(str, args)],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if not optional:
            p.check_returncode()
        return p.stdout.strip()

    def windows(self, pid, minimum=(200, 100)):
        found = []
        for handle in self.command(
            "search", "--onlyvisible", "--pid", pid, "--name", ".", optional=True
        ).splitlines():
            tree = subprocess.run(
                ["xwininfo", "-id", handle, "-tree"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            ).stdout
            root_id = re.search(r"Root window id: (0x[0-9a-f]+)", tree)
            parent_id = re.search(r"Parent window id: (0x[0-9a-f]+)", tree)
            if not root_id or not parent_id or root_id[1] != parent_id[1]:
                continue
            raw = self.command("getwindowgeometry", "--shell", handle, optional=True)
            geometry = dict(
                line.split("=", 1) for line in raw.splitlines() if "=" in line
            )
            if (
                int(geometry.get("WIDTH", 0)) >= minimum[0]
                and int(geometry.get("HEIGHT", 0)) >= minimum[1]
            ):
                found.append(
                    (int(geometry["WIDTH"]) * int(geometry["HEIGHT"]), int(handle))
                )
        return [handle for _, handle in sorted(found, reverse=True)]

    def click(self, handle, x, y):
        self.command("windowraise", handle)
        self.command("windowfocus", handle)
        self.command("mousemove", "--window", handle, x, y)
        time.sleep(0.1)
        self.command("click", "1")

    def close(self, handle):
        # WM_DELETE_WINDOW, not XDestroyWindow or a process kill.
        lib = c.CDLL(ctypes.util.find_library("X11"))
        lib.XOpenDisplay.argtypes = [c.c_char_p]
        lib.XOpenDisplay.restype = c.c_void_p
        lib.XInternAtom.argtypes = [c.c_void_p, c.c_char_p, c.c_int]
        lib.XInternAtom.restype = c.c_ulong

        class Data(c.Union):
            _fields_: ClassVar = [
                ("b", c.c_char * 20),
                ("s", c.c_short * 10),
                ("l", c.c_long * 5),
            ]

        class Message(c.Structure):
            _fields_: ClassVar = [
                ("type", c.c_int),
                ("serial", c.c_ulong),
                ("send", c.c_int),
                ("display", c.c_void_p),
                ("window", c.c_ulong),
                ("message_type", c.c_ulong),
                ("format", c.c_int),
                ("data", Data),
            ]

        class Event(c.Union):
            _fields_: ClassVar = [("message", Message), ("pad", c.c_long * 24)]

        lib.XSendEvent.argtypes = [
            c.c_void_p,
            c.c_ulong,
            c.c_int,
            c.c_long,
            c.POINTER(Event),
        ]
        lib.XFlush.argtypes = [c.c_void_p]
        lib.XCloseDisplay.argtypes = [c.c_void_p]
        display = lib.XOpenDisplay(None)
        assert display
        try:
            event = Event()
            event.message = Message(
                type=33,
                send=1,
                display=display,
                window=handle,
                message_type=lib.XInternAtom(display, b"WM_PROTOCOLS", 0),
                format=32,
            )
            event.message.data.l[0] = lib.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
            assert lib.XSendEvent(display, handle, 0, 0, c.byref(event))
            lib.XFlush(display)
        finally:
            lib.XCloseDisplay(display)


def case_check(case, root, fixtures, player, app):
    from PyQt5.QtCore import QRect

    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows = CASES[case]
    media = {r[0] for r in rows}
    fixture = json.loads((fixtures / "fixtures.json").read_text())
    tails = threading.Event()
    requests = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.lstrip("/")
            if name not in media | {"subtitles.vtt", "cover.png"}:
                self.send_error(404)
                return
            data = (fixtures / name).read_bytes()
            requests.append(name)
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            prefix = fixture["prefixes"].get(name, len(data))
            try:
                self.wfile.write(data[:prefix])
                self.wfile.flush()
                if prefix < len(data) and tails.wait(180):
                    self.wfile.write(data[prefix:])
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:" + str(server.server_port)
    media_id = "qaFmt" + f"{list(CASES).index(case):06d}"
    info = {
        "id": media_id,
        "title": "Linux Harvester " + case,
        "uploader": "Local QA",
        "extractor": "youtube",
        "extractor_key": "Youtube",
        "duration": 30,
        "is_live": False,
        "webpage_url": base,
        "chapters": [
            {"start_time": 0, "end_time": 15, "title": "First"},
            {"start_time": 15, "end_time": 30, "title": "Second"},
        ],
        "subtitles": {"en": [{"url": base + "/subtitles.vtt", "ext": "vtt"}]},
        "thumbnails": [{"id": "0", "url": base + "/cover.png"}],
        "formats": formats(case, base),
    }
    info_path = root / "fixture.info.json"
    info_path.write_text(json.dumps(info))
    for name in (
        "data",
        "config",
        "cache",
        "temp",
        "final",
        "locks",
        "trace",
        "xdg-config",
        "xdg-data",
    ):
        (root / name).mkdir(mode=0o700)
    (root / "data/queue.txt").write_text(
        "https://www.youtube.com/watch?v=" + media_id + "\n"
    )
    (root / "data/channels.txt").touch()
    (root / "config/settings.json").write_text(
        json.dumps(
            {
                "language": "ru",
                "temp_dir": str(root / "temp"),
                "download_dir": str(root / "final"),
                "download_engine": "python",
                "cleanup_temp": False,
                "clipboard_watch_enabled": False,
                "telegram_enabled": False,
                "startup_display_mode": "taskbar",
                "foxicmp_edition": "qt",
                "quick_download_hotkey": "Ctrl+Alt+Shift+F24",
                "system_notifications_enabled": False,
            }
        )
    )
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("YTD_") or key in {
            "QT_PLUGIN_PATH",
            "QT_QPA_PLATFORM_PLUGIN_PATH",
            "PYTHONPATH",
        }:
            env.pop(key, None)
    tool = managed_yt_dlp_path()
    command = [str(tool)] if tool.is_file() else [sys.executable, "-m", "yt_dlp"]
    env.update(
        YTD_DATA_DIR=str(root / "data"),
        YTD_CONFIG_DIR=str(root / "config"),
        YTD_CACHE_DIR=str(root / "cache"),
        YTD_LOCK_DIR=str(root / "locks"),
        YTD_SKIP_USAGE_RULES="1",
        YTD_SKIP_CHANNEL_METADATA="1",
        YTD_SOCKET_TIMEOUT="120",
        YTD_AUDIO_FORMAT_ID="1" if len(rows) == 2 else "0",
        YTD_AUDIO_FORMAT_KIND="audio" if len(rows) == 2 else "combined",
        YTD_SUBTITLE_SELECTIONS_JSON='["manual:en"]',
        YTD_YT_DLP_COMMAND_JSON=json.dumps(
            command
            + [
                "--ignore-config",
                "--proxy",
                "",
                "--no-update",
                "--load-info-json",
                str(info_path),
            ]
        ),
        XDG_CONFIG_HOME=str(root / "xdg-config"),
        XDG_DATA_HOME=str(root / "xdg-data"),
        HTTP_PROXY="",
        HTTPS_PROXY="",
        ALL_PROXY="",
        NO_PROXY="127.0.0.1,localhost",
    )
    assert "YTD_FOXICMP_PLAYER" not in env and "YTD_APP_DIR" not in env
    desktop = Desktop()
    result = {
        "case": case,
        "edition": "linux-qt",
        "passed": False,
        "sourceGuiImported": False,
        "playerOverride": False,
        "statusSynthesized": False,
        "internetRequired": False,
        "harvester": str(ROOT / "start_tray.sh"),
        "player": str(player),
        "source": "same generated loopback corpus as Windows",
    }
    trace = gui_pid = player_pid = None
    phase = "startup"

    def wait(label, read, valid, timeout=50):
        last = None
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents()
            try:
                last = read()
                (root / "last-observation.json").write_text(
                    json.dumps({"waiting": label, "value": last}, default=str)
                )
                if valid(last):
                    return last
            except (FileNotFoundError, ConnectionRefusedError, BrokenPipeError):
                pass
            except ApiError as error:
                if error.code != "unknown_session":
                    raise
            time.sleep(0.15)
        raise TimeoutError(label + ": " + str(last)[:1800])

    def capture(handle, name):
        image = app.primaryScreen().grabWindow(handle)
        assert not image.isNull() and image.save(str(root / name))
        q = image.toImage()
        crop = q.copy(QRect(5, 50, max(1, q.width() - 10), max(1, q.height() - 160)))
        colors = {
            crop.pixel(x, y)
            for x in range(0, crop.width(), 12)
            for y in range(0, crop.height(), 12)
        }
        assert len(colors) > 12, "Blank video capture"
        return len(colors)

    def incomplete(path):
        d = read_json(path)
        values = [
            {
                "available": t["availablePrefixBytes"],
                "expected": t["expectedTotalBytes"],
            }
            for t in d["tracks"].values()
        ]
        assert not tails.is_set() and all(
            0 < v["available"] < v["expected"] for v in values
        )
        return values

    def exit_code(pid):
        p = root / "trace" / ("process." + str(pid))
        if not p.exists():
            return None
        found = re.findall(
            r"\+\+\+ exited with (\d+) \+\+\+", p.read_text(errors="replace")
        )
        return int(found[-1]) if found else None

    try:
        with (root / "harvester.log").open("wb") as log:
            trace = subprocess.Popen(
                [
                    "strace",
                    "-ff",
                    "-e",
                    "trace=process",
                    "-o",
                    str(root / "trace/process"),
                    "/bin/bash",
                    str(ROOT / "start_tray.sh"),
                    "--start-window",
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

        def find_gui():
            return next(
                (
                    r["pid"]
                    for r in descendants(trace.pid)
                    if str(ROOT / "tray_launcher.py") in r["args"]
                    and "--start-window" in r["args"]
                ),
                None,
            )

        gui_pid = wait("Harvester PID", find_gui, bool)
        result["guiPid"] = gui_pid
        window = wait(
            "Harvester window", lambda: desktop.windows(gui_pid, (700, 500)), bool
        )[0]
        desktop.command("windowsize", window, 900, 620)
        desktop.command("windowmove", window, 30, 30)
        time.sleep(1)
        capture(window, "harvester-before.png")
        desktop.click(window, 48, 72)
        phase = "download-button"
        state = wait(
            "real download manifest",
            lambda: read_json(root / "data/status.json"),
            lambda s: bool(s.get("foxicmp_manifest")),
        )
        manifest = Path(state["foxicmp_manifest"])
        profile = manifest.parent / "player-profile"
        profile.mkdir(mode=0o700, exist_ok=True)
        (profile / "FoxicMPQt.ini").write_text(
            "[integration]\nprompted=true\n[input]\nmpris=false\n[video]\noutput=software\n[playback]\nhardwareDecoding=false\n[audio]\nmute=false\nvolume=75\n"
        )
        client = ProgressiveClient(str(player), profile=str(profile))
        phase = "preview-readiness"
        wait(
            "ready",
            lambda: read_json(manifest.parent / "preview.json"),
            lambda s: s.get("ready") is True,
        )
        time.sleep(1)
        result["initialClickPrefixes"] = incomplete(manifest)
        capture(window, "harvester-ready.png")
        desktop.click(window, 158, 524)
        phase = "play-button"
        wait(
            "Play accepted",
            lambda: read_json(manifest.parent / "preview.json"),
            lambda s: s.get("state") in {"opening", "playing"},
        )
        sid = read_json(manifest.parent / "snapshot.json")["sessionId"]
        status = lambda: client.command("status", sid)
        player_pid = int(
            wait(
                "native PID",
                lambda: client.request({"version": 1, "action": "capabilities"}),
                lambda s: bool(s.get("pid")),
            )["pid"]
        )
        result["nativePlayerPid"] = player_pid
        first = wait(
            "playing with subtitles",
            status,
            lambda s: (
                s.get("state") == "playing"
                and s.get("positionSeconds", 0) > 1
                and any(t.get("loaded") for t in s.get("subtitleTracks", []))
            ),
        )
        assert len(first["appliedMetadata"]["chapters"]) == 2
        assert not any(
            t.get("errorCode") or t.get("backendErrorCode")
            for t in first["subtitleTracks"]
        )
        assert all(int(first["decoderIoBytes"][k]) > 0 for k in ("audio", "video"))
        result["startObservation"] = first
        incomplete(manifest)
        native_window = wait(
            "visible native window", lambda: desktop.windows(player_pid), bool
        )[0]
        result["videoCaptureColors"] = capture(native_window, "qt-subtitles.png")
        result["windowShownWithoutTestAssistance"] = True
        with (root / "audio.s16le").open("wb") as pcm:
            sound = subprocess.Popen(
                [
                    "parec",
                    "--device=" + os.environ["PULSE_SINK"] + ".monitor",
                    "--format=s16le",
                    "--rate=48000",
                    "--channels=2",
                ],
                stdout=pcm,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(1)
            sound.terminate()
            sound.wait(timeout=5)
        samples = array.array("h", (root / "audio.s16le").read_bytes())
        rms = math.sqrt(sum(v * v for v in samples) / max(1, len(samples)))
        assert len(samples) > 10000 and rms > 1, ("Silent private audio output", rms)
        result["privateAudioRms"] = rms
        tree = descendants(trace.pid)
        result["processTree"] = tree
        backend = next(
            p["pid"] for p in tree if str(ROOT / "scripts/downloader.py") in p["args"]
        )
        assert any(
            str(ROOT / "scripts/progressive_download.py") in p["args"]
            and "--load-info-json" in p["args"]
            for p in tree
        )
        assert any("--v2-provider" in p["args"] for p in tree)
        phase = "reopen"
        old_pid = player_pid
        desktop.close(native_window)
        wait(
            "native graceful close", lambda: exit_code(old_pid), lambda code: code == 0
        )
        wait(
            "Play ready again",
            lambda: read_json(manifest.parent / "preview.json"),
            lambda s: s.get("ready") is True,
        )
        time.sleep(1)
        result["reopenClickPrefixes"] = incomplete(manifest)
        desktop.click(window, 158, 524)
        player_pid = int(
            wait(
                "new native PID",
                lambda: client.request({"version": 1, "action": "capabilities"}),
                lambda s: bool(s.get("pid")) and int(s["pid"]) != old_pid,
            )["pid"]
        )
        wait(
            "reopened subtitles",
            status,
            lambda s: (
                s.get("state") == "playing"
                and s.get("positionSeconds", 0) > 1
                and any(t.get("loaded") for t in s.get("subtitleTracks", []))
            ),
        )
        native_window = wait(
            "reopened window", lambda: desktop.windows(player_pid), bool
        )[0]
        capture(native_window, "qt-reopened-subtitles.png")
        result.update(
            reopenVerified=True,
            reopenWindowShownWithoutTestAssistance=True,
            firstNativeExitCode=0,
        )
        phase = "buffering"
        paused = wait(
            "buffer exhaustion",
            status,
            lambda s: s.get("state") == "buffering",
            timeout=40,
        )
        tails.set()
        wait(
            "resume",
            status,
            lambda s: (
                s.get("state") == "playing"
                and s.get("positionSeconds", 0) > paused["positionSeconds"] + 0.2
            ),
        )
        result["bufferingAndResumeVerified"] = True
        phase = "finalizing"
        final = wait(
            "download complete",
            lambda: read_json(root / "data/status.json"),
            lambda s: s.get("last_run_completed_at", 0) > 0,
        )
        assert (
            final["last_run_failed_count"] == 0 and final["last_run_new_count"] == 1
        ), final
        receipt = wait(
            "filesClosed",
            lambda: read_json(manifest.parent / "release.json"),
            lambda s: s.get("released") is True,
        )
        assert receipt.get("reader", {}).get("filesClosed") is True
        wait("downloader exit", lambda: exit_code(backend), lambda code: code == 0)
        movies = [
            p
            for p in (root / "final").rglob("*")
            if p.suffix.lower() in {".mp4", ".mkv"}
        ]
        assert len(movies) == 1, movies
        details = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "quiet",
                    "-show_streams",
                    "-show_chapters",
                    "-of",
                    "json",
                    str(movies[0]),
                ]
            )
        )
        assert len(details["chapters"]) == 2
        assert any(t.get("codec_type") == "subtitle" for t in details["streams"])
        assert any(
            t.get("disposition", {}).get("attached_pic")
            or t.get("codec_type") == "attachment"
            and t.get("tags", {}).get("mimetype", "").startswith("image/")
            for t in details["streams"]
        )
        assert (root / "data/yt_archive.txt").read_text().count(media_id) == 1
        assert (root / "data/queue.txt").read_text().strip() == ""
        assert all(requests.count(name) == 1 for name in media)
        for track, row in zip(read_json(manifest)["tracks"].values(), rows):
            assert sha(manifest.parent / track["path"]) == fixture["sha256"][row[0]]
        assert (manifest.parent / "cover.jpg").is_file()
        desktop.close(native_window)
        wait(
            "second graceful native exit",
            lambda: exit_code(player_pid),
            lambda code: code == 0,
        )
        result.update(
            passed=True,
            previewPassed=True,
            progressiveSubtitlesLoaded=True,
            explicitFilesClosed=True,
            finalChapters=2,
            finalSubtitle=True,
            finalCover=True,
            previewCoverFile=True,
            finalArchiveExactlyOnce=True,
            originalsUnchanged=True,
            backendExitCode=0,
            secondNativeExitCode=0,
            finalFile=str(movies[0]),
            requests=requests,
            finalStatus=final,
        )
    except Exception as error:  # noqa: BLE001 - Retain diagnostics and clean up all QA children.
        result.update(
            passed=False,
            phase=phase,
            errorType=type(error).__name__,
            error=str(error)[:2500],
            traceback=traceback.format_exc(),
        )
    finally:
        (root / "result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        )
        tails.set()
        (root / "data/stop_requested").touch()
        if player_pid and player_pid in processes():
            for handle in desktop.windows(player_pid):
                desktop.close(handle)
            time.sleep(0.5)
        if gui_pid and gui_pid in processes():
            for handle in desktop.windows(gui_pid):
                desktop.close(handle)
            time.sleep(0.3)
            if gui_pid in processes():
                os.kill(gui_pid, signal.SIGTERM)
                result["harvesterCleanup"] = (
                    "SIGTERM after WM_DELETE_WINDOW; tray/background app"
                )
        if trace:
            try:
                trace.wait(timeout=10)
            except subprocess.TimeoutExpired:
                for child in descendants(trace.pid):
                    if child["pid"] != trace.pid:
                        try:
                            os.kill(child["pid"], signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                try:
                    trace.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    trace.terminate()
                    trace.wait(timeout=5)
            result["traceWrapperExitCode"] = trace.returncode
        server.shutdown()
        server.server_close()
        (root / "result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixtures", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--cases", default=",".join(CASES))
    args = p.parse_args()
    assert (
        sys.platform.startswith("linux")
        and os.environ.get("YTH_FORMAT_ISOLATED") == "1"
    )
    assert os.environ.get("YTH_PRIVATE_TEST_BUS") == "1" and os.environ[
        "PULSE_SERVER"
    ].startswith("unix:/tmp/yth-format-isolation.")
    cases = args.cases.split(",")
    assert set(cases) <= CASES.keys() and len(cases) == len(set(cases))
    root = args.work.resolve()
    os.umask(0o077)
    root.mkdir(parents=True, mode=0o700, exist_ok=False)
    fixtures = args.fixtures.resolve()
    fixture = json.loads((fixtures / "fixtures.json").read_text())
    assert all(
        sha(fixtures / name) == value for name, value in fixture["sha256"].items()
    )
    player = bundled_player(ROOT)
    assert player and player.name == "foxicmp-qt"
    guarded = [
        ROOT / ".env",
        ROOT / "channel_rules.json",
        ROOT / "channels.txt",
        Path.home() / ".config/YTD/settings.json",
        Path.home() / ".local/share/applications/yt-harvester.desktop",
        ROOT / "FoxicMP/FoxicMPQt.ini",
        ROOT / "FoxicMP/foxicmp-qt",
        ROOT / "FoxicMP/foxicmp-demux-worker",
        ROOT / "FoxicMP/foxicmp-remux-stream-worker",
        ROOT / "tray_launcher.py",
        ROOT / "scripts/downloader.py",
        ROOT / "scripts/progressive_download.py",
        ROOT / "scripts/foxicmp_preview.py",
        ROOT / "scripts/foxicmp_profiles.py",
        ROOT / "scripts/foxicmp_remux.py",
        Path(
            "/media/sf_Studio/Programs/MPMY-src/_bin/FoxicMPQt-linux-x64/FoxicMPQt.ini"
        ),
    ]
    baseline = {str(path): sha(path) if path.is_file() else None for path in guarded}
    (root / "baseline.json").write_text(json.dumps(baseline, indent=2))
    for i, path in enumerate(guarded):
        if path.is_file() and (
            path.suffix in {".ini", ".json", ".desktop"} or path == ROOT / ".env"
        ):
            backup = root / "backup" / str(i)
            backup.parent.mkdir(mode=0o700, exist_ok=True)
            shutil.copy2(path, backup)
    report = {
        "complete": False,
        "results": [],
        "player": str(player),
        "playerSha256": sha(player),
        "harvesterEntry": str(ROOT / "start_tray.sh"),
        "harvesterSourceSha256": sha(ROOT / "tray_launcher.py"),
        "isolation": {
            "display": os.environ["DISPLAY"],
            "pulseServer": os.environ["PULSE_SERVER"],
            "privateBus": True,
            "softwareVideo": True,
        },
        "baseline": baseline,
        "internetRequired": False,
    }
    from PyQt5.QtWidgets import QApplication

    app = QApplication([])

    def save():
        (root / "summary.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        )

    save()
    try:
        for case in cases:
            report["current"] = case
            save()
            result = case_check(case, root / case, fixtures, player, app)
            report["results"].append(result)
            save()
            print(
                json.dumps(
                    {
                        k: result.get(k)
                        for k in ("case", "passed", "phase", "error", "privateAudioRms")
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
            changed = [
                name
                for name, expected in baseline.items()
                if (sha(name) if Path(name).is_file() else None) != expected
            ]
            assert not changed, (
                "Protected user files changed; do not overwrite: " + str(changed)
            )
        report.update(complete=True, current=None, userSettingsUnchanged=True)
    except Exception as error:  # noqa: BLE001 - Report preservation failures without restoring user files.
        report["blockingError"] = str(error)
    finally:
        save()
    return (
        0 if report["complete"] and all(r["passed"] for r in report["results"]) else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
