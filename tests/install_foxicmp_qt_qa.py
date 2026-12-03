"""Install the locally verified Qt runtime without copying QA profiles."""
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
    for name in ("source", "target", "backup"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    expected = "80c7c18ce904beff656247cbc2438a991015d708712cdc7449cd05a52c41c1f2"
    assert digest(args.source / "FoxicMPq.exe") == expected
    count = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
        "@(Get-Process FoxicMPq -ErrorAction SilentlyContinue).Count"], text=True)
    if int(count.strip()):
        raise RuntimeError("Qt player is running; do not interrupt playback")
    args.backup.mkdir(parents=True, exist_ok=False)
    before = {str(p.relative_to(args.target)): digest(p)
              for p in args.target.rglob("*") if p.is_file()}
    executables = {"FoxicMPq.exe", "ffmpeg.exe", "yt-dlp.exe", "foxicmp-shader-check.exe",
                   "foxicmp-demux-worker.exe", "foxicmp-remux-stream-worker.exe"}
    root_data = {"continuous-remux-worker.json", "continuous-runtime-manifest.json", "qt-dependencies.json",
                 "foxicmp-qt.png", "foxiqmp-qt.png", "FoxiqMP.ico", "LICENSE.txt", "COPYING", "NOTICE"}
    candidates = [p for p in args.source.iterdir() if p.is_file() and (
        p.suffix.lower() == ".dll" or p.name in executables | root_data)]
    for directory in ("generic", "helpers", "imageformats", "networkinformation", "platforms",
                      "styles", "tls", "translations", "licenses"):
        candidates += [p for p in (args.source / directory).rglob("*")
                       if p.is_file() and p.suffix.lower() not in {".ini", ".conf", ".log"}]
    if not (args.target / "qt.conf").exists():
        candidates.append(args.source / "qt.conf")
    candidates.sort(key=lambda p: (p.name == "FoxicMPq.exe", str(p)))
    selected = {str(p.relative_to(args.source)) for p in candidates}
    preserved = {name: value for name, value in before.items() if name not in selected}
    for name in preserved:
        destination = args.backup / "personal" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.target / name, destination)
    changes = []
    report = {"source": str(args.source), "target": str(args.target), "expectedExeSha256": expected,
              "allFilesBefore": before, "preservedFiles": preserved, "changes": changes, "installed": False}
    manifest = args.backup / "install.json"
    def save():
        manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    save()
    try:
        for source in candidates:
            relative = str(source.relative_to(args.source))
            target = args.target / relative
            new_hash = digest(source)
            if target.exists() and digest(target) == new_hash:
                continue
            old_hash = digest(target) if target.exists() else None
            backup = args.backup / "runtime" / relative
            if old_hash:
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            changes.append({"path": relative, "oldSha256": old_hash, "newSha256": new_hash})
            save()
            target.parent.mkdir(parents=True, exist_ok=True)
            staged = target.with_name(target.name + ".ytd-update")
            shutil.copy2(source, staged)
            assert digest(staged) == new_hash
            os.replace(staged, target)
        assert all(digest(args.target / name) == value for name, value in preserved.items())
        assert digest(args.target / "FoxicMPq.exe") == expected
        report.update(installed=True, preservedFilesUnchanged=True)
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
