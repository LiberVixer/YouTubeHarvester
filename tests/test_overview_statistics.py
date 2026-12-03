import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    from tray_launcher import MainWindow, TrayLauncher, format_elapsed_time, ui_text
except ImportError:
    MainWindow = None

from i18n_locales import OVERVIEW_STATISTICS_TRANSLATIONS
from i18n_locales import NETWORK_TRANSLATIONS


@unittest.skipIf(MainWindow is None, "PyQt5 desktop dependencies unavailable")
class OverviewStatisticsTests(unittest.TestCase):
    def setUp(self):
        self.reader = SimpleNamespace(
            language="ru",
            tr=lambda key, **values: ui_text(self.reader.language, key, **values),
            _valid_timestamp=lambda value: MainWindow._valid_timestamp(self.reader, value),
            _emoji_html=lambda value: value,
            _html_text=lambda value: value,
            _today_download_summary=Mock(return_value={"total": 12, "videos": 8, "shorts": 4, "streams": 0, "queue": 0}),
        )

    def render(self, status, state="sleep"):
        return MainWindow._overview_statistics_html(self.reader, status, state)

    @patch("tray_launcher.time.time", return_value=1800000000)
    def test_active_report_changes_without_reading_logs(self, clock):
        status = {"run_started_at": clock.return_value - 300, "last_run_completed_at": clock.return_value - 3600,
                  "last_run_new_count": 3, "last_run_videos": 2, "last_run_shorts": 1,
                  "last_run_failed_count": 1, "channels_checked": 7, "channels_total": 22,
                  "last_run_channels_checked": 22, "last_run_channels_total": 22}
        with patch("tray_launcher.read_text_for_display", side_effect=AssertionError("Must not read logs")):
            report = self.render(status, "downloading")
        self.assertIn("Проверка идёт", report)
        self.assertIn("5 минут", report)
        self.assertNotIn("назад", report)
        self.assertIn("За текущий запуск: <b>3</b>", report)
        self.assertIn("7 / 22", report)
        self.assertIn("Ошибок: 1", report)
        self.assertIn("📥 0", report)
        self.assertNotIn("Последняя проверка завершена", report)
        status.update(last_run_new_count=4, last_run_videos=3, channels_checked=8)
        updated = self.render(status, "searching")
        self.assertIn("За текущий запуск: <b>4</b>", updated)
        self.assertIn("8 / 22", updated)
        self.assertNotEqual(updated, report)

    def test_zero_active_count_is_not_a_finished_no_new_report(self):
        report = self.render({}, "searching")
        self.assertIn("За текущий запуск: <b>0</b>", report)
        self.assertNotIn("Новых видео не найдено", report)
        self.assertEqual(report.count("<br>"), 3)

    def test_network_wait_is_active_and_translated_without_no_new_claim(self):
        for language, texts in NETWORK_TRANSLATIONS.items():
            with self.subTest(language=language):
                self.reader.language = language
                status = {"network_waiting": True, "channels_checked": 3, "channels_total": 20}
                report = self.render(status, "searching")
                self.assertIn(texts[0], report)
                self.assertIn("3 / 20", report)
                self.assertNotIn(ui_text(language, "report.no_new"), report)

    def test_failed_stopped_or_partial_check_never_claims_no_new_videos(self):
        for extras in ({"last_run_failed_count": 33}, {"last_run_stopped": True},
                       {"last_run_channels_checked": 3, "last_run_channels_total": 20}):
            with self.subTest(extras=extras):
                report = self.render({"last_run_completed_at": time.time(), **extras})
                self.assertNotIn("Новых видео не найдено", report)
                self.assertNotIn("Последняя проверка завершена", report)
                self.assertIn("Наличие новых видео не удалось проверить", report)

    @patch("tray_launcher.time.time", return_value=1800000000)
    def test_stopping_then_stopped_keeps_counters(self, clock):
        status = {"run_started_at": clock.return_value - 90, "last_run_new_count": 2,
                  "last_run_videos": 1, "last_run_queue": 1, "channels_checked": 4, "channels_total": 22,
                  "last_run_channels_checked": 4, "last_run_channels_total": 22}
        stopping = self.render(status, "stopping")
        self.assertIn(ui_text("ru", "state.stopping"), stopping)
        self.assertIn("4 / 22", stopping)
        status.update(last_run_stopped=True, last_run_completed_at=clock.return_value)
        stopped = self.render(status, "sleep")
        self.assertIn("Последняя проверка остановлена", stopped)
        self.assertIn("Скачано: <b>2</b>", stopped)
        self.assertIn("4 / 22", stopped)
        self.assertNotIn("За текущий запуск", stopped)

    def test_before_first_run_shows_statistics_not_log(self):
        report = self.render({})
        self.assertIn("Проверка ещё не запускалась", report)
        self.assertIn("Скачано: <b>0</b>", report)
        self.assertIn("12", report)
        self.assertIn("0 / 0", report)

    def test_bad_counters_and_timestamps_do_not_break_panel(self):
        for value in ("bad", "nan", "inf", -1):
            report = self.render({"run_started_at": value, "last_run_completed_at": value,
                                  "last_run_new_count": "bad", "last_run_failed_count": -2,
                                  "channels_total": 5, "channels_checked": 22}, "downloading")
            self.assertIn("За текущий запуск: <b>0</b>", report)
            self.assertIn("5 / 5", report)
            self.assertNotIn("Ошибок: -2", report)

    def test_duration_and_translations_for_all_languages(self):
        for language, translations in OVERVIEW_STATISTICS_TRANSLATIONS.items():
            with self.subTest(language=language):
                self.reader.language = language
                for key in translations:
                    self.assertEqual(ui_text(language, key), translations[key])
                duration = format_elapsed_time(language, 5400, ago=False)
                self.assertTrue(duration)
                self.assertNotEqual(duration, format_elapsed_time(language, 5400))
                self.assertIn(translations["report.running"], self.render({}, "searching"))
        self.assertEqual(format_elapsed_time("ru", 5400, ago=False), "1 час 30 минут")
        self.assertEqual(format_elapsed_time("ru", 59, ago=False), "меньше минуты")

    @patch("tray_launcher.time.time", return_value=1800000000)
    def test_launcher_resets_live_counts_before_downloader_starts(self, clock):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            launcher = SimpleNamespace(status_file=root / "status.json", channels_file=root / "channels.txt")
            launcher.channels_file.write_text("https://youtube.com/@one\n# comment\nhttps://youtube.com/@two\n")
            launcher.status_file.write_text(json.dumps({"last_run_new_count": 99, "last_run_videos": 99,
                                                       "last_run_failed_count": 4, "last_run_stopped": True,
                                                       "last_run_completed_at": clock.return_value - 60}))
            TrayLauncher.reset_status_for_new_run(launcher)
            status = json.loads(launcher.status_file.read_text())
            self.assertEqual(status["run_started_at"], clock.return_value)
            self.assertEqual(status["last_run_new_count"], 0)
            self.assertEqual(status["last_run_videos"], 0)
            self.assertEqual(status["last_run_failed_count"], 0)
            self.assertFalse(status["last_run_stopped"])
            self.assertIn("0 / 2", self.render(status, "searching"))


