"""Private broker diagnostics for explicit offline acceptance only."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.foxicmp_preview import PreviewBroker, bundled_player

original = PreviewBroker.tick


def tick(broker):
    try:
        return original(broker)
    except Exception:
        with (broker.root / "qa-provider-errors.log").open("a", encoding="utf-8") as log:
            traceback.print_exc(file=log)
        raise


PreviewBroker.tick = tick
raise SystemExit(PreviewBroker(Path(sys.argv[1]), int(sys.argv[2]), bundled_player()).run())
