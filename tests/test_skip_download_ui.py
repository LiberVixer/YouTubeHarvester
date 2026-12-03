import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class SkipDialogTests(unittest.TestCase):
    def test_dialog_choices_and_stale_target(self):
        code = r'''
import json, os, tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QMessageBox
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    env = {"YTD_" + k: str(root / v) for k, v in {
        "DATA_DIR":"data", "CONFIG_DIR":"config", "CACHE_DIR":"cache",
        "SETTINGS_FILE":"settings.json", "TEMP_DIR":"temp", "FINAL_DIR":"final",
        "ENV_FILE":"config/.env", "LOCK_DIR":"locks"}.items()}
    env.update(YTD_SKIP_USAGE_RULES="1", YTD_SKIP_CHANNEL_METADATA="1")
    with patch.dict(os.environ, env):
        from tray_launcher import TrayLauncher, MainWindow
        with patch.object(TrayLauncher, "setup_global_hotkey"), patch.object(TrayLauncher, "cleanup_cache"):
            launcher = TrayLauncher()
            window = MainWindow(launcher)
            launcher.is_running = True
            status = {"download_stage":"video", "active_media":{"id":"abc", "source":"youtube", "token":"one"}}
            window.read_status = lambda: status
            window.show()
            window._refresh_overview_progress(status, "downloading")
            launcher.app.processEvents()
            button = window.skip_video_button
            label = window.overview_progress_header_label
            assert button.parentWidget() != window.overview_video_image
            assert button.x() + button.width() <= label.x()
            assert button.text() == "" and not button.icon().isNull()
            assert "transparent" in button.styleSheet()
            window.overview_video_image.parentWidget().grab().save("/tmp/yth-skip-button-panel.png")
            request = launcher.data_dir / "skip-request.json"
            for key, expected in [("skip.later","later"),("skip.archive","archive"),("button.cancel",None)]:
                request.unlink(missing_ok=True)
                launcher.is_running = True
                QTimer.singleShot(20, lambda k=key: next(b for b in launcher.app.activeModalWidget().buttons() if b.text() == window.tr(k)).click())
                window.skip_current_video()
                if expected:
                    assert json.loads(request.read_text())["mode"] == expected
                else:
                    assert not request.exists()
            for language in ("ru", "en", "uk", "be", "fr", "es", "hi", "zh", "ja", "ar"):
                window.ui_settings["language"] = language
                window.apply_language()
                launcher.is_running = True
                def check_dialog():
                    dialog = launcher.app.activeModalWidget()
                    assert dialog.width() < 760, (language, dialog.width())
                    if language == "ru":
                        dialog.grab().save("/tmp/yth-skip-dialog.png")
                    next(b for b in dialog.buttons() if b.text() == window.tr("button.cancel")).click()
                QTimer.singleShot(20, check_dialog)
                window.skip_current_video()
            def stale():
                status["active_media"] = {"id":"next", "source":"youtube", "token":"two"}
                next(b for b in launcher.app.activeModalWidget().buttons() if b.text() == window.tr("skip.later")).click()
            launcher.is_running = True
            QTimer.singleShot(20, stale)
            window.skip_current_video()
            assert not request.exists()
            window.close()
'''
        result = subprocess.run([sys.executable, '-c', code], env=dict(os.environ, QT_QPA_PLATFORM='windows' if os.name == 'nt' else 'offscreen'),
                                text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
