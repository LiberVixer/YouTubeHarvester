import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    from PyQt5.QtWidgets import QApplication, QMainWindow
    from tray_launcher import AddQueueListDialog, MainWindow
except ImportError:
    MainWindow = None


@unittest.skipIf(MainWindow is None, "PyQt5 required")
class QueueBatchUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["queue-tests", "-platform", "offscreen"])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.window = MainWindow.__new__(MainWindow)
        QMainWindow.__init__(self.window)
        self.window.language = "ru"
        self.window.launcher = SimpleNamespace(is_running=False, queue_file=root / "queue.txt",
                                              archive_file=root / "archive.txt", archive_details_file=root / "details.jsonl")
        self.window.archive_window = None
        self.window.refresh_queue = Mock()
        self.window.refresh_overview = Mock()
        self.dialog = AddQueueListDialog(self.window)
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.dialog.deleteLater)
        self.lock = Mock()
        self.lock.acquire.return_value = True
        patcher = patch("tray_launcher.SingleInstanceLock", return_value=self.lock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_add_valid_lines_and_keep_only_errors_with_original_numbers(self):
        self.dialog.input.setPlainText("https://youtu.be/aaaaaaaaaaa\n\nwrong\nhttps://youtu.be/bbbbbbbbbbb")
        self.dialog.submit_button.click()
        self.assertEqual(self.dialog.input.toPlainText(), "wrong")
        self.assertIn('Строка "3": ошибка добавления', self.dialog.report.toPlainText())
        self.assertIn("Добавлено: 2", self.dialog.report.toPlainText())
        self.window.refresh_queue.assert_called_once()

    def test_checkbox_clears_archive_and_submit_disables_after_success(self):
        launcher = self.window.launcher
        launcher.archive_file.write_text("youtube aaaaaaaaaaa\n")
        self.assertFalse(self.dialog.redownload.isChecked())
        self.dialog.redownload.setChecked(True)
        self.dialog.input.setPlainText("https://youtu.be/aaaaaaaaaaa")
        self.dialog.submit_button.click()
        self.assertEqual(launcher.archive_file.read_text(), "")
        self.assertIn("Подготовлено к повторному скачиванию: 1", self.dialog.report.toPlainText())
        self.assertFalse(self.dialog.submit_button.isEnabled())

    def test_busy_or_external_downloader_keeps_input_and_archive(self):
        for local_running in (True, False):
            with self.subTest(local_running=local_running):
                self.window.launcher.is_running = local_running
                self.lock.acquire.return_value = False
                self.dialog.input.setPlainText("https://youtu.be/aaaaaaaaaaa")
                with patch("tray_launcher.QMessageBox.warning") as warning:
                    self.dialog.submit_button.click()
                warning.assert_called_once()
                self.assertEqual(self.dialog.input.toPlainText(), "https://youtu.be/aaaaaaaaaaa")
                self.assertFalse(self.window.launcher.queue_file.exists())

    def test_save_failure_keeps_all_input_for_retry(self):
        self.dialog.input.setPlainText("https://youtu.be/aaaaaaaaaaa\nwrong")
        with patch("tray_launcher.add_queue_batch", side_effect=OSError("read only")), patch("tray_launcher.QMessageBox.warning") as warning:
            self.dialog.submit_button.click()
        warning.assert_called_once()
        self.assertEqual(self.dialog.input.toPlainText(), "https://youtu.be/aaaaaaaaaaa\nwrong")
        self.assertTrue(self.dialog.submit_button.isEnabled())

    def test_long_labels_fit_at_minimum_size_in_every_language(self):
        for language in ("en", "ru", "uk", "be", "fr", "es", "hi", "zh", "ja", "ar"):
            self.window.language = language
            dialog = AddQueueListDialog(self.window)
            dialog.resize(460, 360)
            dialog.show()
            self.app.processEvents()
            with self.subTest(language=language):
                self.assertGreaterEqual(dialog.submit_button.width(), dialog.submit_button.sizeHint().width())
                self.assertGreaterEqual(dialog.redownload.width(), dialog.redownload.sizeHint().width())
                self.assertLessEqual(dialog.submit_button.geometry().right(), dialog.width())
            dialog.close()
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
