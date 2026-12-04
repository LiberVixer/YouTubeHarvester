"""Verify a downloaded candidate build inventory, not corresponding-source completeness."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_name(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != name or name in ("", "."):
        raise ValueError("Unsafe or noncanonical inventory path: " + name)
    return name


def checked_file(folder, name):
    path = folder / safe_name(name)
    if path.is_symlink() or folder.resolve() not in path.resolve().parents or not path.is_file():
        raise ValueError("Missing or unsafe inventory file: " + name)
    return path


def verify(folder, arch, commit, native_locks, recipe_set):
    info_path = checked_file(folder, "BUILD-INFO-runtime.json")
    info = json.loads(info_path.read_text())
    lock = json.loads((native_locks / "runtime-build-lock.json").read_text())
    extensions = json.loads((native_locks / "python-extensions-lock.json").read_text())
    if (info["architecture"] != arch or arch not in lock["architectures"].values()
            or info["applicationCommit"] != commit or info["buildExitCode"] != 0 or info["lock"] != lock):
        raise ValueError("Build identity, exit code or selected lock differs")
    entries = {}
    for entry in info["files"]:
        name = safe_name(entry["file"])
        if name in entries or name == "BUILD-INFO-runtime.json":
            raise ValueError("Duplicate or self-referential inventory entry: " + name)
        if not re.fullmatch(r"[a-f0-9]{64}", entry["sha256"]) or entry["bytes"] < 0:
            raise ValueError("Invalid inventory digest or size: " + name)
        entries[name] = entry

    packages = {name: entry for name, entry in entries.items() if name.startswith("packages/")}
    if not packages:
        raise ValueError("Raw package inventory is empty")
    required = {"BUILD-COMPONENT.json", "runtime-build-lock.json", "python-extensions-lock.json",
                "runtime-packages.tar.gz", "runtime-source-worktrees.tar.gz", "termux-recipes.tar.gz",
                "termux-runtime.patch", "termux-update.patch", "build.log", "build-exit-code.txt",
                f"mutagen-{extensions['mutagenVersion']}.tar.gz"}
    if not required <= entries.keys():
        raise ValueError("Required build evidence missing: " + ", ".join(sorted(required - entries.keys())))
    verified = 0
    for name, entry in entries.items():
        if name in packages:
            continue
        path = checked_file(folder, name)
        if path.stat().st_size != entry["bytes"] or sha256(path) != entry["sha256"]:
            raise ValueError("Inventory checksum or size differs: " + name)
        verified += 1
    component = json.loads((folder / "BUILD-COMPONENT.json").read_text())
    if component != {"component": "runtime", "recipeSet": recipe_set, "targets": lock["targets"]}:
        raise ValueError("Build component or recipe set differs")
    if json.loads((folder / "runtime-build-lock.json").read_text()) != lock:
        raise ValueError("Archived runtime lock differs")
    if json.loads((folder / "python-extensions-lock.json").read_text()) != extensions:
        raise ValueError("Archived extension lock differs")
    if int((folder / "build-exit-code.txt").read_text()) != 0:
        raise ValueError("Archived build exit code differs")
    if sha256(folder / "termux-update.patch") != sha256(native_locks / "termux-update.patch"):
        raise ValueError("Candidate recipe patch differs")
    mutagen = folder / f"mutagen-{extensions['mutagenVersion']}.tar.gz"
    if sha256(mutagen) != extensions["mutagenSourceSha256"]:
        raise ValueError("Mutagen source differs from extension lock")

    # Hash the raw packages in place; do not extract large source worktrees or untrusted links.
    seen = set()
    with tarfile.open(folder / "runtime-packages.tar.gz", "r|gz") as archive:
        for member in archive:
            name = safe_name(member.name)
            if member.isdir() and name == "packages":
                continue
            if not member.isfile() or name not in packages or name in seen:
                raise ValueError("Unexpected, duplicate or unsafe package archive entry: " + name)
            expected = packages[name]
            if member.size != expected["bytes"]:
                raise ValueError("Raw package size differs: " + name)
            with archive.extractfile(member) as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected["sha256"]:
                raise ValueError("Raw package checksum differs: " + name)
            seen.add(name)
    if seen != packages.keys():
        raise ValueError("Raw packages missing from archive: " + ", ".join(sorted(packages.keys() - seen)))
    completed = set(re.findall(r"termux - build of '([^']+)' done", (folder / "build.log").read_text()))
    if not set(lock["targets"]) <= completed:
        raise ValueError("Target completion records missing")
    return {"architecture": arch, "applicationCommit": commit, "buildInfoSha256": sha256(info_path),
            "buildExitCode": 0, "verifiedInventoryFiles": verified + len(seen),
            "verifiedRawPackages": len(seen), "completedPackages": len(completed),
            "recipeSet": recipe_set, "completeCorrespondingSourcesVerified": False,
            "androidExecutionVerified": False, "publicReleaseReady": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--architecture", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--native-locks", type=Path, required=True)
    parser.add_argument("--recipe-set", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.folder, args.architecture, args.commit, args.native_locks, args.recipe_set)
    args.report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
