"""Opt-in live-service acceptance through the real, privately isolated Linux GUI."""

from __future__ import annotations

import argparse
import array
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
from scripts.progressive_session import atomic_json, read_json
from tests.run_harvester_linux_formats import Desktop, descendants, processes, sha
from yth_updater import managed_yt_dlp_path

if os.name == "nt":
    from tests.harvester_windows_live_tools import (
        Desktop,
        InputMonitor,
        audio_capture,
        audio_outputs,
        descendants,
        exit_code,
        input_tick,
        pause,
        pin,
        processes,
    )


class ScenarioFinished(Exception):
    """A successful negative scenario has no playback lifecycle."""


def script_process(tree, path):
    matches = [
        p
        for p in tree
        if (
            str(path) in p["args"]
            or any(
                p["args"][i : i + 2] == ["--run-script", Path(path).name]
                for i in range(len(p["args"]) - 1)
            )
        )
        and "--v2-provider" not in p["args"]
    ]
    parents = {p["ppid"] for p in matches}
    return next((p["pid"] for p in matches if p["pid"] not in parents), None)


def verify_playback_metadata(status, metadata, auxiliary):
    chapters = metadata.get("chapters", [])
    if chapters:
        expected = [
            {"time": str(c["start100ns"]), "title": c["title"]} for c in chapters
        ]
        assert status.get("appliedMetadata", {}).get("chapters") == expected, (
            "Player chapters differ from source"
        )
    subtitles = auxiliary.get("tracks", [])
    if subtitles:
        if "loadedSubtitleCount" in status:
            assert status["loadedSubtitleCount"] >= len(subtitles), (
                "Player did not load source subtitles"
            )
        tracks = status.get("subtitleTracks", [])
        loaded = {
            t["id"]
            for t in tracks
            if t.get("loaded") and not t.get("error") and not t.get("errorCode")
        }
        assert {t["id"] for t in subtitles} <= loaded, "Player subtitle error"


def release_reader_verified(client, reader_id, directory):
    try:
        return client.release_reader(reader_id, timeout=8)
    except (OSError, RuntimeError):
        receipt = read_json(directory / "release.json")
        reader = receipt.get("reader", {})
        if (
            receipt.get("released") is True
            and reader.get("readerId") == reader_id
            and reader.get("released") is True
            and reader.get("filesClosed") is True
        ):
            return {**receipt, "receiptSource": "broker-durable-receipt"}
        raise


