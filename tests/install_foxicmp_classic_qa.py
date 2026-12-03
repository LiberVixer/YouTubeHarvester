"""Deploy the verified Classic runtime, retaining an exact local rollback."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--expected-sha256", default="67ac88bbaa9e835249454afcb0e77c751e669e249dbc7e0771015707946ec84c")
    args = parser.parse_args()
    expected = args.expected_sha256
    assert digest(args.source / "FoxicMP64.exe") == expected
    running = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
        "@(Get-Process FoxicMP64 -ErrorAction SilentlyContinue).Count"], text=True)
    if int(running.strip()):
        raise RuntimeError("Classic is running; do not interrupt the user's playback")
    args.backup.mkdir(parents=True, exist_ok=False)
    personal = [p for p in args.target.iterdir() if p.is_file() and (
        p.suffix.lower() in {".ini", ".mpcpl", ".backup"} or p.name == "history.mpc_lst")]
    preserved = {}
    for path in personal:
        preserved[path.name] = digest(path)
        (args.backup / "personal").mkdir(exist_ok=True)
        shutil.copy2(path, args.backup / "personal" / path.name)
    candidates = [p for p in args.source.iterdir() if p.is_file() and (
        p.suffix.lower() in {".exe", ".dll", ".png", ".manifest"} or p.name in {
            "continuous-remux-worker.json", "continuous-runtime-manifest.json", "LICENSE.txt"})]
    candidates += [p for p in (args.source / "licenses").rglob("*") if p.is_file()]
    for directory in ('Lang', 'Shaders', 'Shaders11'):
        candidates += [p for p in (args.source / directory).rglob('*') if p.is_file()]
    # The EXE becomes visible only after all of its runtime dependencies are ready.
    candidates.sort(key=lambda p: (p.name == "FoxicMP64.exe", str(p)))
    changes = []
    report = {"source": str(args.source), "target": str(args.target), "expectedExeSha256": expected,
              "personalBefore": preserved, "changes": changes, "installed": False}
    manifest = args.backup / "install.json"
    def save():
        manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    save()
    try:
        for source in candidates:
            relative = source.relative_to(args.source)
            target = args.target / relative
            new_hash = digest(source)
            if target.exists() and digest(target) == new_hash:
                continue
            old_hash = digest(target) if target.exists() else None
            backup = args.backup / "runtime" / relative
            if old_hash:
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            row = {"path": str(relative), "oldSha256": old_hash, "newSha256": new_hash}
            changes.append(row)
            save()
            target.parent.mkdir(parents=True, exist_ok=True)
            staged = target.with_name(target.name + ".ytd-update")
            shutil.copy2(source, staged)
            assert digest(staged) == new_hash
            os.replace(staged, target)
        assert all(digest(args.target / name) == value for name, value in preserved.items())
        assert digest(args.target / "FoxicMP64.exe") == expected
        report.update(installed=True, personalUnchanged=True)
        save()
    except BaseException:
        for row in reversed(changes):
            target = args.target / row["path"]
            if row["oldSha256"]:
                shutil.copy2(args.backup / "runtime" / row["path"], target)
            elif target.exists() and digest(target) == row["newSha256"]:
                target.unlink()
        report["rolledBack"] = True
        save()
        raise
    print(json.dumps({"installed": True, "changedFiles": len(changes), "preservedFiles": len(preserved),
                      "backup": str(args.backup), "exeSha256": expected}))


if __name__ == "__main__":
    main()
