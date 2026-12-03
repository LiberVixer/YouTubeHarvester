"""Release an interrupted QA reader without removing its media or user settings."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "deps"))
import psutil

from scripts.foxicmp.progressive_client import ProgressiveClient
from scripts.progressive_session import read_json
from tests.harvester_windows_live_tools import Desktop


def main():
    work = Path(sys.argv[1]).resolve(strict=True)
    report = read_json(work / "report.json")
    player = Path(report["player"]).resolve(strict=True)
    controllers = [
        p
        for p in psutil.process_iter(["cmdline"])
        if str(work) in (p.info["cmdline"] or [])
    ]
    owned = {p.pid: p for p in controllers}
    for proc in controllers:
        for child in proc.children(recursive=True):
            owned[child.pid] = child
    for proc in owned.values():
        try:
            args = proc.cmdline()
            if (
                any("progressive_download.py" in a for a in args)
                and "--v2-provider" not in args
            ):
                proc.resume()
        except psutil.NoSuchProcess:
            pass
    (work / "data/stop_requested").touch()
    receipts = []
    client = ProgressiveClient(str(player))
    for reader in (work / "temp").glob("foxicmp-sessions/*/reader.json"):
        try:
            receipt = client.release_reader(read_json(reader)["readerId"], timeout=8)
            receipts.append(receipt)
        except (OSError, RuntimeError) as error:
            receipts.append({"error": str(error), "released": False})
    (work / "user-pause.json").write_text(
        json.dumps(
            {
                "reason": "User requested a 15-minute pause",
                "receipts": receipts,
                "mediaRetained": True,
                "accepted": False,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    desktop = Desktop()
    for proc in owned.values():
        try:
            args = proc.cmdline()
            if (
                Path(proc.exe()).resolve() == player
                or str(ROOT / "tray_launcher.py") in args
            ):
                for handle in desktop.windows(proc.pid):
                    desktop.close(handle)
        except psutil.NoSuchProcess:
            pass
    time.sleep(2)


if __name__ == "__main__":
    main()
