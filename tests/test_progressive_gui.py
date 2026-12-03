"""Isolated Qt wiring check; no real profile, network or global hotkeys."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("PyQt5"), "PyQt5 required")
class ProgressiveGuiTests(unittest.TestCase):
    def test_thumbnail_loading_play_and_stale_or_unsupported_states(self):
        # TrayLauncher owns a QApplication. Run separately from other Qt suites,
        # which may already own one, to avoid two native application instances.
        if os.environ.get("YTD_PROGRESSIVE_GUI_TEST_CHILD") != "1":
            env = dict(os.environ, YTD_PROGRESSIVE_GUI_TEST_CHILD="1", QT_QPA_PLATFORM=os.environ.get("YTD_TEST_QPA", "offscreen"))
            child = subprocess.run([sys.executable, "-m", "unittest", "tests.test_progressive_gui"],
                                   cwd=Path(__file__).resolve().parents[1], env=env,
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
            return
        from scripts.progressive_session import atomic_json
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = {"QT_QPA_PLATFORM": os.environ.get("YTD_TEST_QPA", "offscreen"), "YTD_DATA_DIR": str(root / "data"), "YTD_CONFIG_DIR": str(root / "config"),
                   "YTD_CACHE_DIR": str(root / "cache"), "YTD_SETTINGS_FILE": str(root / "settings.json"), "YTD_TEMP_DIR": str(root / "temp"),
                   "YTD_FINAL_DIR": str(root / "final"), "YTD_ENV_FILE": str(root / "config" / ".env"),
                   "YTD_SKIP_USAGE_RULES": "1", "YTD_SKIP_CHANNEL_METADATA": "1", "YTD_PROGRESSIVE_PLAYBACK": "1"}
            with patch.dict(os.environ, env):
                from tray_launcher import TrayLauncher, MainWindow
                with (patch.object(TrayLauncher, "setup_global_hotkey"), patch.object(TrayLauncher, "cleanup_cache"),
                      patch.object(MainWindow, "set_autostart_enabled")):
                    launcher = TrayLauncher()
                    launcher.app_settings["progressive_playback"] = True
                    window = MainWindow(launcher)
                    try:
                        self.assertTrue(hasattr(window, "open_progressive_playback"))
                        self.assertEqual(launcher.script_environment()["YTD_PROGRESSIVE_PLAYBACK"], "1")
                        if os.name == "nt":
                            self.assertTrue(hasattr(window, "foxicmp_edition_combo"))
                            window.foxicmp_edition_combo.setCurrentIndex(window.foxicmp_edition_combo.findData("classic"))
                            self.assertEqual(launcher.script_environment()["YTD_FOXICMP_EDITION"], "classic")
                            window.foxicmp_edition_combo.setCurrentIndex(window.foxicmp_edition_combo.findData("qt"))
                            self.assertEqual(launcher.script_environment()["YTD_FOXICMP_EDITION"], "qt")
                            window.foxicmp_edition_combo.setCurrentIndex(0)
                        self.assertIsNotNone(window.overview_video_url_input)
                        self.assertIsNotNone(window.overview_download_video_button)
                        self.assertIsNotNone(window.overview_add_video_button)
                        launcher.status_file.parent.mkdir(parents=True, exist_ok=True)
                        atomic_json(launcher.status_file, {"foxicmp_manifest": str(root / "missing-session.json"), "foxicmp_ready": True})
                        with patch("tray_launcher.subprocess.Popen") as launch:
                            window.refresh_overview()
                        launch.assert_not_called()
                        window._refresh_foxicmp_preview({}, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "loading")
                        self.assertFalse(window.preview_overlay.isEnabled())
                        self.assertTrue(window.preview_overlay.animation.isActive())
                        from scripts.foxicmp_preview import WriterSession, PreviewBroker, save_metadata
                        session = WriterSession(launcher.temp_dir / "foxicmp-sessions" / ("a" * 32),
                                                ["video.mp4", "audio.mp4"], [10, 10], 10000000)
                        for track in session.document["tracks"].values():
                            (session.root / track["path"]).write_bytes(b"0123456789")
                            track.update(initializationReady=True, fragmented=True, availablePrefixBytes=5)
                        session.publish()
                        save_metadata(session.root, {"title": "Preview test"})
                        broker = PreviewBroker(session.path, 0, "/missing/player", buffer_check=lambda *args: True)
                        broker.tick()
                        status = {"foxicmp_manifest": str(session.path)}
                        window._refresh_foxicmp_preview(status, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "ready")
                        self.assertTrue(window.preview_overlay.isEnabled())
                        self.assertEqual(window.preview_overlay.parentWidget(), window.overview_video_image)
                        self.assertEqual(window.preview_overlay.geometry().center().x(), window.overview_video_image.rect().center().x())
                        launcher.is_running = True
                        atomic_json(launcher.status_file, {**status, "state": "downloading", "video_title": "Actual download"})
                        window.show()
                        launcher.app.processEvents()
                        window.refresh_overview()
                        self.assertTrue(window.overview_video_image.isVisible())
                        self.assertTrue(window.preview_overlay.isVisible())
                        self.assertEqual(window.preview_overlay.mode, "ready")
                        with patch("tray_launcher.subprocess.Popen") as launch:
                            window.preview_overlay.click()
                        launch.assert_not_called()  # The GUI only writes a local request, never blocks on player startup.
                        self.assertTrue((session.root / "play-request.json").exists())
                        self.assertEqual(window.preview_overlay.mode, "opening")
                        broker.status("playing")
                        window._refresh_foxicmp_preview(status, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "playing")
                        self.assertFalse(window.preview_overlay.isEnabled())
                        broker.status("ready", True)
                        window._refresh_foxicmp_preview(status, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "ready")
                        self.assertTrue(window.preview_overlay.isEnabled())
                        broker.status("unsupported")
                        window._refresh_foxicmp_preview(status, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "unavailable")
                        self.assertFalse(window.preview_overlay.isHidden())
                        self.assertFalse(window.preview_overlay.isEnabled())
                        self.assertEqual(window._foxicmp_manifest, "")
                        window._refresh_foxicmp_preview({"foxicmp_reason": "Unsupported codec"}, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "unavailable")
                        self.assertIn("Unsupported codec", window.preview_overlay.toolTip())
                        window._refresh_foxicmp_preview({"foxicmp_manifest": str(root / "pending-session.json")}, "downloading")
                        self.assertEqual(window.preview_overlay.mode, "loading")
                        window._refresh_foxicmp_preview(status, "sleep")
                        self.assertEqual(window.preview_overlay.mode, "hidden")
                        self.assertFalse(window.preview_overlay.animation.isActive())
                        if os.environ.get("YTD_QA_SCREENSHOT"):
                            broker.status("ready", True)
                            window._refresh_foxicmp_preview(status, "downloading")
                            window.show()
                            launcher.app.processEvents()
                            launcher.timer.stop()
                            window.log_timer.stop()
                            window._refresh_foxicmp_preview(status, "downloading")
                            window.preview_overlay.repaint()
                            self.assertEqual(window.preview_overlay.mode, "ready")
                            self.assertFalse(window.preview_overlay.isHidden())
                            self.assertTrue(window.preview_overlay.isVisible())
                            window.preview_overlay.grab().save("/tmp/yth-foxicmp-control.png")
                            window.grab().save(os.environ["YTD_QA_SCREENSHOT"])
                            window.overview_video_image.grab().save("/tmp/yth-foxicmp-thumbnail-play.png")
                            window.preview_overlay.set_mode("loading", window.tr("foxicmp.loading"))
                            window.preview_overlay.repaint()
                            window.grab().save(os.environ["YTD_QA_SCREENSHOT"].replace(".png", "-loading.png"))
                            window.overview_video_image.grab().save("/tmp/yth-foxicmp-thumbnail-loading.png")
                        launcher.is_running = False
                    finally:
                        window.close()
                        launcher.timer.stop()
                        launcher.schedule_timer.stop()
                        launcher.clipboard_timer.stop()
                        launcher.app.quit()


if __name__ == "__main__":
    unittest.main()
