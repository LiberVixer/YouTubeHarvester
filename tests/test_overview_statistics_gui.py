"""Exercise the real overview with an isolated profile and no downloads."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("PyQt5"), "PyQt5 required")
class OverviewStatisticsGuiTests(unittest.TestCase):
    def test_live_updates_and_labels_fit_in_all_languages(self):
        if os.environ.get("YTD_STATISTICS_GUI_TEST_CHILD") != "1":
            environment = dict(os.environ, YTD_STATISTICS_GUI_TEST_CHILD="1",
                               QT_QPA_PLATFORM="windows" if os.name == "nt" else "offscreen")
            result = subprocess.run([sys.executable, "-m", "unittest", "tests.test_overview_statistics_gui"],
                                    cwd=Path(__file__).resolve().parents[1], env=environment,
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            environment = {f"YTD_{key}": str(root / value) for key, value in {
                "DATA_DIR": "data", "CONFIG_DIR": "config", "CACHE_DIR": "cache",
                "SETTINGS_FILE": "settings.json", "TEMP_DIR": "temp", "FINAL_DIR": "final",
                "ENV_FILE": "config/.env", "LOCK_DIR": "locks",
            }.items()}
            environment.update(YTD_SKIP_USAGE_RULES="1", YTD_SKIP_CHANNEL_METADATA="1")
            with patch.dict(os.environ, environment):
                from tray_launcher import MainWindow, TrayLauncher
                with patch.object(TrayLauncher, "setup_global_hotkey"), patch.object(TrayLauncher, "cleanup_cache"):
                    launcher = TrayLauncher()
                    window = MainWindow(launcher)
                    launcher.main_window = window
                    try:
                        launcher.log_file.parent.mkdir(parents=True, exist_ok=True)
                        launcher.log_file.write_text("ERROR: must not appear in statistics\n")
                        window.show()
                        status = {
                            "run_started_at": int(time.time()) - 300,
                            "last_run_new_count": 3, "last_run_videos": 2, "last_run_shorts": 1,
                            "last_run_queue": 0, "last_run_streams": 0, "last_run_failed_count": 1,
                            "channels_checked": 7, "channels_total": 22,
                            "last_run_channels_checked": 7, "last_run_channels_total": 22,
                            "video_title": "Current video", "download_stage": "video", "download_percent": "42.5",
                        }
                        for language in ("ru", "en", "uk", "be", "fr", "es", "hi", "zh", "ja", "ar"):
                            window.ui_settings["language"] = language
                            window.apply_language()
                            for state in ("searching", "downloading", "stopping", "sleep"):
                                with self.subTest(language=language, state=state):
                                    launcher.is_running = state != "sleep"
                                    status.update(state=state, last_run_completed_at=0 if launcher.is_running else int(time.time()))
                                    launcher.status_file.write_text(json.dumps(status))
                                    launcher.check_process_status()
                                    launcher.app.processEvents()
                                    label = window.overview_events_label
                                    self.assertNotIn("must not appear", label.text())
                                    self.assertIn("7 / 22", label.text())
                                    self.assertLessEqual(label.heightForWidth(label.width()), label.height())
                                    self.assertLess(label.geometry().bottom(), label.parentWidget().height())
                        launcher.is_running = True
                        status.update(state="downloading", last_run_new_count=4, last_run_videos=3, channels_checked=8)
                        launcher.status_file.write_text(json.dumps(status))
                        launcher.check_process_status()
                        self.assertIn("<b>4</b>", window.overview_events_label.text())
                        self.assertIn("8 / 22", window.overview_events_label.text())
                        for language in ("ru", "en", "uk", "be", "fr", "es", "hi", "zh", "ja", "ar"):
                            window.ui_settings["language"] = language
                            window.apply_language()
                            status.update(state="searching", network_waiting=True)
                            launcher.status_file.write_text(json.dumps(status))
                            launcher.check_process_status()
                            launcher.app.processEvents()
                            self.assertIn(window.tr("state.waiting_network"), window.overview_events_label.text())
                            self.assertEqual(window.overview_activity_bar.maximum(), 0)
                            label = window.overview_events_label
                            self.assertLessEqual(label.heightForWidth(label.width()), label.height())
                            if language == "ru" and os.environ.get("YTD_NETWORK_QA_SCREENSHOT"):
                                window.grab().save(os.environ["YTD_NETWORK_QA_SCREENSHOT"])
                        status.update(network_waiting=False)
                        launcher.status_file.write_text(json.dumps(status))
                        launcher.check_process_status()
                        self.assertEqual(window.overview_activity_bar.maximum(), 22)
                    finally:
                        launcher.is_running = False
                        window.close()
                        for timer in (launcher.timer, launcher.schedule_timer, launcher.clipboard_timer):
                            timer.stop()
                        launcher.app.quit()


if __name__ == "__main__":
    unittest.main()
