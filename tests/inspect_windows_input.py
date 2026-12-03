"""Count foreground PID attribution, never keystrokes, text or coordinates."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "deps"))
from tests.harvester_windows_live_tools import InputMonitor

if __name__ == "__main__":
    destination = Path(sys.argv[1])
    if destination.exists():
        raise FileExistsError(destination)
    monitor = InputMonitor(track_foreground=True)
    time.sleep(12)
    destination.write_text(json.dumps(monitor.stop(), indent=2), encoding="utf-8")
