"""Network outages pause the current operation without mutating real profiles."""
import json
import http.server
import os
from pathlib import Path
import subprocess
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from scripts.downloader import Downloader, NetworkUnavailable, NETWORK_ERROR_RE


class NetworkWaitTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        env = {"YTD_APP_DIR": str(self.root), "YTD_DATA_DIR": str(self.root),
               "YTD_CONFIG_DIR": str(self.root), "YTD_TEMP_DIR": str(self.root / "temp"),
               "YTD_FINAL_DIR": str(self.root / "final"), "YTD_TELEGRAM_ENABLED": "0"}
        with patch.dict(os.environ, env, clear=True):
            self.downloader = Downloader()
        self.downloader.prepare()
        self.downloader.state = "searching"

    def command(self, code):
        return [sys.executable, "-u", "-c", code]

    def test_dns_and_unreachable_retry_same_command_even_with_zero_exit(self):
        counter = self.root / "attempt"
        command = self.command(
            f"from pathlib import Path; p=Path({str(counter)!r}); "
            "n=int(p.read_text()) if p.exists() else 0; p.write_text(str(n+1)); "
            "print(['ERROR: Failed to resolve www.youtube.com', "
            "'ERROR: [Errno 101] Network is unreachable', 'checked original channel'][min(n,2)], flush=True)"
        )
        waits = []
        original_wait = self.downloader.wait_for_network_retry
        def waiting(delay):
            waits.append(delay)
            original_wait(0)
            status = json.loads(self.downloader.status_file.read_text())
            self.assertTrue(status["network_waiting"])
            self.assertEqual(status["last_run_failed_count"], 0)
            self.assertEqual(status["last_run_completed_at"], 0)
        with patch.object(self.downloader, "wait_for_network_retry", side_effect=waiting):
            lines = self.downloader.run_yt_dlp(command, "videos")
        self.assertEqual(waits, [5, 10])
        self.assertEqual(counter.read_text(), "3")
        self.assertEqual(lines, ["checked original channel"])
        self.assertEqual(self.downloader.failed_count, 0)
        self.assertFalse(self.downloader.network_waiting)
        log = self.downloader.log_file.read_text(encoding="utf-8")
        self.assertEqual(log.count("Ожидаем восстановления"), 1)
        self.assertEqual(log.count("Соединение восстановлено"), 1)
        self.assertNotIn("ERROR:", log)
        self.assertNotIn("завершился с кодом", log)

    def test_long_outage_retries_iteratively_with_bounded_backoff(self):
        attempts = [NetworkUnavailable() for _ in range(1100)] + [["success"]]
        with patch.object(self.downloader, "_run_yt_dlp_once", side_effect=attempts) as run, \
                patch.object(self.downloader, "wait_for_network_retry") as wait:
            self.assertEqual(self.downloader.run_yt_dlp(["yt-dlp", "original"], "videos"), ["success"])
        self.assertEqual(run.call_count, 1101)
        self.assertEqual([c.args[0] for c in wait.call_args_list[:5]], [5, 10, 20, 30, 30])
        self.assertTrue(all(c.args[0] <= 30 for c in wait.call_args_list))
        self.assertTrue(all(c.args[0] == ["yt-dlp", "original"] for c in run.call_args_list))

    def test_network_error_terminates_child_without_waiting_for_internal_retry(self):
        command = self.command("import time; print('WARNING: Connection reset by peer. Retrying', flush=True); time.sleep(30)")
        processes = []
        original = subprocess.Popen
        def start(*args, **kwargs):
            process = original(*args, **kwargs)
            processes.append(process)
            return process
        started = time.monotonic()
        with patch("scripts.downloader.subprocess.Popen", side_effect=start):
            with self.assertRaises(NetworkUnavailable):
                self.downloader._run_yt_dlp_once(command, "videos")
        self.assertLess(time.monotonic() - started, 5)
        self.assertIsNotNone(processes[0].poll())
        self.assertEqual(self.downloader.failed_count, 0)

    def test_stop_during_wait_retains_queue_archive_and_partial_files(self):
        urls = ["https://youtu.be/aaaaaaaaaaa", "https://youtu.be/bbbbbbbbbbb"]
        self.downloader.save_queue(urls)
        self.downloader.archive_file.write_text("youtube prior_video\n")
        partial = self.downloader.temp_dir / "incomplete.mp4.part"
        partial.write_bytes(b"confirmed prefix")
        timer = threading.Timer(.15, lambda: self.downloader.stop_file.touch())
        timer.start()
        self.addCleanup(timer.join)
        started = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            self.downloader.run_yt_dlp(self.command("print('ERROR: Network is unreachable')"), "queue")
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(self.downloader.read_nonempty_lines(self.downloader.queue_file), urls)
        self.assertEqual(self.downloader.archive_file.read_text(), "youtube prior_video\n")
        self.assertEqual(partial.read_bytes(), b"confirmed prefix")
        self.assertEqual(self.downloader.failed_count, 0)

    def test_permanent_media_errors_do_not_wait_for_network(self):
        for message in ("ERROR: HTTP Error 403: Forbidden", "ERROR: HTTP Error 404: Not Found",
                        "ERROR: HTTP Error 429: Too Many Requests", "ERROR: Video unavailable",
                        "ERROR: This video is private", "ERROR: Postprocessing: Invalid argument",
                        "ERROR: Postprocessing: operation timed out"):
            with self.subTest(message=message), patch.object(self.downloader, "wait_for_network_retry") as wait:
                self.downloader.run_yt_dlp(self.command(f"import sys; print({message!r}); sys.exit(1)"), "videos")
                wait.assert_not_called()
        self.assertEqual(self.downloader.failed_count, 7)

    def test_video_title_containing_network_words_is_not_an_outage(self):
        title = "[info] Timed Out - Connection Reset (WARNING music video)"
        with patch.object(self.downloader, "wait_for_network_retry") as wait:
            self.assertIn(title, self.downloader.run_yt_dlp(self.command(f"print({title!r})"), "queue"))
        wait.assert_not_called()

    def test_channel_is_not_counted_or_advanced_during_outage(self):
        self.downloader.channels_file.write_text("https://www.youtube.com/@first\nhttps://www.youtube.com/@second\n")
        commands = []
        def attempt(command, *args, **kwargs):
            commands.append(command[-1])
            if len(commands) == 1:
                raise NetworkUnavailable()
            return []
        def waiting(delay):
            self.assertEqual(self.downloader.channels_checked, 0)
            self.assertEqual(self.downloader.channel_url, "https://www.youtube.com/@first")
            self.assertEqual(self.downloader.failed_count, 0)
        with patch.object(self.downloader, "channel_type_enabled", side_effect=lambda channel, kind: kind == "videos"), \
                patch.object(self.downloader, "_run_yt_dlp_once", side_effect=attempt), \
                patch.object(self.downloader, "wait_for_network_retry", side_effect=waiting), \
                patch("scripts.downloader.time.sleep"):
            self.downloader.process_channels()
        self.assertEqual(commands, ["https://www.youtube.com/@first/videos", "https://www.youtube.com/@first/videos",
                                    "https://www.youtube.com/@second/videos"])
        self.assertEqual(self.downloader.channels_checked, 2)

    def test_rutube_collection_retries_before_deciding_it_is_empty(self):
        self.downloader.channels_file.write_text("https://rutube.ru/metainfo/tv/405933\n")
        original_wait = self.downloader.wait_for_network_retry
        with patch.object(self.downloader, "channel_type_enabled", side_effect=lambda channel, kind: kind == "videos"), \
                patch("scripts.downloader.collect_ids", side_effect=[([], "Network is unreachable"), ([], "")]) as collect, \
                patch.object(self.downloader, "wait_for_network_retry", side_effect=lambda delay: original_wait(0)), \
                patch("scripts.downloader.time.sleep"):
            self.downloader.process_channels()
        self.assertEqual(collect.call_count, 2)
        self.assertEqual(self.downloader.failed_count, 0)
        self.assertFalse(self.downloader.network_waiting)

    def test_retries_do_not_publish_interrupted_playlist_item(self):
        completed = Mock()
        command = self.command("print('[download] Downloading item 1 of 2'); print('completed-first'); "
                               "print('[download] Downloading item 2 of 2'); print('ERROR: Failed to resolve host')")
        with self.assertRaises(NetworkUnavailable):
            self.downloader._run_yt_dlp_once(command, "videos", item_completed=completed)
        completed.assert_called_once()
        self.assertIn("completed-first", completed.call_args.args[0])

    def test_unavailable_subtitles_network_failure_is_retried_not_dropped(self):
        self.downloader.subtitle_selections = ["auto:en"]
        failure = NetworkUnavailable()
        with patch.object(self.downloader, "_run_yt_dlp_once", side_effect=[failure, ["done"]]), \
                patch.object(self.downloader, "wait_for_network_retry"):
            self.assertEqual(self.downloader.run_yt_dlp_with_subtitle_fallback(["yt-dlp", "url"], "queue"), ["done"])
        self.assertEqual(self.downloader.subtitle_selections, ["auto:en"])

    def test_error_summary_never_claims_no_new_videos_or_cleans_temp(self):
        self.downloader.failed_count = 1
        with patch.object(self.downloader, "command_version", return_value="test"), \
                patch.object(self.downloader, "ffmpeg_dir", self.root), \
                patch.object(self.downloader, "deno_path", self.root / "deno.exe"), \
                patch.object(self.downloader, "validate_free_space", return_value=True), \
                patch.object(self.downloader, "process_queue"), patch.object(self.downloader, "process_channels"), \
                patch.object(self.downloader, "cleanup_temp_dir") as cleanup:
            self.assertEqual(self.downloader.run(), 1)
        cleanup.assert_not_called()
        log = self.downloader.archived_log.read_text(encoding="utf-8")
        self.assertIn("отсутствие новых видео не подтверждено", log)
        self.assertNotIn("Новых видео не найдено", log)

    def test_real_network_error_variants(self):
        for value in ("Failed to resolve 'www.youtube.com'", "[Errno 101] Network is unreachable",
                      "[WinError 11001] getaddrinfo failed", "The read operation timed out",
                      "Connection refused", "Remote end closed connection without response"):
            self.assertIsNotNone(NETWORK_ERROR_RE.search(value), value)

    def test_real_yt_dlp_recovers_after_http_connection_loss(self):
        healthy = threading.Event()
        requested = []
        payload = b"original media bytes" * 1024
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                requested.append(self.path)
                if not healthy.is_set():
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.connection.close()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        target = self.root / "result.mp4"
        command = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-update", "--no-warnings",
                   "--no-playlist", "--proxy", "", "--retries", "0", "--extractor-retries", "0",
                   "-o", str(target), f"http://127.0.0.1:{server.server_port}/media.mp4"]
        original_wait = self.downloader.wait_for_network_retry
        def restore(delay):
            original_wait(0)
            self.assertFalse(target.exists())
            self.assertEqual(self.downloader.failed_count, 0)
            healthy.set()
        with patch.object(self.downloader, "wait_for_network_retry", side_effect=restore) as wait:
            self.downloader.run_yt_dlp(command, "queue")
        wait.assert_called_once_with(5)
        self.assertEqual(target.read_bytes(), payload)
        self.assertEqual(self.downloader.last_yt_dlp_return_code, 0)
        self.assertEqual(self.downloader.failed_count, 0)
        self.assertFalse(self.downloader.network_waiting)
        self.assertTrue(all(path == "/media.mp4" for path in requested))


if __name__ == "__main__":
    unittest.main()
