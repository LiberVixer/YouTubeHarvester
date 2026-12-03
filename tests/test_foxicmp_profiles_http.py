"""Selected URLs are fetched once; optional preview never changes the final media."""
import http.server
import os
import shutil
import tempfile
import threading
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from scripts.progressive_session import atomic_json, read_json
from tests import test_foxicmp_remux as fixtures
from tests.test_foxicmp_profiles import caps


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
class ProfileHttpTests(unittest.TestCase):
    def test_mixed_h264_opus_downloads_once_and_merges(self):
        self.exercise(False)

    def test_muxed_downloads_once_and_keeps_original_after_postprocessing(self):
        self.exercise(True)

    def test_optional_remux_failure_does_not_break_final_download(self):
        self.exercise(True, remux_failure=True)

    def test_optional_remux_output_failure_does_not_break_final_download(self):
        self.exercise(True, remux_failure="output")

    def exercise(self, muxed, remux_failure=False):
        import yt_dlp

        from scripts.progressive_download import make_downloader_class
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ffmpeg = fixtures.RemuxTests.ffmpeg
            video, audio = root / "v.mp4", root / "a.webm"
            ffmpeg(self, "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-c:v", "libx264",
                   "-preset", "ultrafast", "-g", "25", "-movflags", "+frag_keyframe+empty_moov+default_base_moof", video)
            ffmpeg(self, "-f", "lavfi", "-i", "sine=duration=16", "-c:a", "libopus", audio)
            if muxed:
                source = root / "both.mp4"
                ffmpeg(self, "-i", video, "-i", audio, "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", source)
            requests = []

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    requests.append(self.path)
                    data = (root / self.path.lstrip("/")).read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

                def log_message(self, *args):
                    pass

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}"
            formats = ([{"format_id": "one", "url": base + "/both.mp4", "protocol": "http", "ext": "mp4"}]
                       if muxed else [
                           {"format_id": "v", "url": base + "/v.mp4", "protocol": "http", "ext": "mp4", "vcodec": "avc1", "acodec": "none"},
                           {"format_id": "a", "url": base + "/a.webm", "protocol": "http", "ext": "webm", "vcodec": "none", "acodec": "opus"}])
            info = {"id": "profile-test", "title": "Profile test", "duration": 16, "extractor": "test", "extractor_key": "Test",
                    "webpage_url": base, "formats": formats}
            params = {"format": "one" if muxed else "v+a", "outtmpl": str(root / "finished.%(ext)s"),
                      "quiet": True, "noprogress": True, "download_archive": str(root / "archive.txt")}

            def provider(path, owner, **kwargs):
                atomic_json(path.parent / "provider.json", {"ready": True})

            profile = "growing-muxed-fmp4-h264-aac-lc" if muxed else "separate-fmp4-h264-opus"
            target = "scripts.foxicmp_remux.closed_fragment_prefix" if remux_failure == "output" else "scripts.foxicmp_remux.LocalRemux._start"
            failure = patch(target, side_effect=OSError("optional remux unavailable")) if remux_failure else nullcontext()
            with (patch.dict(os.environ, {"YTD_TEMP_DIR": str(root)}),
                  patch("scripts.progressive_download.launch_provider", side_effect=provider), failure,
                  make_downloader_class(yt_dlp, schema2=True, capabilities=caps(profile))(params) as ydl):
                ydl.process_ie_result(info, download=True)
            self.assertEqual(sorted(requests), ["/both.mp4"] if muxed else ["/a.webm", "/v.mp4"])
            directory = next((root / "foxicmp-sessions").iterdir())
            state = read_json(directory / "session.json")
            self.assertEqual(state["state"], "complete")
            self.assertEqual((root / "archive.txt").read_text().count("profile-test"), 1)
            for rid, source in (("media", root / "both.mp4"),) if muxed else (("video", video), ("audio", audio)):
                self.assertEqual((directory / state["tracks"][rid]["path"]).read_bytes(), source.read_bytes())
            final = next(root.glob("finished.*"))
            self.assertTrue(final.is_file())
            if remux_failure:
                self.assertTrue(read_json(directory / "playback.json")["error"])
            for kind, original in (("v", root / "both.mp4"), ("a", root / "both.mp4")) if muxed else (("v", video), ("a", audio)):
                self.assertEqual(fixtures.RemuxTests.packets(self, original, kind), fixtures.RemuxTests.packets(self, final, kind))


if __name__ == "__main__":
    unittest.main()