@unittest.skipIf(MainWindow is None, "PyQt5 desktop dependencies unavailable")
class TodayStatisticsCacheTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "details.jsonl"
        self.reader = SimpleNamespace(launcher=SimpleNamespace(archive_details_file=self.path))
        self.reader._valid_timestamp = lambda value: MainWindow._valid_timestamp(self.reader, value)

    def summary(self):
        return MainWindow._today_download_summary(self.reader)

    def write(self, entries):
        self.path.write_text("\n".join(json.dumps(entry) for entry in entries) + "\n", encoding="utf-8")

    def entry(self, video_id, type_name="videos", day=None):
        return {"video_id": video_id, "type": type_name, "downloaded_at": (day or time.strftime("%Y-%m-%d")) + " 12:00:00"}

    def test_reads_once_until_archive_changes_and_returns_copy(self):
        import tray_launcher
        self.write([self.entry("one"), self.entry("two", "shorts"), self.entry("one")])
        with patch("tray_launcher.read_text_for_display", wraps=tray_launcher.read_text_for_display) as read:
            first = self.summary()
            self.assertEqual(first["total"], 2)
            first["total"] = 999
            self.assertEqual(self.summary()["total"], 2)
            self.assertEqual(read.call_count, 1)
            with self.path.open("a") as stream:
                stream.write(json.dumps(self.entry("three", "queue")) + "\n")
            self.assertEqual(self.summary()["total"], 3)
            self.assertEqual(self.summary()["queue"], 1)
            self.assertEqual(read.call_count, 2)

    def test_same_size_replacement_invalidates_cache(self):
        self.write([self.entry("one")])
        self.assertEqual(self.summary()["total"], 1)
        original_mtime = self.path.stat().st_mtime_ns
        replacement = self.path.with_suffix(".tmp")
        replacement.write_text(self.path.read_text().replace("videos", "shorts"))
        os.utime(replacement, ns=(original_mtime, original_mtime))
        replacement.replace(self.path)
        self.assertEqual(self.summary()["shorts"], 1)
        self.assertEqual(self.summary()["videos"], 0)

    def test_midnight_recalculates_without_file_change(self):
        self.write([self.entry("one", day="2026-10-16"), self.entry("two", "queue", day="2026-10-17")])
        with patch("tray_launcher.time.strftime", return_value="2026-10-16"):
            self.assertEqual(self.summary()["videos"], 1)
            self.assertEqual(self.summary()["queue"], 0)
        with patch("tray_launcher.time.strftime", return_value="2026-10-17"):
            self.assertEqual(self.summary()["videos"], 0)
            self.assertEqual(self.summary()["queue"], 1)

    def test_delete_recreate_and_incomplete_json_are_safe(self):
        self.write([self.entry("one")])
        self.assertEqual(self.summary()["total"], 1)
        self.path.unlink()
        self.assertEqual(self.summary()["total"], 0)
        self.path.write_text('{"partial":')
        self.assertEqual(self.summary()["total"], 0)
        self.write([self.entry("two", "streams")])
        self.assertEqual(self.summary()["streams"], 1)


class DownloaderLiveStatisticsTests(unittest.TestCase):
    def test_status_exposes_only_completed_downloads_and_a_stable_start(self):
        from scripts.downloader import Downloader
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {"YTD_APP_DIR": str(root), "YTD_DATA_DIR": str(root), "YTD_CONFIG_DIR": str(root),
                   "YTD_TEMP_DIR": str(root / "temp"), "YTD_FINAL_DIR": str(root / "final")}
            with patch.dict(os.environ, env, clear=True):
                downloader = Downloader()
            downloader.state = "downloading"
            downloader.new_count = 99
            downloader.downloaded_counts.update(videos=2, shorts=1, queue=1)
            downloader.failed_count = 1
            downloader.write_status()
            status = json.loads(downloader.status_file.read_text())
            self.assertEqual(status["last_run_new_count"], 4)
            self.assertEqual(status["last_run_failed_count"], 1)
            self.assertGreater(status["run_started_at"], 0)
            downloader.write_status()
            self.assertEqual(status["run_started_at"], json.loads(downloader.status_file.read_text())["run_started_at"])


if __name__ == "__main__":
    unittest.main()
