import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from verify_controlled_build import verify


class VerifyControlledBuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.folder = self.root / "artifact"
        self.locks = self.root / "locks"
        self.folder.mkdir()
        self.locks.mkdir()
        self.lock = {"architectures": {"x86": "i686"}, "targets": ["ffmpeg", "python-pycryptodomex"]}
        self.extensions = {"mutagenVersion": "1.48.1", "mutagenSourceSha256": self.digest(b"mutagen")}
        self.package = b"package bytes"
        self.name = "packages/ffmpeg_9.1_i686.deb"
        self.archive_entries = [(self.name, self.package, tarfile.REGTYPE)]
        files = {"runtime-build-lock.json": json.dumps(self.lock).encode(),
                 "python-extensions-lock.json": json.dumps(self.extensions).encode(),
                 "BUILD-COMPONENT.json": json.dumps({"component": "runtime", "recipeSet": "candidate-test",
                                                     "targets": self.lock["targets"]}).encode(),
                 "build-exit-code.txt": b"0\n", "termux-update.patch": b"patch",
                 "termux-runtime.patch": b"base patch", "termux-recipes.tar.gz": b"recipes",
                 "runtime-source-worktrees.tar.gz": b"sources", "mutagen-1.48.1.tar.gz": b"mutagen",
                 "build.log": b"termux - build of 'ffmpeg' done\ntermux - build of 'ffmpeg' done\n"
                              b"termux - build of 'python-pycryptodomex' done\n"}
        for name, data in files.items():
            (self.folder / name).write_bytes(data)
        for name in ("runtime-build-lock.json", "python-extensions-lock.json", "termux-update.patch"):
            (self.locks / name).write_bytes(files[name])
        self.refresh()

    @staticmethod
    def digest(data):
        return hashlib.sha256(data).hexdigest()

    def refresh(self):
        with tarfile.open(self.folder / "runtime-packages.tar.gz", "w:gz") as archive:
            for name, data, kind in self.archive_entries:
                member = tarfile.TarInfo(name)
                member.type = kind
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data) if member.isfile() else None)
        entries = [{"file": p.name, "bytes": p.stat().st_size, "sha256": self.digest(p.read_bytes())}
                   for p in self.folder.iterdir() if p.name != "BUILD-INFO-runtime.json"]
        entries.append({"file": self.name, "bytes": len(self.package), "sha256": self.digest(self.package)})
        self.info = {"architecture": "i686", "applicationCommit": "expected-commit", "buildExitCode": 0,
                     "lock": self.lock, "files": entries}
        self.save_info()

    def save_info(self):
        (self.folder / "BUILD-INFO-runtime.json").write_text(json.dumps(self.info))

    def run_verify(self, **overrides):
        args = dict(folder=self.folder, arch="i686", commit="expected-commit",
                    native_locks=self.locks, recipe_set="candidate-test")
        return verify(**{**args, **overrides})

    def test_hashes_raw_packages_without_extraction_and_counts_unique_completions(self):
        result = self.run_verify()
        self.assertEqual(result["completedPackages"], 2)
        self.assertEqual(result["verifiedRawPackages"], 1)
        self.assertEqual(result["verifiedInventoryFiles"], len(self.info["files"]))
        self.assertFalse((self.folder / "packages").exists())
        self.assertFalse(result["androidExecutionVerified"])
        self.assertFalse(result["completeCorrespondingSourcesVerified"])
        self.assertFalse(result["publicReleaseReady"])

    def test_wrong_identity_lock_or_exit_code_rejected(self):
        for key, value in (("architecture", "arm"), ("applicationCommit", "old-commit"),
                           ("buildExitCode", 1), ("lock", {})):
            with self.subTest(key=key):
                old = self.info[key]
                self.info[key] = value
                self.save_info()
                with self.assertRaisesRegex(ValueError, "identity"):
                    self.run_verify()
                self.info[key] = old

    def test_changed_evidence_rejected(self):
        (self.folder / "build.log").write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum or size"):
            self.run_verify()

    def test_changed_raw_package_rejected_even_with_matching_outer_archive_hash(self):
        self.archive_entries = [(self.name, b"corrupt bytes", tarfile.REGTYPE)]
        self.refresh()
        with self.assertRaisesRegex(ValueError, "Raw package checksum"):
            self.run_verify()

    def test_missing_duplicate_unexpected_and_symlink_archive_members_rejected(self):
        for entries in ([], self.archive_entries * 2, [("packages/other.deb", b"x", tarfile.REGTYPE)],
                        [(self.name, b"", tarfile.SYMTYPE)], [("../outside", b"x", tarfile.REGTYPE)]):
            with self.subTest(entries=entries):
                self.archive_entries = entries
                self.refresh()
                with self.assertRaises(ValueError):
                    self.run_verify()

    def test_duplicate_and_unsafe_inventory_paths_rejected(self):
        original = list(self.info["files"])
        for extra in (dict(original[0]), {**original[0], "file": "../outside"}):
            self.info["files"] = original + [extra]
            self.save_info()
            with self.assertRaises(ValueError):
                self.run_verify()

    def test_lock_component_and_mutagen_must_match_external_pins(self):
        for name, data in (("python-extensions-lock.json", b"{}"),
                           ("BUILD-COMPONENT.json", b"{}"), ("termux-update.patch", b"wrong patch"),
                           ("mutagen-1.48.1.tar.gz", b"changed archive")):
            with self.subTest(name=name):
                path = self.folder / name
                old = path.read_bytes()
                path.write_bytes(data)
                self.refresh()
                with self.assertRaises(ValueError):
                    self.run_verify()
                path.write_bytes(old)

    def test_inventory_symlink_and_incomplete_target_records_rejected(self):
        path = self.folder / "build.log"
        path.write_text("termux - build of 'ffmpeg' done\n")
        self.refresh()
        with self.assertRaisesRegex(ValueError, "completion"):
            self.run_verify()
        outside = self.root / "other.log"
        outside.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "unsafe inventory"):
            self.run_verify()


if __name__ == "__main__":
    unittest.main()
