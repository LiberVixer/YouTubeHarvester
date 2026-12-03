import unittest
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from scripts.foxicmp_profiles import audio_codec, container, select_profile, video_codec
from tests.harvester_format_matrix import CASES, formats


class InstalledFormatCasesTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows acceptance entry points")
    def test_windows_qt_is_rejected_before_creating_a_work_directory(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary) / "must-not-be-created"
            for script, options in (
                ("run_harvester_format_matrix.py", ["--editions", "qt"]),
                ("run_harvester_format_matrix.py", ["--editions", "classic", "--hide-player-once"]),
                ("run_harvester_installed_acceptance.py", ["--edition", "qt", "--harvester", "unused.exe", "--player", "unused.exe"]),
            ):
                with self.subTest(script=script, options=options):
                    result = subprocess.run([sys.executable, str(source / "tests" / script),
                        "--fixtures", temporary, "--work", str(work), *options],
                        capture_output=True, text=True, timeout=15)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("error:", result.stderr)
                    self.assertFalse(work.exists())

    def test_matrix_has_eight_separate_and_four_muxed_cases(self):
        self.assertEqual(len(CASES), 12)
        self.assertEqual(sum(len(rows) == 2 for rows in CASES.values()), 8)
        self.assertEqual(sum(len(rows) == 1 for rows in CASES.values()), 4)

    def test_metadata_is_loopback_only_and_tracks_are_explicit(self):
        for case, rows in CASES.items():
            with self.subTest(case=case):
                metadata = formats(case, "http://127.0.0.1:12345")
                self.assertEqual(len(metadata), len(rows))
                self.assertEqual(len({f["format_id"] for f in metadata}), len(rows))
                for item, row in zip(metadata, rows):
                    self.assertEqual(item["url"], "http://127.0.0.1:12345/" + row[0])
                    self.assertEqual(item["protocol"], "http")
                    self.assertIsNotNone(container(item["ext"]))
                if len(rows) == 2:
                    self.assertEqual(metadata[0]["acodec"], "none")
                    self.assertEqual(metadata[1]["vcodec"], "none")

    def test_each_case_has_a_representable_harvester_profile(self):
        for case in CASES:
            with self.subTest(case=case):
                selected = formats(case, "http://127.0.0.1:12345")
                video = video_codec(selected[0]["vcodec"])
                audio = audio_codec(selected[-1]["acodec"])
                if len(selected) == 2:
                    vc, ac = container(selected[0]["ext"]), container(selected[1]["ext"])
                    profile = "separate-" + (vc if vc == ac else vc + "-" + ac) + "-" + video + "-" + audio
                    info = {"duration": 30, "requested_formats": selected}
                else:
                    profile = "growing-muxed-" + container(selected[0]["ext"]) + "-" + video + "-" + audio
                    info = {"duration": 30, **selected[0]}
                caps = {"playbackSchemaVersions": [2], "readerLeaseProtocol": 1,
                        "schema2Playback": {"integrity": {"algorithm": "sha256"}, "profiles": [profile]}}
                plan = select_profile(info, {}, caps)
                self.assertIsNotNone(plan)
                self.assertEqual(plan["muxed"], len(selected) == 1)


if __name__ == "__main__":
    unittest.main()
