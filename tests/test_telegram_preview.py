import json
import os
import subprocess
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.downloader import Downloader


VIDEO_URL = "https://www.youtube.com/watch?v=aaaaaaaaaaa"
MESSAGE = f'<a href="{VIDEO_URL}">Видео &amp; тест</a>\n<a href="https://youtube.com/@channel">Канал</a>'


class TelegramPreviewTests(unittest.TestCase):
    def setUp(self):
        self.downloader = Downloader.__new__(Downloader)
        self.downloader.bot_token = "123:test-token"
        self.downloader.channel_id = "@test-channel"
        self.downloader.proxy_url = ""
        self.downloader.log = Mock()

    def check_fields(self, fields):
        self.assertEqual(fields["text"], MESSAGE)
        self.assertEqual(fields["parse_mode"], "HTML")
        self.assertEqual(fields["chat_id"], "@test-channel")
        self.assertEqual(json.loads(fields["link_preview_options"]), {
            "is_disabled": False, "url": VIDEO_URL, "prefer_large_media": True,
        })
        self.assertNotIn("photo", fields)
        self.assertNotIn("disable_web_page_preview", fields)

    @patch("scripts.downloader.urllib.request.urlopen")
    def test_direct_request_explicitly_selects_large_video_preview(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = b'{"ok":true}'
        self.assertTrue(self.downloader.send_telegram_message(MESSAGE, preview_url=VIDEO_URL))
        urlopen.assert_called_once()
        request = urlopen.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/sendMessage"))
        fields = {key: values[0] for key, values in urllib.parse.parse_qs(request.data.decode("utf-8")).items()}
        self.check_fields(fields)

    @patch("scripts.downloader.shutil.which", return_value="curl")
    @patch("scripts.downloader.subprocess.run")
    def test_proxy_uses_same_fields_and_sends_only_one_message(self, run, _which):
        self.downloader.proxy_url = "127.0.0.1:9050"
        run.return_value = subprocess.CompletedProcess([], 0, '{"ok":true}', "")
        self.assertTrue(self.downloader.send_telegram_message(MESSAGE, preview_url=VIDEO_URL))
        run.assert_called_once()
        command = run.call_args.args[0]
        self.assertIn("--socks5-hostname", command)
        self.assertIn("127.0.0.1:9050", command)
        self.assertEqual(sum(argument.endswith("/sendMessage") for argument in command), 1)
        fields = dict(command[index + 1].split("=", 1) for index, argument in enumerate(command) if argument == "--data-urlencode")
        self.check_fields(fields)

    def test_generic_messages_keep_previous_payload(self):
        fields = self.downloader.telegram_message_payload("plain message")
        self.assertEqual(fields, {"chat_id": "@test-channel", "parse_mode": "HTML", "text": "plain message"})

    @patch("scripts.downloader.urllib.request.urlopen", side_effect=TimeoutError("network timeout"))
    def test_failure_does_not_retry_as_photo_or_duplicate_message(self, urlopen):
        self.assertFalse(self.downloader.send_telegram_message(MESSAGE, preview_url=VIDEO_URL))
        urlopen.assert_called_once()

    @patch("scripts.downloader.urllib.request.urlopen")
    def test_api_rejection_is_reported_without_second_post(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = b'{"ok":false,"description":"bad request"}'
        self.assertFalse(self.downloader.send_telegram_message(MESSAGE, preview_url=VIDEO_URL))
        urlopen.assert_called_once()
        self.downloader.log.assert_called_once()

    @patch("scripts.downloader.time.sleep")
    def test_completed_download_passes_video_url_not_channel_to_sender(self, _sleep):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {"YTD_APP_DIR": str(root), "YTD_DATA_DIR": str(root), "YTD_CONFIG_DIR": str(root),
                   "YTD_TEMP_DIR": str(root / "temp"), "YTD_FINAL_DIR": str(root / "final"),
                   "YTD_TELEGRAM_ENABLED": "1", "YTD_SYSTEM_NOTIFICATIONS_ENABLED": "0"}
            with patch.dict(os.environ, env, clear=True):
                downloader = Downloader()
            downloader.prepare()
            downloader.telegram_enabled = True
            downloader.send_telegram_message = Mock(return_value=True)
            video = downloader.temp_dir / "Title - Channel [Youtube] [aaaaaaaaaaa] [videos] [720p].mp4"
            video.write_bytes(b"completed video")
            downloader.process_type_lines([f"[download] Destination: {video}"], "https://youtube.com/@channel", "Channel", "videos")
            downloader.send_telegram_message.assert_called_once()
            self.assertEqual(downloader.send_telegram_message.call_args.kwargs, {"preview_url": VIDEO_URL})
            post = downloader.send_telegram_message.call_args.args[0]
            self.assertIn('href="https://youtube.com/@channel"', post)
            self.assertIn(f'href="{VIDEO_URL}"', post)


if __name__ == "__main__":
    unittest.main()
