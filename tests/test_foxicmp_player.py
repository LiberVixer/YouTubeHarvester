"""Opt-in real player acceptance; uses generated media and an isolated muted profile."""
import os
import http.server
import json
import signal
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
from scripts.foxicmp_preview import PreviewBroker, WriterSession, bundled_player, request_playback, save_metadata, save_auxiliary, preview_status
from scripts.progressive_session import read_json


def fragment_ends(data):
    at, result = 0, []
    while at + 8 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        if size == 1:
            size = struct.unpack_from(">Q", data, at + 8)[0]
        if size < 8 or at + size > len(data):
            raise ValueError("Invalid generated MP4")
        at += size
        if kind == b"mdat":
            result.append(at)
    return result


@unittest.skipUnless(os.environ.get("YTD_FOXICMP_ACCEPTANCE") and shutil.which("ffmpeg"), "Opt-in FoxicMP acceptance")
class RealPlayerTests(unittest.TestCase):
    def test_real_download_sidecars_playback_and_final_file(self):
        self.exercise_real_download()

    def test_real_av1_download_from_shared_folder(self):
        self.exercise_real_download(av1=True, shared_cache=True)

    def test_reopen_player_twice_during_download(self):
        self.exercise_real_download(av1=True, shared_cache=True, reopen_cycles=2)

    def exercise_real_download(self, av1=False, shared_cache=False, reopen_cycles=0):
        import yt_dlp
        from scripts.progressive_download import make_downloader_class
        with tempfile.TemporaryDirectory(prefix="hv-http-") as temporary:
            root = Path(temporary)
            for kind, source, codec in (("video", "testsrc2=s=320x180:r=25:d=24", "libx264"),
                                         ("audio", "sine=frequency=880:sample_rate=48000:duration=24", "aac")):
                args = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source]
                if kind == "video":
                    args += (["-c:v", "libaom-av1", "-usage", "realtime", "-cpu-used", "8", "-lag-in-frames", "0", "-row-mt", "1", "-threads", "2", "-g", "25"]
                             if av1 else ["-c:v", codec, "-preset", "ultrafast", "-profile:v", "baseline", "-g", "25", "-bf", "0"])
                else:
                    args += ["-c:a", codec, "-ac", "2"]
                movflags = "+frag_keyframe+delay_moov+default_base_moof" if av1 else "+frag_keyframe+empty_moov+default_base_moof"
                subprocess.run([*args, "-movflags", movflags, "-frag_duration", "1000000",
                                str(root / (kind + ".mp4"))], check=True, timeout=30)
            payloads = {"/video.mp4": (root / "video.mp4").read_bytes(), "/audio.m4a": (root / "audio.mp4").read_bytes(),
                        "/subtitles.vtt": b"WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nHarvester real download\n",
                        "/cover.png": (Path(__file__).resolve().parents[1] / "assets" / "video-placeholder.png").read_bytes()}
            prefixes = {name: fragment_ends(payloads[name])[13] for name in ("/video.mp4", "/audio.m4a")}
            allow_tail = threading.Event()
            requests, failures, adapters = [], [], []
            class Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    requests.append(self.path)
                    data = payloads[self.path]
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    try:
                        prefix = prefixes.get(self.path, len(data))
                        self.wfile.write(data[:prefix]); self.wfile.flush()
                        if self.path in prefixes:
                            allow_tail.wait(60)
                            self.wfile.write(data[prefix:]); self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                def log_message(self, *args):
                    pass
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:" + str(server.server_port)
            _, _, _, params = yt_dlp.parse_options(["--ignore-config", "-f", "137+140", "--write-thumbnail", "--embed-thumbnail",
                "--convert-thumbnails", "jpg", "--write-subs", "--sub-langs", "en", "--sub-format", "vtt",
                "--embed-subs", "--embed-metadata", "--embed-chapters", "--socket-timeout", "45",
                "--download-archive", str(root / "archive.txt"), "-o", str(root / "finished.%(ext)s")])
            info = {"id": "real-download-test", "title": "Harvester end-to-end", "duration": 24,
                    "extractor": "test", "extractor_key": "Test", "webpage_url": base + "/watch",
                    "chapters": [{"start_time": 0, "end_time": 12, "title": "First"},
                                 {"start_time": 12, "end_time": 24, "title": "Second"}],
                    "subtitles": {"en": [{"url": base + "/subtitles.vtt", "ext": "vtt"}]},
                    "thumbnails": [{"id": "0", "url": base + "/cover.png"}],
                    "formats": [{"format_id": "137", "url": base + "/video.mp4", "protocol": "http", "ext": "mp4",
                                 "vcodec": "av01.0.00M.08" if av1 else "avc1.64001e", "acodec": "none", "height": 180},
                                {"format_id": "140", "url": base + "/audio.m4a", "protocol": "http", "ext": "m4a",
                                 "vcodec": "none", "acodec": "mp4a.40.2"}]}
            def download():
                try:
                    with make_downloader_class(yt_dlp, schema2=True)(params) as ydl:
                        adapters.append(ydl)
                        ydl.process_ie_result(info, download=True)
                except BaseException as error:
                    failures.append(error)
            from unittest.mock import patch
            if shared_cache:
                (root / "foxicmp-sessions").mkdir(mode=0o777)
                (root / "foxicmp-sessions").chmod(0o777)
            with patch.dict(os.environ, {"YTD_TEMP_DIR": str(root), "YTD_CACHE_DIR": str(root / "local-cache"), "QT_QPA_PLATFORM": "offscreen"}):
                from scripts.foxicmp_preview import private_session_root
                sessions = private_session_root(root)
                if shared_cache:
                    self.assertEqual(sessions, root / "local-cache" / "foxicmp-sessions")
                worker = threading.Thread(target=download, daemon=True)
                worker.start()
                client, player_pid, manifest = None, None, None
                def wait(label, read, predicate, timeout=25):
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
                            last = {"waiting": "session-start"}
                        time.sleep(.2)
                    self.fail(label + ": " + str(last))
                try:
                    def find_ready():
                        for path in sessions.glob("*/session.json"):
                            if preview_status(path, root).get("ready"):
                                return path
                        return None
                    manifest = wait("Preview ready during real HTTP download", find_ready, bool)
                    directory = manifest.parent
                    profile = directory / "player-profile"
                    profile.mkdir(mode=0o700)
                    (profile / "FoxicMPQt.ini").write_text("[integration]\nprompted=true\n[audio]\nmute=true\n[video]\noutput=software\n")
                    client = ProgressiveClient(str(bundled_player()), profile=str(profile))
                    request_playback(manifest, root)
                    caps = wait("Player startup", lambda: client.request({"version": 1, "action": "capabilities"}), lambda s: s.get("pid"))
                    player_pid = int(caps["pid"])
                    sid = read_json(manifest)["sessionId"]
                    status = lambda: client.command("status", sid)
                    playing = wait("Playing incomplete streams with subtitles", status, lambda s: s.get("state") == "playing"
                        and s.get("positionSeconds", 0) >= 1
                        and all(int(s.get("decoderIoBytes", {}).get(k, 0)) > 0 for k in ("video", "audio"))
                        and any(t.get("loaded") and t.get("default") for t in s.get("subtitleTracks", [])))
                    self.assertFalse(playing.get("complete"))
                    self.assertEqual(playing["appliedMetadata"]["chapters"][1]["title"], "Second")
                    auxiliary = read_json(directory / "auxiliary.json")
                    self.assertEqual(auxiliary["cover"], "cover")
                    cover = next(r for r in auxiliary["resources"] if r["id"] == "cover")
                    self.assertTrue((directory / cover["name"]).is_file())
                    writer = read_json(manifest)
                    snapshot = read_json(directory / "snapshot.json")
                    self.assertEqual(snapshot["tracks"][0]["codecHint"], "av1" if av1 else "h264")
                    for kind, name in (("video", "/video.mp4"), ("audio", "/audio.m4a")):
                        self.assertLess((directory / writer["tracks"][kind]["path"]).stat().st_size, len(payloads[name]))
                    reopened = []
                    for _ in range(reopen_cycles):
                        old_pid = player_pid
                        old_reader = read_json(directory / "reader.json")["readerId"]
                        os.kill(old_pid, signal.SIGTERM)
                        wait("Play available after player process exits", lambda: preview_status(manifest, root),
                             lambda s: s.get("ready") is True)
                        self.assertFalse((directory / "release.json").exists())
                        request_playback(manifest, root)
                        caps = wait("Player restart on explicit click", lambda: client.request({"version": 1, "action": "capabilities"}),
                                    lambda s: s.get("pid") and int(s["pid"]) != old_pid)
                        player_pid = int(caps["pid"])
                        playing = wait("Resumed preview after player restart", status, lambda s: s.get("state") == "playing"
                            and s.get("positionSeconds", 0) >= 1
                            and any(t.get("loaded") and t.get("default") for t in s.get("subtitleTracks", [])))
                        self.assertEqual(len(playing["appliedMetadata"]["chapters"]), 2)
                        new_reader = read_json(directory / "reader.json")["readerId"]
                        self.assertNotEqual(new_reader, old_reader)
                        self.assertFalse((directory / "release.json").exists())
                        reopened.append({"newPlayerProcess": True, "newReader": True, "subtitlesLoaded": True, "chapterCount": 2})
                    paused = wait("Buffer exhaustion", status, lambda s: s.get("state") == "buffering")
                    allow_tail.set()
                    resumed = wait("Resume after actual HTTP data arrival", status, lambda s: s.get("state") == "playing"
                         and s.get("positionSeconds", 0) > paused.get("positionSeconds", 0) + .2)
                    worker.join(timeout=20)
                    self.assertFalse(worker.is_alive())
                    self.assertFalse(failures, failures)
                    wait("Natural EOF and reader release", lambda: read_json(directory / "release.json"), lambda s: s.get("released") is True, timeout=30)
                    final = root / "finished.mp4"
                    details = json.loads(subprocess.check_output(["ffprobe", "-v", "quiet", "-show_streams", "-show_chapters", "-of", "json", str(final)]))
                    self.assertEqual(len(details["chapters"]), 2)
                    self.assertTrue(any(s.get("codec_type") == "subtitle" for s in details["streams"]))
                    self.assertTrue(any(s.get("disposition", {}).get("attached_pic") for s in details["streams"]))
                    self.assertIn("real-download-test", (root / "archive.txt").read_text())
                    for name in payloads:
                        self.assertEqual(requests.count(name), 1, requests)
                    if os.environ.get("YTD_FOXICMP_REPORT"):
                        from yt_dlp.version import __version__
                        report = {"scope": "generated-media-local-http-real-harvester-adapter-and-foxicmp",
                                  "ytDlpVersion": __version__, "passed": True, "startedWithBothTracksIncomplete": True,
                                  "appliedChapters": playing["appliedMetadata"]["chapters"],
                                  "subtitles": [{k: t.get(k) for k in ("id", "language", "loaded", "default", "errorCode")}
                                                for t in playing["subtitleTracks"]],
                                  "cover": {"harvesterLocalCopy": True, "embeddedInFinalMP4": True,
                                            "progressivePlayerCoverSupported": False},
                                  "decoderIoBytesAtStart": playing["decoderIoBytes"],
                                  "bufferPosition": paused["positionSeconds"], "resumedPosition": resumed["positionSeconds"],
                                  "explicitReaderRelease": True,
                                  "reopenCycles": reopened,
                                  "finalCodecs": [s["codec_name"] for s in details["streams"]],
                                  "finalChapterCount": len(details["chapters"]),
                                  "requests": {name: requests.count(name) for name in payloads}}
                        destination = Path(os.environ["YTD_FOXICMP_REPORT"])
                        if av1:
                            destination = destination.with_stem(destination.stem + "-av1")
                        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
                    print("Real Harvester HTTP + FoxicMP: incomplete playback, chapters, default SRT, local cover, buffer/resume, final MP4 chapters/subtitle/cover and archive: PASS")
                finally:
                    allow_tail.set()
                    worker.join(timeout=15)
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
                                provider.terminate(); provider.wait(timeout=5)
                    server.shutdown(); server.server_close()

    def test_incomplete_pair_chapters_resume_complete_and_release(self):
        player_path = str(bundled_player())
        with tempfile.TemporaryDirectory(prefix="hv-fx-") as temporary:
            root = Path(temporary)
            for kind in ("video", "audio"):
                args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i"]
                if kind == "video":
                    args += ["testsrc2=s=320x180:r=25:d=24", "-an", "-c:v", "libx264", "-preset", "ultrafast",
                             "-profile:v", "baseline", "-g", "25", "-bf", "0"]
                else:
                    args += ["sine=frequency=880:sample_rate=48000:duration=24", "-vn", "-c:a", "aac", "-ac", "2"]
                args += ["-movflags", "+frag_keyframe+empty_moov+default_base_moof", "-frag_duration", "1000000",
                         str(root / (kind + ".mp4"))]
                subprocess.run(args, check=True, timeout=30)
            data = [(root / (kind + ".mp4")).read_bytes() for kind in ("video", "audio")]
            ends = [fragment_ends(raw) for raw in data]
            directory = root / "foxicmp-sessions" / uuid.uuid4().hex
            session = WriterSession(directory, ["video.mp4", "audio.mp4"], [len(x) for x in data], 240000000)
            save_metadata(directory, {"title": "Harvester progressive acceptance", "chapters": [
                {"start_time": 0, "end_time": 12, "title": "First"}, {"start_time": 12, "end_time": 24, "title": "Second"}]})
            captions = root / "captions.vtt"
            captions.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nHarvester acceptance\n", encoding="utf-8")
            save_auxiliary(directory, {"requested_subtitles": {"en": {"filepath": str(captions)}}, "thumbnails": [
                {"filepath": str(Path(__file__).resolve().parents[1] / "assets" / "video-placeholder.png")}]}, shutil.which("ffmpeg"))
            prefixes = [row[min(13, len(row) - 2)] for row in ends]
            for i, kind in enumerate(("video", "audio")):
                (directory / (kind + ".mp4")).write_bytes(data[i][:prefixes[i]])
                session.progress(i, prefixes[i], len(data[i]))
            processes = []
            def factory(player, profile):
                profile = root / "profile"
                profile.mkdir(mode=0o700)
                (profile / "FoxicMPQt.ini").write_text(
                    "[integration]\nprompted=true\n[audio]\nmute=true\n[video]\noutput=software\n")
                client = ProgressiveClient(player, profile=str(profile))
                original_probe = client.probe
                def checked_probe(snapshot, directory):
                    result = original_probe(snapshot, directory)
                    if not result.get("supported"):
                        print("Player probe rejected test media:", result)
                    return result
                client.probe = checked_probe
                processes.append(subprocess.Popen([player, "--profile", str(profile), "--no-activate"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}))
                for _ in range(100):
                    try:
                        client.request({"version": 1, "action": "capabilities"}, timeout=.5)
                        return client
                    except (OSError, RuntimeError):
                        time.sleep(.1)
                raise RuntimeError("Test player did not start")
            broker = PreviewBroker(session.path, 0, player_path, factory)
            try:
                broker.tick()
                self.assertTrue(read_json(directory / "preview.json")["ready"])
                self.assertEqual(len(processes), 0)
                request_playback(session.path, root)
                broker.tick()
                def wait_for(predicate, timeout=25):
                    deadline = time.monotonic() + timeout
                    while time.monotonic() < deadline:
                        broker.tick()
                        status = broker.preview.status()
                        if predicate(status):
                            return status
                        time.sleep(.2)
                    self.fail("Player did not reach expected state: " + str(status))
                first = wait_for(lambda s: s.get("state") == "playing" and s.get("positionSeconds", 0) >= 1
                                 and all(int(s.get("decoderIoBytes", {}).get(k, 0)) for k in ("video", "audio")))
                self.assertFalse(first.get("complete"))
                self.assertTrue(all((directory / (kind + ".mp4")).stat().st_size < len(data[i])
                                    for i, kind in enumerate(("video", "audio"))))
                self.assertEqual(broker.wire["metadata"]["chapters"][1]["time"], "120000000")
                self.assertEqual(first["appliedMetadata"]["chapters"][1]["title"], "Second")
                self.assertTrue(any(t.get("kind") == "subtitle" for t in broker.wire["tracks"]))
                self.assertTrue(next(t for t in broker.wire["tracks"] if t.get("kind") == "subtitle")["default"])
                subtitles = wait_for(lambda s: any(t.get("ready") and t.get("loaded") and t.get("language") == "en"
                                                   for t in s.get("subtitleTracks", [])))
                self.assertTrue((directory / "cover.png").is_file())
                self.assertEqual((directory / "cover.png").read_bytes(),
                                 (Path(__file__).resolve().parents[1] / "assets" / "video-placeholder.png").read_bytes())
                print("Applied chapters:", first["appliedMetadata"]["chapters"])
                print("Loaded subtitles:", [{k: t.get(k) for k in ("id", "language", "ready", "loaded", "errorCode")}
                                             for t in subtitles["subtitleTracks"]])
                buffered = wait_for(lambda s: s.get("state") == "buffering", timeout=25)
                for i, kind in enumerate(("video", "audio")):
                    with (directory / (kind + ".mp4")).open("ab", buffering=0) as stream:
                        stream.write(data[i][prefixes[i]:])
                    session.progress(i, len(data[i]), len(data[i]), True)
                wait_for(lambda s: s.get("state") == "playing" and s.get("positionSeconds", 0) > buffered.get("positionSeconds", 0) + .2)
                session.state("complete")
                wait_for(lambda s: s.get("complete") is True)
                # Do not detach on complete: natural EOF must close the two reader handles.
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline and not broker.tick():
                    time.sleep(.2)
                self.assertTrue(read_json(directory / "release.json")["released"])
                print("Real FoxicMP: incomplete video+audio, applied chapters, loaded default SRT, local cover, buffering/resume, complete, files-closed: PASS")
            finally:
                if broker.preview:
                    try:
                        broker.preview.close()
                    except (OSError, RuntimeError):
                        pass
                for process in processes:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
