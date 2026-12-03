"""Sequential installed-Windows format checks with a preserved user profile."""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import winreg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.harvester_format_matrix import CASES


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text(path):
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig")


def ini(path):
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    parser.read_string(text(path))
    return {s: dict(parser[s]) for s in parser.sections()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--cases", default=",".join(CASES))
    parser.add_argument("--editions", default="classic")
    parser.add_argument("--hide-player-once", action="store_true")
    args = parser.parse_args()
    cases = args.cases.split(",")
    editions = args.editions.split(",")
    if editions != ["classic"]:
        parser.error("Windows download acceptance is Classic-only; Qt is tested only on Linux")
    if args.hide_player_once:
        parser.error("The Windows Qt visibility scenario is historical and outside the active scope")
    assert set(cases) <= CASES.keys()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    app = Path(os.environ["LOCALAPPDATA"]) / "Programs/YouTube Harvester"
    classic = Path(r"C:\FoxBroxer\Prg\FoxicMP")
    qt = Path(r"C:\FoxBroxer\Prg\FoxicMPq")
    players = {"classic": classic / "FoxicMP64.exe", "qt": qt / "FoxicMPq.exe"}
    baseline_paths = [app / "YouTubeHarvester.exe", *players.values(), classic / "FoxicMP64.ini",
                      classic / "history.mpc_lst", classic / "Default.mpcpl", qt / "FoxicMPQt.ini", qt / "qt.conf"]
    for directory in (classic, qt):
        baseline_paths += [p for p in directory.glob("*.backup") if p.is_file()]
    for directory in (Path(os.environ["LOCALAPPDATA"]) / "YouTubeHarvester",
                      Path(os.environ["APPDATA"]) / "YouTubeHarvester"):
        baseline_paths += [p for p in directory.rglob("*") if p.is_file() and "cache" not in p.relative_to(directory).parts]
    baseline = {}
    for number, path in enumerate(dict.fromkeys(baseline_paths)):
        saved = work / "backup" / str(number)
        saved.parent.mkdir(exist_ok=True)
        shutil.copy2(path, saved)
        baseline[str(path)] = {"sha256": sha(path), "backup": str(saved)}
    keys = json.loads((ROOT.parent / "install-registry-before.json").read_text())

    def registry():
        result = {}
        for name in keys:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, name) as key:
                result[name] = sorted([list(winreg.EnumValue(key, i))
                    for i in range(winreg.QueryInfoKey(key)[1])], key=lambda v: v[0])
        return result

    registry_before = registry()
    summary = {"source": "installed Harvester GUI and helpers; generated loopback fixtures",
               "internetRequired": False, "results": [], "baseline": baseline,
               "registryKeys": len(registry_before), "complete": False}
    (work / "baseline.json").write_text(json.dumps({"files": baseline, "registry": registry_before}, indent=2))

    def save():
        (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    def running():
        command = ("@(Get-Process YouTubeHarvester,FoxicMP64,FoxicMPq -ErrorAction SilentlyContinue | "
                   "Where-Object {$_.Path -eq 'C:\\FoxBroxer\\Prg\\FoxicMP\\FoxicMP64.exe' -or "
                   "$_.Path -eq 'C:\\FoxBroxer\\Prg\\FoxicMPq\\FoxicMPq.exe' -or $_.Name -eq 'YouTubeHarvester'}).Count")
        return int(subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", command], text=True).strip())

    def restore_and_audit():
        if running():
            raise RuntimeError("An installed application is still running; do not overwrite its profile")
        for path_string, saved in baseline.items():
            path = Path(path_string)
            if sha(path) == saved["sha256"]:
                continue
            original = Path(saved["backup"])
            if path == classic / "FoxicMP64.ini":
                old, new = ini(original), ini(path)
                changes = {(s, k) for s in old.keys() | new.keys() for k in old.get(s, {}).keys() | new.get(s, {}).keys()
                           if old.get(s, {}).get(k) != new.get(s, {}).get(k)}
                assert changes <= {("Settings", "LastWindowPos"), ("Settings", "LastWindowSize"),
                                   ("Settings", "WindowPlacement")}, "Non-QA Classic preference changed"
            elif path == classic / "history.mpc_lst":
                old = {v.get("Path"): v for v in ini(original).values()}
                new = {v.get("Path"): v for v in ini(path).values()}
                assert all(new.get(k) == v for k, v in old.items()), "Original history changed"
                assert all(str(work).lower() in k.lower() for k in new.keys() - old.keys()), "Non-QA history entry appeared"
            elif path == classic / "Default.mpcpl":
                assert [s for s in text(path).splitlines() if ",filename," in s] == [
                    s for s in text(original).splitlines() if ",filename," in s], "User playlist changed"
            else:
                raise RuntimeError("Protected user file changed: " + str(path))
            shutil.copy2(original, path)
        assert all(sha(Path(p)) == v["sha256"] for p, v in baseline.items())
        assert registry() == registry_before, "Captured shell registry changed"

    save()
    try:
        assert not running(), "Do not interrupt an existing player or Harvester session"
        for edition in editions:
            for case in cases:
                assert not running(), "An application was opened outside this matrix"
                case_root = work / edition / case
                case_root.parent.mkdir(exist_ok=True)
                summary["current"] = {"edition": edition, "case": case}
                save()
                log = work / f"{edition}-{case}.log"
                command = [sys.executable, str(ROOT / "tests/run_harvester_installed_acceptance.py"),
                    "--harvester", str(app / "YouTubeHarvester.exe"), "--player", str(players[edition]),
                    "--edition", edition, "--case", case, "--fixtures", str(args.fixtures), "--work", str(case_root)]
                if args.hide_player_once:
                    command.append("--hide-player-once")
                started = time.monotonic()
                with log.open("wb") as output:
                    process = subprocess.Popen(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
                    try:
                        code = process.wait(timeout=240)
                    except subprocess.TimeoutExpired:
                        (case_root / "data/stop_requested").touch()
                        raise RuntimeError("Matrix case timed out; retain diagnostics and inspect owned processes")
                result_path = case_root / "result.json"
                result = json.loads(result_path.read_text()) if result_path.exists() else {
                    "passed": False, "error": "Runner did not save its result", "log": str(log)}
                result.update(edition=edition, case=case, exitCode=code, elapsedSeconds=round(time.monotonic() - started, 2))
                summary["results"].append(result)
                save()
                print(json.dumps({k: result.get(k) for k in ("edition", "case", "passed", "previewPassed", "phase", "error")}), flush=True)
                # The provider may finish one tick after the writer and GUI.
                deadline = time.monotonic() + 12
                while running() and time.monotonic() < deadline:
                    time.sleep(1)
                restore_and_audit()
        summary.update(complete=True, current=None, userFilesUnchanged=True, registryUnchanged=True)
    except Exception as error:
        summary["blockingError"] = str(error)
    finally:
        save()
    return 0 if summary["complete"] and all(r.get("passed") for r in summary["results"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
