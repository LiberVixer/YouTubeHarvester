"""Inspect only an explicitly selected QA player in its interactive session."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.run_harvester_installed_acceptance import Windows


def main():
    pid = int(sys.argv[1])
    destination = Path(sys.argv[2])
    rows = Windows().player_windows(pid)
    if "--show-harvester" in sys.argv:
        native = Windows()
        for row in rows:
            if row["title"].startswith("YouTube Harvester ") and row["size"] == [
                900,
                620,
            ]:
                assert native.user.SetWindowPos(row["handle"], 0, 0, 0, 0, 0, 0x53)
                native.user.ShowWindow(row["handle"], 9)
        rows = native.player_windows(pid)
    destination.with_suffix(".json").write_text(json.dumps(rows), encoding="utf-8")
    for index, row in enumerate(rows):
        if row["visible"]:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tests/capture_windows_preview.py"),
                    str(row["handle"]),
                    str(pid),
                    str(
                        destination.with_name(
                            destination.name + str(index)
                        ).with_suffix(".png")
                    ),
                ],
                timeout=12,
                check=True,
            )


if __name__ == "__main__":
    main()
