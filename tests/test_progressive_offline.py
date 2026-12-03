"""Exercise the actual merger without network or a player API socket."""
import importlib.util
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(shutil.which("ffmpeg") and importlib.util.find_spec("yt_dlp"), "FFmpeg and yt-dlp required")
class OfflineProgressiveTests(unittest.TestCase):
    def test_preview_provider_spawn_failure_still_merges_and_archives(self):
        import yt_dlp
        from yt_dlp.downloader.http import HttpFD
        from scripts.progressive_download import make_downloader_class
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = {}
            for format_id, source, codec in (("137", "testsrc2=s=160x90:r=25:d=1", "libx264"),
                                              ("140", "sine=frequency=880:duration=1", "aac")):
                output = root / (format_id + ".mp4")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source,
                    "-c:v" if format_id == "137" else "-c:a", codec, "-movflags",
                    "+frag_keyframe+empty_moov+default_base_moof", str(output)], check=True, timeout=15)
                inputs[format_id] = output
            barrier = threading.Barrier(2)
            requests = []
            def local_bytes(fd, filename, info, subtitle=False):
                requests.append(info["format_id"])
                barrier.wait(timeout=5)
                shutil.copyfile(inputs[info["format_id"]], filename)
                size = Path(filename).stat().st_size
                event = {"status": "finished", "downloaded_bytes": size, "total_bytes": size}
                fd._hook_progress(event, info)
                return True, True
            params = {"format": "137+140", "outtmpl": str(root / "finished.mp4"), "quiet": True,
                      "noprogress": True, "download_archive": str(root / "archive.txt")}
            info = {"id": "offline-test", "title": "Offline", "duration": 1,
                    "extractor": "test", "extractor_key": "Test", "formats": [
                        {"format_id": "137", "url": "https://fixture.invalid/video", "protocol": "https", "ext": "mp4",
                         "vcodec": "avc1.64001e", "acodec": "none", "height": 90},
                        {"format_id": "140", "url": "https://fixture.invalid/audio", "protocol": "https", "ext": "m4a",
                         "vcodec": "none", "acodec": "mp4a.40.2"}]}
            with patch("scripts.progressive_download.launch_provider", side_effect=OSError("provider unavailable")), \
                    patch.object(HttpFD, "download", local_bytes), \
                    patch.dict("os.environ", {"YTD_TEMP_DIR": str(root)}):
                capabilities = {"playbackSchemaVersions": [2], "readerLeaseProtocol": 1,
                                "schema2Playback": {"integrity": {"algorithm": "sha256"},
                                                    "profiles": ["separate-fmp4-h264-aac-lc"]}}
                with make_downloader_class(yt_dlp, schema2=True, capabilities=capabilities)(params) as ydl:
                    ydl.process_ie_result(info, download=True)
            self.assertEqual(sorted(requests), ["137", "140"])
            self.assertTrue((root / "finished.mp4").is_file())
            self.assertIn("offline-test", (root / "archive.txt").read_text())


if __name__ == "__main__":
    unittest.main()
