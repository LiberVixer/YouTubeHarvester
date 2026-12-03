import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts.fetch_foxicmp import stage


class FetchPlayerTests(unittest.TestCase):
    def exercise(self, entries, *, bad_archive=False, bad_executable=False):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            archive = root / "player.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                for path, data in entries:
                    entry = zipfile.ZipInfo()
                    entry.filename = path
                    entry.orig_filename = path
                    bundle.writestr(entry, data)
            lock = {
                "version": "test",
                "windows": {
                    "sha256": "0" * 64
                    if bad_archive
                    else hashlib.sha256(archive.read_bytes()).hexdigest(),
                    "executable": "FoxicMP64.exe",
                    "executableSha256": hashlib.sha256(
                        b"wrong" if bad_executable else b"player"
                    ).hexdigest(),
                },
            }
            output = root / "output"
            with patch("scripts.fetch_foxicmp.load_lock", return_value=lock):
                stage("windows", output, archive)
                result = {
                    p.relative_to(output).as_posix(): p.read_bytes()
                    for p in output.rglob("*")
                    if p.is_file()
                }
                with self.assertRaises(FileExistsError):
                    stage("windows", output, archive)
            return result

    def test_hash_pinned_player_without_personal_profile(self):
        result = self.exercise(
            [
                ("portable/FoxicMP64.exe", b"player"),
                ("portable/Filters/codec.dll", b"codec"),
                ("portable/LICENSE.txt", b"license"),
                ("portable/FoxicMP64.ini", b"private"),
                ("portable/history.mpc_lst", b"private"),
                ("portable/play.mpcpl", b"private"),
            ]
        )
        self.assertEqual(
            result,
            {
                "FoxicMP64.exe": b"player",
                "Filters/codec.dll": b"codec",
                "LICENSE.txt": b"license",
            },
        )

    def test_wrong_archive_or_executable_hash_is_rejected(self):
        for kwargs in ({"bad_archive": True}, {"bad_executable": True}):
            with self.subTest(**kwargs), self.assertRaises(ValueError):
                self.exercise([("FoxicMP64.exe", b"player")], **kwargs)

    def test_unsafe_path_is_rejected(self):
        for name in ("../escape", "/absolute", "C:/escape", "a\\escape"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.exercise([("FoxicMP64.exe", b"player"), (name, b"bad")])

    def test_case_collisions_and_multiple_players_are_rejected(self):
        for entries in (
            [
                ("FoxicMP64.exe", b"player"),
                ("Filters/a.dll", b"a"),
                ("Filters/A.dll", b"b"),
            ],
            [("a/FoxicMP64.exe", b"player"), ("b/FoxicMP64.exe", b"player")],
        ):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.exercise(entries)
