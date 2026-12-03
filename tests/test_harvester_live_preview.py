import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.foxicmp_windows import writer_termination_script
from tests.run_harvester_live_preview import (
    release_reader_verified,
    script_process,
    verify_playback_metadata,
)
from tests.summarize_foxicmp_live import functional_passed


class LivePreviewHarnessTests(unittest.TestCase):
    def test_durable_release_is_bound_to_exact_reader(self):
        import json
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            client = Mock()
            client.release_reader.side_effect = RuntimeError("Receipt was retired")
            receipt = {
                "released": True,
                "reader": {
                    "readerId": "expected",
                    "released": True,
                    "filesClosed": True,
                },
            }
            (root / "release.json").write_text(json.dumps(receipt))
            self.assertTrue(
                release_reader_verified(client, "expected", root)["reader"][
                    "filesClosed"
                ]
            )
            with self.assertRaises(RuntimeError):
                release_reader_verified(client, "other", root)
            receipt["reader"]["filesClosed"] = False
            (root / "release.json").write_text(json.dumps(receipt))
            with self.assertRaises(RuntimeError):
                release_reader_verified(client, "expected", root)

    def test_external_input_does_not_become_clean_acceptance(self):
        row = {
            "passed": False,
            "functionalPassed": True,
            "externalInputUnchanged": False,
        }
        self.assertTrue(functional_passed(row))
        self.assertFalse(row["passed"])
        self.assertFalse(functional_passed({**row, "functionalPassed": False}))

    def test_legacy_functional_audit_requires_release_and_completion(self):
        stages = {
            "playing-before-complete": {"state": "playing", "complete": False},
            "waiting-without-data": {"state": "buffering"},
            "resumed-with-data": {"state": "playing"},
            "writer-complete": {"complete": True},
            "complete-filesClosed": {"reader": {"filesClosed": True}},
        }
        row = {
            "mode": "complete",
            "passed": False,
            "backendExitCode": 0,
            "playerExitCode": 0,
            "audioRms": 100,
            "nativeCaptureColors": 50,
            "finalMedia": {"probe": {"streams": [{"codec_type": "video"}]}},
            "steps": [{"stage": stage, "api": api} for stage, api in stages.items()],
        }
        self.assertTrue(functional_passed(row))
        self.assertFalse(functional_passed({**row, "error": "writer failed"}))
        row["steps"][-1]["api"]["reader"]["filesClosed"] = False
        self.assertFalse(functional_passed(row))

    def test_source_subtitles_and_chapters_must_reach_the_player(self):
        chapter = {"start100ns": "0", "end100ns": "10000000", "title": "Intro"}
        status = {
            "appliedMetadata": {"chapters": [{"time": "0", "title": "Intro"}]},
            "loadedSubtitleCount": 1,
            "subtitleTracks": [{"id": "subtitle-0", "loaded": True, "error": ""}],
        }
        metadata = {"chapters": [chapter]}
        auxiliary = {"tracks": [{"id": "subtitle-0"}]}
        verify_playback_metadata(status, metadata, auxiliary)
        for bad in (
            {**status, "loadedSubtitleCount": 0},
            {**status, "subtitleTracks": [{"loaded": False}]},
            {**status, "appliedMetadata": {"chapters": []}},
        ):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                verify_playback_metadata(bad, metadata, auxiliary)

    def test_only_explicit_ytdlp_pyz_is_adapted(self):
        from scripts.progressive_download import progressive_arguments

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "yt-dlp.pyz"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("__main__.py", "")
                archive.writestr("yt_dlp/__init__.py", "")
                archive.writestr("yt_dlp/version.py", "")
            self.assertEqual(
                progressive_arguments(["python.exe", str(path), "-f", "134+140"]),
                ["-f", "134+140"],
            )
            unknown = Path(temp) / "custom-wrapper.pyz"
            path.rename(unknown)
            self.assertIsNone(
                progressive_arguments(["python.exe", str(unknown), "-f", "134+140"])
            )

    def test_windows_launcher_stub_is_not_selected_as_the_writer(self):
        path = Path("progressive_download.py")
        rows = [
            {"pid": 10, "ppid": 1, "args": ["python", str(path)]},
            {"pid": 20, "ppid": 10, "args": ["python", str(path)]},
            {"pid": 30, "ppid": 20, "args": ["python", str(path), "--v2-provider"]},
        ]
        self.assertEqual(script_process(rows, path), 20)

    def test_installed_helpers_are_identified_without_importing_source_gui(self):
        rows = [
            {
                "pid": 10,
                "ppid": 1,
                "args": ["Harvester.exe", "--run-script", "downloader.py"],
            },
            {
                "pid": 20,
                "ppid": 10,
                "args": ["Harvester.exe", "--run-script", "progressive_download.py"],
            },
            {
                "pid": 30,
                "ppid": 20,
                "args": [
                    "Harvester.exe",
                    "--run-script",
                    "progressive_download.py",
                    "--v2-provider",
                ],
            },
        ]
        self.assertEqual(
            script_process(rows, Path("installed/scripts/downloader.py")), 10
        )
        self.assertEqual(
            script_process(rows, Path("installed/scripts/progressive_download.py")), 20
        )

    def test_termination_scopes_brokers_and_checks_process_birth(self):
        script = writer_termination_script(123)
        self.assertIn("$owned.Add(123)", script)
        self.assertIn("-match '--v2-provider'", script)
        self.assertIn("$keep.Contains([int]$p.ParentProcessId)", script)
        self.assertIn("$now.CreationDate -eq $p.CreationDate", script)
        for bad in (0, -1, "123; exit", True):
            with self.subTest(pid=bad), self.assertRaises(ValueError):
                writer_termination_script(bad)
