"""Stage a hash-pinned clean player; never copy personal profiles into packages."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath


def load_lock():
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / "packaging/foxicmp-lock.json"
        ).read_text()
    )


def stage(platform, output, archive=None):
    lock = load_lock()
    item = lock[platform]
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory() as temporary:
        temporary = Path(temporary)
        source = archive or temporary / "download"
        if archive is None:
            subprocess.run(
                [
                    "curl",
                    "-fLSs",
                    "--retry",
                    "4",
                    "--connect-timeout",
                    "20",
                    "--max-time",
                    "1200",
                    item["url"],
                    "-o",
                    str(source),
                ],
                check=True,
            )
        if hashlib.sha256(source.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Player archive SHA256 mismatch")
        files = {}

        def add(name, data):
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
                raise ValueError("Unsafe player archive path")
            if name in files:
                raise ValueError("Duplicate player archive entry")
            files[name] = data

        if zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as bundle:
                for entry in bundle.infolist():
                    if not entry.is_dir():
                        if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                            raise ValueError("Player archive symlink")
                        add(entry.orig_filename, bundle.read(entry))
        else:
            with tarfile.open(source) as bundle:
                for entry in bundle:
                    if entry.isfile():
                        add(entry.name, bundle.extractfile(entry).read())
                    elif not entry.isdir():
                        raise ValueError("Player archive special entry")
        roots = [
            PurePosixPath(n).parent
            for n in files
            if PurePosixPath(n).name == item["executable"]
        ]
        if len(roots) != 1:
            raise ValueError("Ambiguous executable")
        prefix = roots[0]
        payload = temporary / "payload"
        payload.mkdir()
        destinations = set()
        for name, data in files.items():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name:
                raise ValueError("Unsafe player archive path")
            if not path.is_relative_to(prefix):
                continue
            relative = path.relative_to(prefix)
            key = str(relative).casefold() if platform == "windows" else str(relative)
            if key in destinations:
                raise ValueError("Duplicate player destination")
            destinations.add(key)
            if (
                relative.suffix.lower() in {".ini", ".mpcpl", ".log"}
                or relative.name == "history.mpc_lst"
            ):
                continue
            target = payload.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if platform == "linux" and target.name.startswith("foxicmp-"):
                target.chmod(0o755)
        if (
            hashlib.sha256((payload / item["executable"]).read_bytes()).hexdigest()
            != item["executableSha256"]
        ):
            raise ValueError("Player executable SHA256 mismatch")
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(payload, output)
    print(
        json.dumps(
            {
                "version": lock["version"],
                "platform": platform,
                "output": str(output),
                "verified": True,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    stage(args.platform, args.output, args.archive)
