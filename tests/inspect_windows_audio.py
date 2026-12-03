"""Read-only audio endpoint inventory for the installed Classic test."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "deps"))
from tests.harvester_windows_live_tools import audio_outputs

if __name__ == "__main__":
    destination = Path(sys.argv[1])
    if destination.exists():
        raise FileExistsError(destination)
    destination.write_text(json.dumps(audio_outputs(), indent=2), encoding="utf-8")
