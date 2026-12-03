import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.downloader import Downloader, MEDIA_FILE_RE


class DownloadOutputTests(unittest.TestCase):
    def test_internal_sources_are_never_final_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            engine = Downloader.__new__(Downloader)
            engine.temp_dir = root
            final = root / "Title - Uploader [Youtube] [id] [queue] [180p].mkv"
            session = root / "foxicmp-sessions" / ("a" * 32)
            session.mkdir(parents=True)
            paths = [session / "source.mp4", session / "playback-video.mp4",
                     root / "media.fvideo.mp4", root.parent / "outside.mp4", final]
            lines = [f"[download] Destination: {p}" for p in paths]
            self.assertEqual(engine.downloaded_files_from_lines(lines), [final])
            self.assertIsNotNone(MEDIA_FILE_RE.match(final.name))
            final.touch()
            (root / "media.fvideo.mp4").touch()
            self.assertEqual(engine.downloaded_files_from_temp("queue"), [final])

    def test_container_strategy_allows_lossless_mkv_fallback(self):
        engine = SimpleNamespace(format_selector="best", archive_file=Path("archive.txt"), socket_timeout=15,
                                 download_retries=3, fragment_retries=3, js_runtime_arg=lambda: "deno",
                                 ffmpeg_dir=None, audio_tracks=[], audio_metadata_postprocessor_args=lambda: "",
                                 audio_format_id="", subtitle_selections=[])
        with patch("scripts.downloader.yt_dlp_command", return_value=["yt-dlp"]):
            command = Downloader.yt_dlp_base_command(engine, "output.%(ext)s")
        self.assertEqual(command[command.index("--merge-output-format") + 1], "mp4/mkv")
        self.assertEqual(command[command.index("--remux-video") + 1], "webm>mkv")
