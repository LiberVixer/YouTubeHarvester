"""Manual real-YouTube acceptance using freshly extracted, unmodified private metadata."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import signal
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from yth_updater import managed_yt_dlp_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-info", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--proxy", default="socks5://127.0.0.1:10808")
    parser.add_argument("--watch-seconds", type=int, default=12)
    parser.add_argument("--player-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    sys.path.insert(0, str(managed_yt_dlp_path()))
    import yt_dlp
    from yt_dlp.version import __version__
    from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
    from scripts.foxicmp_preview import preview_status, request_playback, bundled_player
    from scripts.progressive_session import read_json
    from scripts.progressive_download import make_downloader_class

    info = read_json_unbounded(args.source_info)
    if info.get("extractor_key") != "Youtube" or not info.get("chapters"):
        raise ValueError("Fresh YouTube metadata with original chapters is required")
    language = "en"
    automatic = language not in (info.get("subtitles") or {})
    if automatic and language not in (info.get("automatic_captions") or {}):
        raise ValueError("Source has no English subtitles")
    root = args.work.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    stop_file = root / "stop_requested"
    os.environ.update(YTD_TEMP_DIR=str(root), YTD_APP_DIR=str(args.player_dir.resolve()), YTD_STOP_FILE=str(stop_file), QT_QPA_PLATFORM="offscreen")

    class Quiet:
        def debug(self, message):
            pass

        def warning(self, message):
            print("WARNING", re.sub(r"https?://\S+", "[url]", message)[:600], flush=True)

        def error(self, message):
            print("ERROR", re.sub(r"https?://\S+", "[url]", message)[:600], flush=True)

    format_ids = [str(f["format_id"]) for f in info.get("requested_formats", [])]
    if len(format_ids) != 2:
        raise ValueError("Source must contain one original video/audio pair")
    argv = ["--ignore-config", "--no-playlist", "-f", "+".join(format_ids), "--proxy", args.proxy,
            "--write-auto-subs" if automatic else "--write-subs", "--sub-langs", language, "--sub-format", "vtt/best",
            "--write-thumbnail", "--embed-thumbnail", "--convert-thumbnails", "jpg", "--embed-subs",
            "--embed-metadata", "--embed-chapters", "--socket-timeout", "20", "--retries", "1",
            "--limit-rate", "256K", "--download-archive", str(root / "test-archive.txt"),
            "-o", str(root / "finished.%(ext)s")]
    params = yt_dlp.parse_options(argv)[3]
    params.update(logger=Quiet(), quiet=True, no_warnings=True, ignoreerrors=False)
    errors, adapters = [], []
    intentional_stop = threading.Event()

    def download():
        try:
            with make_downloader_class(yt_dlp, schema2=True)(params) as ydl:
                adapters.append(ydl)
                ydl.process_ie_result(info, download=True)
        except Exception as error:
            if not intentional_stop.is_set():
                errors.append(error)

    worker = threading.Thread(target=download, daemon=True)
    client, player_pid, manifest = None, None, None
    report = {"source": "https://www.youtube.com/watch?v=" + info["id"], "title": info["title"],
              "ytDlpVersion": __version__, "originalChapterCount": len(info["chapters"]),
              "subtitleLanguage": language, "automaticSubtitles": automatic, "passed": False}

    def wait(label, read, predicate, timeout=45):
        deadline, last = time.monotonic() + timeout, None
        while time.monotonic() < deadline:
            if errors:
                raise errors[0]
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
        raise TimeoutError(label + ": " + repr(last)[:800])

    def find_ready():
        for path in (root / "foxicmp-sessions").glob("*/session.json"):
            current = preview_status(path, root)
            if current.get("state") in {"unsupported", "unavailable"}:
                raise RuntimeError("Real YouTube preview unavailable: " + str(current.get("error") or current["state"]))
            if current.get("ready"):
                return path
        return None

    worker.start()
    try:
        manifest = wait("Preview readiness", find_ready, bool, timeout=120)
        directory = manifest.parent
        profile = directory / "player-profile"
        profile.mkdir(mode=0o700)
        (profile / "FoxicMPQt.ini").write_text("[integration]\nprompted=true\n[audio]\nmute=true\n[video]\noutput=software\n")
        client = ProgressiveClient(str(bundled_player()), profile=str(profile))
        request_playback(manifest, root)
        caps = wait("Player startup", lambda: client.request({"version": 1, "action": "capabilities"}), lambda s: s.get("pid"))
        player_pid = int(caps["pid"])
        session_id = read_json(manifest)["sessionId"]
        status = lambda: client.command("status", session_id)
        first = wait("Playback with real subtitles", status, lambda s: s.get("state") == "playing"
                     and s.get("positionSeconds", 0) >= 3
                     and all(int(s.get("decoderIoBytes", {}).get(k, 0)) > 0 for k in ("video", "audio"))
                     and any(t.get("loaded") and t.get("default") for t in s.get("subtitleTracks", [])))
        writer = read_json(manifest)
        incomplete = all((directory / t["path"]).stat().st_size < t["expectedTotalBytes"] for t in writer["tracks"].values())
        if not incomplete or first.get("complete"):
            raise AssertionError("Playback did not start while both original streams were incomplete")
        applied = first["appliedMetadata"]["chapters"]
        if len(applied) != len(info["chapters"]):
            raise AssertionError("Original chapter count was not applied")
        auxiliary = read_json(directory / "auxiliary.json")
        cover = next(r for r in auxiliary["resources"] if r["id"] == "cover")
        if not (directory / cover["name"]).is_file():
            raise AssertionError("Original cover was not retained")
        loaded_subtitle = next(t for t in first["subtitleTracks"] if t.get("loaded") and t.get("default"))
        subtitle_track = next(t for t in auxiliary["tracks"] if t["id"] == loaded_subtitle["id"])
        subtitle_resource = next(r for r in auxiliary["resources"] if r["id"] == subtitle_track["source"]["resourceId"])
        original_srt = (directory / subtitle_resource["name"]).read_text(encoding="utf-8-sig")
        cached_srt = Path(loaded_subtitle["path"]).read_text(encoding="utf-8-sig")
        visible_lines = lambda text: [line for line in text.splitlines() if line.strip()]
        if visible_lines(original_srt) != visible_lines(cached_srt):
            raise AssertionError("Subtitle text, indices or timing lines changed in the player cache")
        cue_count = len(re.findall(r"^\d\d:\d\d:\d\d,\d\d\d --> ", cached_srt, re.M))
        print("REAL_YOUTUBE_PLAYING", json.dumps({"title": info["title"], "chapters": len(applied),
              "position": first["positionSeconds"], "bothTracksIncomplete": True}), flush=True)
        continued = wait("Continuous real playback", status, lambda s: s.get("state") == "playing"
                         and s.get("positionSeconds", 0) >= first["positionSeconds"] + args.watch_seconds, timeout=60)
        report.update(startedWithBothTracksIncomplete=True, appliedChapterCount=len(applied),
                      subtitleCueCount=cue_count, subtitleTextAndTimingsPreserved=True,
                      firstChapters=applied[:3], startPosition=first["positionSeconds"],
                      continuedPosition=continued["positionSeconds"], decoderIoBytes=continued.get("decoderIoBytes"),
                      subtitles=[{k: t.get(k) for k in ("id", "language", "loaded", "default", "errorCode")}
                                 for t in continued["subtitleTracks"]],
                      originalCoverRetained=True, progressivePlayerCoverSupported=False,
                      fullVideoDownloaded=False, completionArchiveUntouched=not (root / "test-archive.txt").exists())
        intentional_stop.set()
        stop_file.touch()
        for ydl in adapters:
            if getattr(ydl, "_cancel", None):
                ydl._cancel.set()
        worker.join(timeout=45)
        if worker.is_alive():
            raise TimeoutError("Real download did not stop")
        receipt = wait("Explicit file release", lambda: read_json(directory / "release.json"), lambda s: s.get("released") is True)
        report.update(passed=True, explicitReaderRelease=receipt["released"], intentionalCancellation=True)
    except Exception as error:
        report.update(errorType=type(error).__name__, error=re.sub(r"https?://\S+", "[url]", str(error))[:900])
    finally:
        intentional_stop.set()
        stop_file.touch()
        for ydl in adapters:
            if getattr(ydl, "_cancel", None):
                ydl._cancel.set()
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
        for ydl in adapters:
            provider = getattr(ydl, "_provider", None)
            if provider:
                try:
                    provider.wait(timeout=5)
                except Exception:
                    provider.terminate()
                    provider.wait(timeout=5)
        (root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("REPORT", root / "report.json", flush=True)
        print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def read_json_unbounded(path):
    # Extractor metadata contains signed CDN URLs; keep it private and never print it.
    if path.stat().st_mode & 0o077:
        raise ValueError("Source metadata must be private")
    return json.loads(path.read_text())


if __name__ == "__main__":
    raise SystemExit(main())
