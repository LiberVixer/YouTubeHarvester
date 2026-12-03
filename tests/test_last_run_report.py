import unittest
from types import SimpleNamespace
from unittest.mock import patch

try:
    from tray_launcher import MainWindow, format_elapsed_time, ui_text
except ImportError:
    MainWindow = None


@unittest.skipIf(MainWindow is None, "PyQt5 desktop dependencies unavailable")
class LastRunReportTests(unittest.TestCase):
    def test_russian_minutes_and_plural_boundaries(self):
        for minutes, expected in [
            (1, "1 минуту назад"), (2, "2 минуты назад"),
            (5, "5 минут назад"), (10, "10 минут назад"),
            (11, "11 минут назад"), (14, "14 минут назад"),
            (21, "21 минуту назад"), (22, "22 минуты назад"),
        ]:
            with self.subTest(minutes=minutes):
                self.assertEqual(format_elapsed_time("ru", minutes * 60), expected)

    def test_hours_days_and_zero_components(self):
        for seconds, expected in [
            (3600, "1 час назад"), (5400, "1 час 30 минут назад"),
            (7200, "2 часа назад"), (18000, "5 часов назад"),
            (86400, "1 день назад"), (90060, "1 день 1 час 1 минуту назад"),
            (22 * 86400, "22 дня назад"),
        ]:
            with self.subTest(seconds=seconds):
                self.assertEqual(format_elapsed_time("ru", seconds), expected)

    def test_minute_precision_and_clock_skew(self):
        for seconds in (-60, 0, 59):
            self.assertEqual(format_elapsed_time("ru", seconds), "только что")
        self.assertEqual(format_elapsed_time("ru-RU", 659), "10 минут назад")

    def test_all_desktop_languages_and_fallback(self):
        for language in ("en", "ru", "uk", "be", "fr", "es", "hi", "zh", "ja", "ar"):
            with self.subTest(language=language):
                text = format_elapsed_time(language, 5400)
                self.assertTrue(text)
                self.assertNotIn("time.", text)
                self.assertNotIn("{value}", text)
        self.assertEqual(format_elapsed_time("unknown", 5400), "1 hour 30 minutes ago")

    @patch("tray_launcher.time.time", return_value=1800000000)
    def test_report_preserves_date_and_updates_elapsed_time(self, clock):
        reader = SimpleNamespace(
            language="ru",
            tr=lambda key, **values: ui_text("ru", key, **values),
            _valid_timestamp=lambda value: MainWindow._valid_timestamp(reader, value),
            _emoji_html=lambda value: value,
            _html_text=lambda value: value,
            _today_download_summary=lambda: {"total": 0, "videos": 0, "shorts": 0, "streams": 0, "queue": 0},
        )
        status = {"last_run_completed_at": clock.return_value - 600}
        first = MainWindow._overview_statistics_html(reader, status).split("<br>")[0]
        self.assertIn("Последняя проверка завершена", first)
        self.assertRegex(first, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")
        self.assertIn("(10 минут назад)", first)
        clock.return_value += 60
        self.assertIn("(11 минут назад)", MainWindow._overview_statistics_html(reader, status))
        status["last_run_stopped"] = True
        self.assertIn("Последняя проверка остановлена", MainWindow._overview_statistics_html(reader, status))
        self.assertIn("Проверка ещё не запускалась", MainWindow._overview_statistics_html(reader, {}))


if __name__ == "__main__":
    unittest.main()