def run(args):
    from PyQt5.QtWidgets import QApplication

    windows = os.name == "nt"
    if windows:
        assert os.environ.get("YTH_WINDOWS_QA_FREE") == "1"
        initial_input = input_tick()
        monitor = InputMonitor()
        assert args.player.name == "FoxicMP64.exe", "Windows QA is Classic-only"
    else:
        assert (
            sys.platform.startswith("linux")
            and os.environ.get("YTH_FORMAT_ISOLATED") == "1"
        )
        assert os.environ.get("YTH_PRIVATE_TEST_BUS") == "1"
    os.umask(0o077)
    root = args.work.resolve()
    installed = args.harvester.resolve(strict=True) if args.harvester else None
    app_root = installed.parent if installed else ROOT
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in (
        "data",
        "config",
        "cache",
        "locks",
        "temp",
        "final",
        "xdg-config",
        "xdg-data",
        "trace",
    ):
        (root / name).mkdir(mode=0o700)
    player = args.player.resolve(strict=True)
    protected = [
        ROOT / ".env",
        Path.home() / ".config/YTD/settings.json",
        ROOT / "FoxicMP/FoxicMPQt.ini",
        ROOT / "FoxicMP/foxicmp-qt",
    ]
    if windows:
        protected = [
            Path(r"C:\FoxBroxer\Prg\FoxicMP\FoxicMP64.ini"),
            Path(r"C:\FoxBroxer\Prg\FoxicMPq\FoxicMPQt.ini"),
            Path(os.environ["LOCALAPPDATA"]) / "YouTubeHarvester/settings.json",
            Path(os.environ["APPDATA"]) / "YouTubeHarvester/settings.json",
        ]
    baseline = {str(p): sha(p) if p.is_file() else None for p in protected}
    report = {
        "source": args.url,
        "platform": "windows-classic" if windows else "linux-qt",
        "player": str(player),
        "playerSha256": sha(player),
        "mode": args.mode,
        "bufferStarvationExercise": args.mode == "complete" and not args.skip_stall,
        "liveService": True,
        "installedHarvester": str(installed) if installed else None,
        "installedHarvesterSha256": sha(installed) if installed else None,
        "playerOverride": installed is None,
        "passed": False,
        "steps": [],
        "settingsBaseline": baseline,
    }

    def save():
        (root / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        )

    save()
    (root / "data/queue.txt").write_text(args.url + "\n")
    (root / "data/channels.txt").touch()
    (root / "config/settings.json").write_text(
        json.dumps(
            {
                "language": "ru",
                "temp_dir": str(root / "temp"),
                "download_dir": str(root / "final"),
                "download_engine": "python",
                "foxicmp_edition": "classic" if windows else "qt",
                "max_resolution": "480",
                "cleanup_temp": False,
                "clipboard_watch_enabled": False,
                "telegram_enabled": False,
                "startup_display_mode": "taskbar",
                "system_notifications_enabled": False,
                "quick_download_hotkey": "Ctrl+Alt+Shift+F24",
            }
        )
    )
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("YTD_") or key in {
            "PYTHONPATH",
            "QT_PLUGIN_PATH",
            "QT_QPA_PLATFORM_PLUGIN_PATH",
        }:
            env.pop(key, None)
    command = (
        (
            [str(installed), "--run-yt-dlp"]
            if installed
            else [sys.executable, str(ROOT.parent / "yt-dlp.pyz")]
        )
        if windows
        else [str(managed_yt_dlp_path())]
    ) + [
        "--ignore-config",
        "--no-update",
        "--proxy",
        args.proxy,
        "--limit-rate",
        args.rate,
        "--format-sort-force",
        "--format-sort",
        "res:360,vcodec:h264",
    ]
    env.update(
        YTD_DATA_DIR=str(root / "data"),
        YTD_CONFIG_DIR=str(root / "config"),
        YTD_CACHE_DIR=str(root / "cache"),
        YTD_LOCK_DIR=str(root / "locks"),
        YTD_SKIP_USAGE_RULES="1",
        YTD_SKIP_CHANNEL_METADATA="1",
        YTD_YT_DLP_COMMAND_JSON=json.dumps(command),
        YTD_FOXICMP_PLAYER=str(player),
        YTD_SOCKET_TIMEOUT="25",
        YTD_DOWNLOAD_RETRIES="1",
        YTD_FOXICMP_EDITION="qt",
        XDG_CONFIG_HOME=str(root / "xdg-config"),
        XDG_DATA_HOME=str(root / "xdg-data"),
    )
    if installed:
        env.pop("YTD_FOXICMP_PLAYER", None)
    if windows:
        internal = (
            Path(os.environ["LOCALAPPDATA"]) / "Programs/YouTube Harvester/_internal"
        )
        env.update(
            YTD_FOXICMP_EDITION="classic",
            YTD_FFMPEG_DIR=str(internal / "ffmpeg"),
            YTD_DENO_PATH=str(internal / "deno/deno.exe"),
        )
        archive = ROOT.parent / "yt-dlp.pyz"
        if archive.is_file() and not installed:
            env["PYTHONPATH"] = os.pathsep.join(
                [str(archive), str(ROOT.parent / "deps"), str(ROOT)]
            )
            report["ytDlpArchiveSha256"] = sha(archive)
    if "youtube.com" in args.url:
        env.update(YTD_SUBTITLE_SELECTIONS_JSON='["manual:en"]')
        if args.audio_format_id != "auto":
            env.update(
                YTD_AUDIO_FORMAT_ID=args.audio_format_id, YTD_AUDIO_FORMAT_KIND="audio"
            )
    if args.mode == "refuse-preview":
        fault = root / "refused-player.exe"
        if windows:
            fault.write_bytes(b"Invalid executable: private preview refusal fixture")
        env["YTD_FOXICMP_PLAYER"] = str(fault) if windows else "/bin/false"
        report["injectedPreviewFailure"] = {
            "executable": env["YTD_FOXICMP_PLAYER"],
            "exitCode": None if windows else 1,
            "windowsError": 193 if windows else None,
            "realPlayerProbe": False,
        }
    desktop = Desktop()
    app = QApplication([])
    trace = gui = backend = writer = native = None
    suspended = False
    client = None
    manifest = None
    phase = "startup"
    show_requested = False

    def startup_windows(pid):
        nonlocal show_requested
        if windows:
            desktop.reveal_owned_harvester(pid)
        if windows and not show_requested and desktop.native.player_windows(pid):
            request = root / "config/requests/show_main.request"
            request.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(
                request,
                {
                    "version": 1,
                    "action": "show-main",
                    "created_at": time.time(),
                    "pid": os.getpid(),
                },
            )
            show_requested = True
        return desktop.windows(pid, (700, 500))

    def wait(label, read, valid, timeout=90):
        end = time.monotonic() + timeout
        last = None
        while time.monotonic() < end:
            app.processEvents()
            try:
                last = read()
                (root / "last-observation.json").write_text(
                    json.dumps(
                        {"waiting": label, "value": last},
                        ensure_ascii=False,
                        default=str,
                    )
                )
                if valid(last):
                    return last
            except (FileNotFoundError, ConnectionRefusedError, BrokenPipeError):
                pass
            except ApiError as error:
                if error.code != "unknown_session":
                    raise
            time.sleep(0.2)
        raise TimeoutError(
            label + ": " + re.sub(r"https?://\S+", "[url]", str(last))[:1500]
        )

    def capture(handle, name):
        if windows:
            from PIL import Image

            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tests/capture_windows_preview.py"),
                    str(handle),
                    str(desktop.owner(handle)),
                    str(root / name),
                ],
                check=True,
                timeout=10,
            )
            with Image.open(root / name) as captured:
                colors = set(captured.convert("RGB").resize((100, 100)).getdata())
            assert len(colors) > 30, "Blank native capture"
            return len(colors)
        image = app.primaryScreen().grabWindow(handle)
        assert not image.isNull() and image.save(str(root / name))
        q = image.toImage()
        colors = {
            q.pixel(x, y)
            for x in range(20, q.width() - 20, 15)
            for y in range(40, q.height() - 30, 15)
        }
        assert len(colors) > 30, "Blank native capture"
        return len(colors)

    def mark(stage, value):
        if stage in {"playing-before-complete", "resumed-with-data", "writer-complete"}:
            verify_playback_metadata(
                value, meta, read_json(manifest.parent / "auxiliary.json")
            )
        report["steps"].append({"stage": stage, "api": value})
        save()

    def code(pid):
        if windows:
            return exit_code(pid)
        p = root / "trace" / ("process." + str(pid))
        m = (
            re.findall(
                r"\+\+\+ exited with (\d+) \+\+\+", p.read_text(errors="replace")
            )
            if p.exists()
            else []
        )
        return int(m[-1]) if m else None

    try:
        with (root / "harvester.log").open("wb") as log:
            launch = (
                [str(installed), "--start-window"]
                if windows and installed
                else [sys.executable, str(ROOT / "tray_launcher.py"), "--start-window"]
                if windows
                else [
                    "strace",
                    "-ff",
                    "-e",
                    "trace=process",
                    "-o",
                    str(root / "trace/process"),
                    "/bin/bash",
                    str(installed or ROOT / "start_tray.sh"),
                    "--start-window",
                ]
            )
            trace = subprocess.Popen(
                launch,
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        gui = wait(
            "Harvester PID",
            lambda: next(
                (
                    p["pid"]
                    for p in descendants(trace.pid)
                    if (
                        str(installed) in p["args"]
                        if windows and installed
                        else str(app_root / "tray_launcher.py") in p["args"]
                    )
                    and startup_windows(p["pid"])
                ),
                None,
            ),
            bool,
        )
        window = wait(
            "Harvester window", lambda: desktop.windows(gui, (700, 500)), bool
        )[0]
        desktop.command("windowsize", window, 900, 620)
        desktop.command("windowmove", window, 30, 30)
        time.sleep(1)
        desktop.click(window, 48, 72)
        if args.mode == "refuse-preview":
            phase = "preview-refusal"
            backend = wait(
                "backend PID",
                lambda: script_process(
                    descendants(trace.pid), app_root / "scripts/downloader.py"
                ),
                bool,
            )
            if windows:
                pin(backend)
            final = wait(
                "download despite refused preview",
                lambda: read_json(root / "data/status.json"),
                lambda s: s.get("last_run_completed_at", 0) > 0,
                timeout=600,
            )
            assert (
                final["last_run_new_count"] == 1 and final["last_run_failed_count"] == 0
            ), final
            assert not list((root / "temp").glob("foxicmp-sessions/*/reader.json"))
            movies = [
                p for p in (root / "final").rglob("*") if p.suffix in {".mp4", ".mkv"}
            ]
            assert len(movies) == 1
            report["finalMedia"] = {
                "path": str(movies[0]),
                "sha256": sha(movies[0]),
                "probe": json.loads(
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
                ),
            }
            report["backendExitCode"] = wait(
                "backend exit", lambda: code(backend), lambda c: c is not None
            )
            assert report["backendExitCode"] == 0
            capture(window, "harvester-refusal-completed.png")
            report.update(
                passed=True,
                noReaderCreated=True,
                downloadContinuedAfterPreviewRefusal=True,
            )
            raise ScenarioFinished
        phase = "live-extraction-and-download"
        state = wait(
            "live manifest",
            lambda: read_json(root / "data/status.json"),
            lambda s: bool(s.get("foxicmp_manifest")),
            timeout=150,
        )
        manifest = Path(state["foxicmp_manifest"])
        original = read_json(manifest)
        report["formatIds"] = [
            r["formatId"] for r in original.get("previewPlan", {}).get("resources", [])
        ]
        if "aqz-KE-bpKQ" in args.url:
            assert report["formatIds"] == ["134", "140"], report["formatIds"]
        meta = read_json(manifest.parent / "metadata.json")
        report["sourceMetadata"] = meta
        profile = manifest.parent / "player-profile"
        if not windows:
            profile.mkdir(mode=0o700, exist_ok=True)
            (profile / "FoxicMPQt.ini").write_text(
                "[integration]\nprompted=true\n[input]\nmpris=false\n[video]\noutput=software\n[audio]\nmute=false\nvolume=75\n"
            )
        client = ProgressiveClient(str(player), None if windows else str(profile))
        report["discoveryBytesBound"] = 65536
        wait(
            "preview ready",
            lambda: read_json(manifest.parent / "preview.json"),
            lambda s: s.get("ready") is True,
            timeout=150,
        )
        time.sleep(2)
        capture(window, "harvester-play.png")
        desktop.click(window, 158, 524)
        caps = wait(
            "native API",
            lambda: client.request({"version": 1, "action": "capabilities"}),
            lambda s: s.get("pid"),
        )
        native = int(caps["pid"])
        if windows:
            pin(native)
        report["playerPid"] = native
        sid = wait(
            "snapshot",
            lambda: read_json(manifest.parent / "snapshot.json"),
            lambda s: bool(s.get("sessionId")),
        )["sessionId"]
        status = lambda: client.command("status", sid)
        first = wait(
            "both decoders",
            status,
            lambda s: (
                s.get("state") == "playing"
                and s.get("positionSeconds", 0) > 1
                and all(
                    int(s.get("decoderIoBytes", {}).get(k, 0)) > 0
                    for k in ("video", "audio")
                )
            ),
        )
        assert not first.get("complete")
        document = read_json(manifest)
        assert any(t["state"] != "complete" for t in document["tracks"].values())
        report["sourcePrefixesAtStart"] = document["tracks"]
        mark("playing-before-complete", first)
        native_window = wait("native window", lambda: desktop.windows(native), bool)[0]
        report["nativeCaptureColors"] = capture(native_window, "qt-playing.png")
        if windows:
            outputs = audio_outputs()
            report["audioOutputs"] = outputs
            report["audioCaptureAttempts"] = []
            for attempt in range(6):
                for output in outputs:
                    before_audio = status()
                    rms = audio_capture(root / "audio.s16le", output["id"])
                    report["audioCaptureAttempts"].append(
                        {
                            "attempt": attempt,
                            "device": output,
                            "rms": rms,
                            "positionBefore": before_audio.get("positionSeconds"),
                            "stateBefore": before_audio.get("state"),
                            "controls": before_audio.get("controls"),
                        }
                    )
                    save()
                    if rms > 1:
                        report["audioCaptureDevice"] = output
                        break
                if rms > 1:
                    break
                time.sleep(1)
        else:
            with (root / "audio.s16le").open("wb") as out:
                audio = subprocess.Popen(
                    [
                        "parec",
                        "--device=" + os.environ["PULSE_SINK"] + ".monitor",
                        "--format=s16le",
                        "--rate=48000",
                        "--channels=2",
                    ],
                    stdout=out,
                    stderr=subprocess.DEVNULL,
                )
                time.sleep(1)
                audio.terminate()
                audio.wait(5)
        values = array.array("h", (root / "audio.s16le").read_bytes())
        report["audioRms"] = math.sqrt(sum(v * v for v in values) / max(1, len(values)))
        assert len(values) > 10000 and report["audioRms"] > 1
        if windows:
            report["inputTicks"] = {
                "beforeStartup": initial_input,
                "playbackStart": input_tick(),
            }
        tree = descendants(trace.pid)
        backend = script_process(tree, app_root / "scripts/downloader.py")
        if windows:
            pin(backend)
        writer = script_process(tree, app_root / "scripts/progressive_download.py")
        report["processes"] = tree
        if args.mode != "cancel" and not args.skip_stall:
            phase = "buffering"
            if windows:
                pause(writer, True)
            else:
                os.kill(writer, signal.SIGSTOP)
            suspended = True
            blocked = wait(
                "buffer exhaustion",
                status,
                lambda s: s.get("state") == "buffering",
                timeout=120,
            )
            time.sleep(1)
            still = status()
            assert (
                still.get("state") == "buffering"
                and abs(still["positionSeconds"] - blocked["positionSeconds"]) < 0.3
            )
            mark("waiting-without-data", still)
            if windows:
                pause(writer, False)
            else:
                os.kill(writer, signal.SIGCONT)
            suspended = False
            resumed = wait(
                "resume",
                status,
                lambda s: (
                    s.get("state") == "playing"
                    and s.get("positionSeconds", 0) > blocked["positionSeconds"] + 2
                ),
            )
            mark("resumed-with-data", resumed)
        phase = args.mode
        if args.mode == "cancel":
            desktop.click(window, 48, 72)
            receipt = wait(
                "filesClosed after cancel",
                lambda: read_json(manifest.parent / "release.json"),
                lambda s: (
                    s.get("released") is True
                    and s.get("reader", {}).get("filesClosed") is True
                ),
            )
            mark("cancel-filesClosed", receipt)
            if windows:
                report["inputTicks"]["readerReleased"] = input_tick()
            assert all(
                (manifest.parent / t["path"]).is_file()
                for t in document["tracks"].values()
            )
            report["retainedUntilFilesClosed"] = True
        else:
            final = wait(
                "live download complete",
                lambda: read_json(root / "data/status.json"),
                lambda s: s.get("last_run_completed_at", 0) > 0,
                timeout=600,
            )
            assert (
                final["last_run_new_count"] == 1 and final["last_run_failed_count"] == 0
            ), final
            complete = wait(
                "player complete",
                status,
                lambda s: s.get("complete") is True,
                timeout=30,
            )
            mark("writer-complete", complete)
            reader = read_json(manifest.parent / "reader.json")["readerId"]
            release = release_reader_verified(client, reader, manifest.parent)
            assert (
                release.get("released") is True
                and release.get("reader", {}).get("filesClosed") is True
            )
            mark("explicit-release-after-complete", release)
            receipt = wait(
                "filesClosed after complete",
                lambda: read_json(manifest.parent / "release.json"),
                lambda s: (
                    s.get("released") is True
                    and s.get("reader", {}).get("filesClosed") is True
                ),
            )
            mark("complete-filesClosed", receipt)
            if windows:
                report["inputTicks"]["readerReleased"] = input_tick()
            desktop.close(native_window)
            movies = [
                p for p in (root / "final").rglob("*") if p.suffix in {".mp4", ".mkv"}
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
            report["finalMedia"] = {
                "path": str(movies[0]),
                "sha256": sha(movies[0]),
                "probe": details,
            }
            assert len(details.get("chapters", [])) >= len(meta.get("chapters", []))
            aux = read_json(manifest.parent / "auxiliary.json")
            if aux.get("cover"):
                assert any(
                    s.get("disposition", {}).get("attached_pic")
                    or s.get("codec_type") == "attachment"
                    for s in details["streams"]
                ), "Missing final cover"
            if aux.get("tracks"):
                assert any(
                    s.get("codec_type") == "subtitle" for s in details["streams"]
                ), "Missing final subtitles"
        report["backendExitCode"] = wait(
            "backend exit", lambda: code(backend), lambda c: c is not None
        )
        if args.mode == "complete":
            assert report["backendExitCode"] == 0
        if desktop.windows(native):
            desktop.close(desktop.windows(native)[0])
        report["playerExitCode"] = wait(
            "native exit", lambda: code(native), lambda c: c is not None
        )
        assert report["playerExitCode"] == 0
        report["passed"] = True
    except ScenarioFinished:
        pass
    except Exception as error:  # noqa: BLE001 - Persist diagnostics before owned-process cleanup.
        report.update(
            phase=phase,
            errorType=type(error).__name__,
            error=re.sub(r"https?://\S+", "[url]", str(error))[:1800],
            traceback=re.sub(r"https?://\S+", "[url]", traceback.format_exc()),
        )
        if windows:
            report["windowDiagnostics"] = desktop.last_windows
    finally:
        save()
        if suspended and writer:
            try:
                if windows:
                    pause(writer, False)
                else:
                    os.kill(writer, signal.SIGCONT)
            except ProcessLookupError:
                pass
        (root / "data/stop_requested").touch()
        if client and manifest and native in processes():
            try:
                reader = read_json(manifest.parent / "reader.json")["readerId"]
                report["cleanupReceipt"] = client.release_reader(reader, timeout=8)
            except (OSError, RuntimeError, KeyError, FileNotFoundError):
                pass
            for handle in desktop.windows(native):
                desktop.close(handle)
        if trace:
            owned = descendants(trace.pid)
            if gui in processes():
                for handle in desktop.windows(gui):
                    desktop.close(handle)
            try:
                trace.wait(10)
            except subprocess.TimeoutExpired:
                for child in owned:
                    if child["pid"] != trace.pid and child["pid"] in processes():
                        try:
                            os.kill(child["pid"], signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                try:
                    trace.wait(10)
                except subprocess.TimeoutExpired:
                    trace.terminate()
                    trace.wait(5)
            report["harvesterWrapperExitCode"] = trace.returncode
        report["settingsUnchanged"] = all(
            (sha(p) if Path(p).is_file() else None) == h for p, h in baseline.items()
        )
        report["functionalPassed"] = bool(report.get("passed"))
        if windows:
            ticks = report.get("inputTicks", {})
            ticks["afterCleanup"] = input_tick()
            report["inputEventCounts"] = monitor.stop()
            report["inputGuardScope"] = (
                "Keys/buttons/wheels throughout the run; cursor motion counted separately; no keys or coordinates retained"
            )
            report["externalInputUnchanged"] = (
                report["inputEventCounts"]["physical"] == 0
                and report["inputEventCounts"]["injected"] == 0
                and report["inputEventCounts"]["monitorStopped"]
                and not report["inputEventCounts"]["error"]
            )
            if not report["externalInputUnchanged"]:
                report["passed"] = False
        if not report["settingsUnchanged"]:
            report["passed"] = False
        if not report.get("formatIds"):
            for log in (root / "data").glob("download*.log"):
                found = re.search(
                    r"Downloading \d+ format\(s\): ([A-Za-z0-9._+\-]+)",
                    log.read_text(encoding="utf-8", errors="replace"),
                )
                if found:
                    report["formatIds"] = found[1].split("+")
                    break
        report["driverExitCode"] = 0 if report["passed"] else 1
        save()
        if args.archive:
            shutil.copytree(root, args.archive)
    print(
        json.dumps(
            {
                k: report.get(k)
                for k in (
                    "source",
                    "formatIds",
                    "platform",
                    "mode",
                    "passed",
                    "phase",
                    "error",
                    "backendExitCode",
                    "playerExitCode",
                    "settingsUnchanged",
                )
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", required=True)
    p.add_argument("--player", type=Path, required=True)
    p.add_argument(
        "--harvester",
        type=Path,
        help="Run the installed executable/launcher without a player override",
    )
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--archive", type=Path)
    p.add_argument("--proxy", default="socks5://127.0.0.1:10808")
    p.add_argument("--audio-format-id", default="140")
    p.add_argument("--rate", default="128K")
    p.add_argument(
        "--skip-stall",
        action="store_true",
        help="Metadata-only extra case; do not repeat buffer starvation",
    )
    p.add_argument(
        "--mode", choices=("complete", "cancel", "refuse-preview"), default="complete"
    )
    raise SystemExit(run(p.parse_args()))
