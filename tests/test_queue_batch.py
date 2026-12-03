import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from i18n_locales import QUEUE_BATCH_TRANSLATIONS
from yth_queue import add_queue_batch


YOUTUBE = "https://youtu.be/aaaaaaaaaaa"
OTHER = "https://youtu.be/bbbbbbbbbbb"
RUTUBE = "https://rutube.ru/video/3eac3b4561676c17df9132a9a1e62e3e/"
VK = "https://vk.com/video-77521_162222515"


class QueueBatchTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.queue, self.archive, self.details = [self.root / name for name in ("queue.txt", "archive.txt", "details.jsonl")]

    def add(self, text, **kwargs):
        return add_queue_batch(text, self.queue, self.archive, self.details, **kwargs)

    def archived(self):
        self.archive.write_text("youtube aaaaaaaaaaa\nyoutube bbbbbbbbbbb\n", encoding="utf-8")
        self.details.write_text("\n".join(json.dumps(entry) for entry in [
            {"video_id": "aaaaaaaaaaa", "requested_resolution": "720"},
            {"source": "youtube", "media_id": "aaaaaaaaaaa", "requested_resolution": "1080"},
            {"source": "youtube", "video_id": "bbbbbbbbbbb"},
        ]) + "\n", encoding="utf-8")

    def test_preserves_order_whitespace_line_numbers_and_private_link(self):
        private = RUTUBE + "?p=private-access"
        result = self.add(f"\ufeff  {YOUTUBE}  \n\nnot a link\n {private}\r\n{VK}\n")
        self.assertEqual(self.queue.read_text().splitlines(), [YOUTUBE, private, VK])
        self.assertEqual(result["added"], 3)
        self.assertEqual(result["errors"], [(3, "not a link")])
        self.assertEqual(result["remaining"], "not a link")

    def test_deduplicates_different_urls_for_same_video(self):
        self.queue.write_text(YOUTUBE, encoding="utf-8")
        result = self.add(f"https://www.youtube.com/watch?v=aaaaaaaaaaa\n{OTHER}\nhttps://youtube.com/shorts/bbbbbbbbbbb")
        self.assertEqual(result["duplicates"], 2)
        self.assertEqual(self.queue.read_text().splitlines(), [YOUTUBE, OTHER])

    def test_archive_skipped_without_checkbox_and_files_unchanged(self):
        self.archived()
        before = (self.archive.read_bytes(), self.details.read_bytes())
        result = self.add(YOUTUBE)
        self.assertEqual(result["archived"], 1)
        self.assertEqual(result["added"], 0)
        self.assertFalse(self.queue.exists())
        self.assertEqual(before, (self.archive.read_bytes(), self.details.read_bytes()))

    def test_clears_all_selected_variants_but_never_deletes_video_files(self):
        self.archived()
        video = self.root / "original.mp4"
        video.write_bytes(b"old video")
        result = self.add(YOUTUBE, redownload=True)
        self.assertEqual(result["reset"], 1)
        self.assertEqual(self.queue.read_text().strip(), YOUTUBE)
        self.assertEqual(self.archive.read_text(), "youtube bbbbbbbbbbb\n")
        entries = [json.loads(line) for line in self.details.read_text().splitlines()]
        self.assertEqual(entries, [{"source": "youtube", "video_id": "bbbbbbbbbbb"}])
        self.assertEqual(video.read_bytes(), b"old video")

    def test_already_queued_archived_video_is_reset_without_duplicate(self):
        self.archived()
        self.queue.write_text(YOUTUBE + "\n", encoding="utf-8")
        result = self.add(YOUTUBE + "\n" + YOUTUBE, redownload=True)
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["duplicates"], 2)
        self.assertEqual(result["reset"], 1)
        self.assertEqual(self.queue.read_text().splitlines(), [YOUTUBE])
        self.assertNotIn("aaaaaaaaaaa", self.archive.read_text())

    def test_details_only_archive_and_legacy_entries_are_removed(self):
        self.details.write_text(json.dumps({"video_id": "aaaaaaaaaaa"}) + "\n", encoding="utf-8")
        result = self.add(YOUTUBE, redownload=True)
        self.assertEqual(result["reset"], 1)
        self.assertEqual(self.details.read_text(), "")
        self.assertFalse(self.archive.exists())

    def test_keeps_other_sources_comments_and_malformed_json(self):
        self.archive.write_text("# keep\nyoutube aaaaaaaaaaa\nrutube aaaaaaaaaaa\n", encoding="utf-8")
        self.details.write_text('not json\n' + json.dumps({"source": "rutube", "video_id": "aaaaaaaaaaa"}) + "\n", encoding="utf-8")
        self.add(YOUTUBE, redownload=True)
        self.assertEqual(self.archive.read_text(), "# keep\nrutube aaaaaaaaaaa\n")
        self.assertTrue(self.details.read_text().startswith("not json\n"))

    def test_all_invalid_or_empty_input_does_not_touch_archive(self):
        self.archived()
        before = self.archive.read_bytes()
        result = self.add("\nhttps://youtube.com/@channel\nhttps://example.com/watch?v=aaaaaaaaaaa\n", redownload=True)
        self.assertEqual([number for number, _ in result["errors"]], [2, 3])
        self.assertEqual(result["reset"], 0)
        self.assertEqual(self.archive.read_bytes(), before)
        self.assertFalse(self.queue.exists())

    def test_failed_queue_replace_restores_both_archives(self):
        self.archived()
        self.queue.write_text(OTHER + "\n", encoding="utf-8")
        before = {path: path.read_bytes() for path in (self.queue, self.archive, self.details)}
        replace = os.replace

        def fail_queue(source, target):
            if target == self.queue:
                raise OSError("disk full")
            replace(source, target)

        with patch("yth_queue.os.replace", side_effect=fail_queue):
            with self.assertRaisesRegex(OSError, "disk full"):
                self.add(YOUTUBE, redownload=True)
        self.assertEqual(before, {path: path.read_bytes() for path in before})
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["archive.txt", "details.jsonl", "queue.txt"])

    def test_failed_staging_leaves_everything_unchanged(self):
        self.archived()
        before = self.archive.read_bytes()
        with patch("yth_queue._stage", side_effect=PermissionError("read only")):
            with self.assertRaises(PermissionError):
                self.add(YOUTUBE, redownload=True)
        self.assertEqual(self.archive.read_bytes(), before)
        self.assertFalse(self.queue.exists())

    def test_download_failure_does_not_rearchive_but_success_does(self):
        from scripts.downloader import Downloader
        self.archived()
        self.add(YOUTUBE, redownload=True)
        with patch.dict(os.environ, {"YTD_APP_DIR": str(self.root), "YTD_DATA_DIR": str(self.root),
                                    "YTD_TEMP_DIR": str(self.root / "temp"), "YTD_FINAL_DIR": str(self.root / "final"),
                                    "YTD_TELEGRAM_ENABLED": "0", "YTD_SYSTEM_NOTIFICATIONS_ENABLED": "0"}, clear=True):
            downloader = Downloader()
        downloader.archive_file, downloader.archive_details_file = self.archive, self.details
        downloader.queue_file = self.queue
        downloader.prepare()
        downloader.run_yt_dlp_with_subtitle_fallback = lambda *args, **kwargs: ["ERROR: network failed"]
        with patch("scripts.downloader.time.sleep"):
            downloader.process_queue_urls([YOUTUBE], retry_failed=True, manage_queue=True)
        self.assertFalse(downloader.archive_has_video("youtube", "aaaaaaaaaaa"))
        self.assertIn(YOUTUBE, self.queue.read_text())
        video = downloader.temp_dir / "Title - Channel [Youtube] [aaaaaaaaaaa] [queue] [720p].mp4"
        video.write_bytes(b"new completed video")
        with patch("scripts.downloader.time.sleep"):
            downloader.process_type_lines([f"[download] Destination: {video}"], YOUTUBE, "Queue", "queue")
        self.assertTrue(downloader.archive_has_video("youtube", "aaaaaaaaaaa"))
        entries = [json.loads(line) for line in self.details.read_text().splitlines()]
        self.assertEqual(sum(entry.get("video_id") == "aaaaaaaaaaa" for entry in entries), 1)

    def test_translations_cover_all_languages_and_placeholders(self):
        self.assertEqual(set(QUEUE_BATCH_TRANSLATIONS), {"en", "ru", "uk", "be", "fr", "es", "hi", "zh", "ja", "ar"})
        keys = QUEUE_BATCH_TRANSLATIONS["en"].keys()
        for language, translations in QUEUE_BATCH_TRANSLATIONS.items():
            with self.subTest(language=language):
                self.assertEqual(translations.keys(), keys)
                for text in translations.values():
                    self.assertTrue(text.format(count=3, number=3, error="test"))


if __name__ == "__main__":
    unittest.main()
