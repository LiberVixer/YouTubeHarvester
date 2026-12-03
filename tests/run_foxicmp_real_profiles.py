"""Opt-in actual service/CDN download and isolated installed-player acceptance."""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def safe_error(value):
    return re.sub(r"https?://\S+", "[url]", str(value))[:1200]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--formats", required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--proxy", default="socks5://127.0.0.1:10808")
    parser.add_argument("--watch-seconds", type=int, default=12)
    parser.add_argument("--subtitles", action="store_true")
    args = parser.parse_args()
    from yth_updater import managed_yt_dlp_path
    sys.path.insert(0, str(managed_yt_dlp_path()))
    import yt_dlp
    from yt_dlp.version import __version__

    from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
    from scripts.foxicmp_preview import bundled_player, preview_status, request_playback
    from scripts.foxicmp_profiles import player_capabilities, select_profile
    from scripts.progressive_download import make_downloader_class
    from scripts.progressive_session import read_json

    root = args.work.resolve()
    root.mkdir(parents=True, mode=0o700, exist_ok=False)
    stop = root / "stop_requested"
    os.environ.update(YTD_TEMP_DIR=str(root), YTD_CACHE_DIR=str(root / "cache"), YTD_APP_DIR=str(ROOT),
                      YTD_STOP_FILE=str(stop), QT_QPA_PLATFORM="offscreen")
    report = {"source": args.url, "formatSelector": args.formats, "passed": False,
              "ytDlpVersion": __version__, "scope": "actual-service-CDN-and-installed-Linux-player"}

    class Quiet:
        def debug(self, message):
            pass
        def warning(self, message):
            print("WARNING", safe_error(message), flush=True)
        def error(self, message):
            print("ERROR", safe_error(message), flush=True)

    options = ["--ignore-config", "--no-playlist", "--no-update", "--proxy", args.proxy,
               "-f", args.formats, "--socket-timeout", "20", "--retries", "1",
               "--limit-rate", "256K", "--write-thumbnail", "--convert-thumbnails", "jpg",
               "--embed-metadata", "--embed-chapters", "--download-archive", str(root / "test-archive.txt"),
               "-o", str(root / "finished.%(ext)s")]
    if args.subtitles:
        options += ["--write-subs", "--write-auto-subs", "--sub-langs", "en", "--sub-format", "vtt/best", "--embed-subs"]
    params = yt_dlp.parse_options(options)[3]
    params.update(logger=Quiet(), quiet=True, no_warnings=True, ignoreerrors=False)
    worker = None
    client = manifest = player_pid = None
    adapters, failures = [], []
    stopping = threading.Event()

    def wait(label, read, predicate, timeout=100):
        deadline, last = time.monotonic() + timeout, None
        while time.monotonic() < deadline:
            if failures:
                raise failures[0]
            try:
                last = read()
                if predicate(last):
                    return last
            except (FileNotFoundError, ConnectionRefusedError):
                pass
            except ApiError as error:
                if error.code != "unknown_session":
                    raise
            time.sleep(.25)
        raise TimeoutError(label + ": " + safe_error(last))

    try:
        with yt_dlp.YoutubeDL(params) as extractor:
            info = extractor.extract_info(args.url, download=False)
        plan = select_profile(info, params, player_capabilities(bundled_player()))
        if plan is None:
            raise RuntimeError("Selected original formats have no advertised scalar playback profile")
        # Signed URLs are deliberately kept only in a private, non-exported file.
        with os.fdopen(os.open(root / "source-info.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            json.dump(info, out)
        selected = info.get("requested_formats") or [info]
        report.update(title=info.get("title"), selectedProfile=plan["profile"], muxed=plan["muxed"],
                      selectedFormats=[{k: f.get(k) for k in ("format_id", "vcodec", "acodec", "ext", "protocol", "height")}
                                       for f in selected], originalChapterCount=len(info.get("chapters") or []))

        def download():
            try:
                with make_downloader_class(yt_dlp, schema2=True)(params) as ydl:
                    adapters.append(ydl)
                    ydl.process_ie_result(info, download=True)
            except Exception as error:  # noqa: BLE001 - Forward any worker failure to the acceptance report.
                if not stopping.is_set():
                    failures.append(error)
        worker = threading.Thread(target=download, daemon=True)
        worker.start()
        def find_ready():
            for path in (root / "foxicmp-sessions").glob("*/session.json"):
                state = preview_status(path, root)
                if state.get("state") in {"unsupported", "unavailable"}:
                    raise RuntimeError("Preview unavailable: " + str(state.get("error")))
                if state.get("ready"):
                    return path
            return None
        manifest = wait("Preview readiness", find_ready, bool, timeout=160)
        directory = manifest.parent
        profile = directory / "player-profile"
        profile.mkdir(mode=0o700)
        (profile / "FoxicMPQt.ini").write_text("[integration]\nprompted=true\n[audio]\nmute=true\n[video]\noutput=software\n")
        client = ProgressiveClient(str(bundled_player()), profile=str(profile))
        snapshot = read_json(directory / "snapshot.json")
        client.ensure_running()
        capabilities = wait("Player startup", lambda: client.request({"version": 1, "action": "capabilities"}), lambda s: s.get("pid"))
        player_pid = int(capabilities["pid"])
        probe = client.probe(snapshot, str(directory))
        report["nativeProbe"] = {k: probe.get(k) for k in ("supported", "mode", "reasonCode", "reason")}
        if probe.get("supported") is not True:
            raise RuntimeError("Native probe rejected this source: " + str(probe.get("reason")))
        request_playback(manifest, root)
        sid = read_json(manifest)["sessionId"]
        status = lambda: client.command("status", sid)
        first = wait("Actual audio/video playback", status, lambda s: s.get("state") == "playing"
                     and s.get("positionSeconds", 0) >= 3
                     and all(int(s.get("decoderIoBytes", {}).get(k, 0)) > 0 for k in ("video", "audio")))
        writer = read_json(manifest)
        incomplete = all((directory / t["path"]).stat().st_size < t["expectedTotalBytes"] for t in writer["tracks"].values())
        if not incomplete or first.get("complete"):
            raise AssertionError("Every original physical source must still be incomplete at playback start")
        continued = wait("Progress before download completion", status, lambda s: s.get("state") == "playing"
                         and s.get("positionSeconds", 0) >= first["positionSeconds"] + args.watch_seconds)
        chapters = continued.get("appliedMetadata", {}).get("chapters", [])
        if len(chapters) != len(info.get("chapters") or []):
            raise AssertionError("Chapter count changed")
        report.update(physicalResourceCount=len(writer["tracks"]), logicalMediaTrackCount=2,
                      actualContainerHints=sorted({t["containerHint"] for t in snapshot["tracks"] if t["kind"] != "subtitle"}),
                      allSourcesIncompleteAtStart=True, startPosition=first["positionSeconds"],
                      continuedPosition=continued["positionSeconds"], decoderIoBytes=continued.get("decoderIoBytes"),
                      appliedChapterCount=len(chapters), subtitleTracks=continued.get("subtitleTracks", []),
                      completionArchiveUntouched=not (root / "test-archive.txt").exists(), fullVideoDownloaded=False)
        media_tracks = [t for t in snapshot["tracks"] if t["kind"] in {"video", "audio"}]
        hints = [t["containerHint"] for t in media_tracks]
        prefix = "growing-muxed-" + hints[0].removesuffix("-muxed") if plan["muxed"] else "separate-" + "-".join(dict.fromkeys(hints))
        report["actualProfile"] = prefix + "-" + "-".join(t["codecHint"] for t in media_tracks)
        # Status subtitle cache paths are private machine data, not portable evidence.
        report["subtitleTracks"] = [{k: t.get(k) for k in ("id", "language", "loaded", "default", "errorCode")}
                                    for t in report["subtitleTracks"]]
        stopping.set()
        stop.touch()
        for adapter in adapters:
            adapter._cancel.set()
        worker.join(timeout=45)
        if worker.is_alive():
            raise TimeoutError("Download did not stop")
        receipt = wait("Reader file release", lambda: read_json(directory / "release.json"), lambda s: s.get("released") is True)
        report.update(passed=True, explicitReaderRelease=receipt["released"], intentionalCancellation=True)
    except Exception as error:  # noqa: BLE001 - Keep diagnostics and cleanup even on unexpected acceptance failures.
        report.update(errorType=type(error).__name__, error=safe_error(error))
    finally:
        stopping.set()
        stop.touch()
        for adapter in adapters:
            if getattr(adapter, "_cancel", None):
                adapter._cancel.set()
        if worker:
            worker.join(timeout=45)
        if client and manifest:
            try:
                client.release(read_json(manifest)["sessionId"])
            except (OSError, RuntimeError):
                pass
        if player_pid:
            try:
                os.kill(player_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for adapter in adapters:
            provider = getattr(adapter, "_provider", None)
            if provider:
                try:
                    provider.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    provider.terminate()
                    provider.wait(timeout=5)
        (root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
