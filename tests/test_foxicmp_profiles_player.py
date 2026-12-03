"""Opt-in installed-player append, nullable length completion and reader release."""
import os
import shutil
import signal
import tempfile
import time
import unittest
from pathlib import Path

from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
from scripts.foxicmp_preview import (
    PreviewBroker,
    bundled_player,
    request_playback,
    save_metadata,
)
from scripts.foxicmp_profiles import select_profile
from scripts.progressive_session import read_json
from tests import test_foxicmp_remux as fixtures
from tests.test_foxicmp_profiles import caps, media


@unittest.skipUnless(os.environ.get("YTD_FOXICMP_ACCEPTANCE") and shutil.which("ffmpeg"), "Opt-in FoxicMP acceptance")
class NormalizedPlayerTests(unittest.TestCase):
    def test_vp9_opus_append_complete_and_release(self):
        self.exercise(False)

    def test_muxed_h264_aac_append_complete_and_release(self):
        self.exercise(True)

    def exercise(self, muxed):
        # Retain private fixtures if a native reader's release becomes uncertain.
        root = Path(tempfile.mkdtemp(prefix="hv-profiles-native-"))
        fixture = fixtures.RemuxTests("runTest")
        client, broker, pid = None, None, None

        def wait(label, read, predicate, timeout=25):
            end, result = time.monotonic() + timeout, None
            while time.monotonic() < end:
                if broker.tick():
                    return read()
                self.assertFalse(broker.disabled, broker.error)
                try:
                    result = read()
                    if predicate(result):
                        return result
                except ApiError as error:
                    if error.code != "unknown_session":
                        raise
                time.sleep(.1)
            self.fail(label + ": " + str(result))

        def observe(session, phase):
            nonlocal client, broker, pid
            if phase == "partial":
                save_metadata(session.root, {"title": "Normalized native acceptance", "chapters": [
                    {"title": "First", "start_time": 0, "end_time": 8}, {"title": "Second", "start_time": 8, "end_time": 16}]})
                profile = session.root / "player-profile"
                profile.mkdir(mode=0o700)
                (profile / "FoxicMPQt.ini").write_text("[integration]\nprompted=true\n[audio]\nmute=true\n[video]\noutput=software\n")
                client = ProgressiveClient(str(bundled_player()), profile=str(profile))
                client.ensure_running()
                pid = int(client.request({"version": 1, "action": "capabilities"})["pid"])
                broker = PreviewBroker(session.path, 0, bundled_player())
                broker.tick()
                self.assertTrue(read_json(session.root / "preview.json")["ready"])
                request_playback(session.path, root)
                wait("playing before EOF", lambda: client.command("status", session.document["sessionId"]),
                     lambda s: s.get("state") == "playing" and s.get("positionSeconds", 0) > 1)
                snapshot = read_json(session.root / "snapshot.json")
                self.assertTrue(any(r["length"] is None for r in snapshot["resources"]))
            else:
                session.state("complete")
                receipt = wait("natural EOF after unknown lengths become known", lambda: read_json(session.root / "release.json")
                               if (session.root / "release.json").exists() else {}, lambda r: r.get("released") is True)
                self.assertTrue(receipt.get("released"))
                self.assertTrue(all(r["length"] is not None for r in read_json(session.root / "snapshot.json")["resources"]))

        try:
            if muxed:
                source = root / "both.mp4"
                fixture.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-f", "lavfi", "-i", "sine=sample_rate=48000:duration=16",
                               "-c:v", "libx264", "-preset", "ultrafast", "-g", "25", "-c:a", "aac", "-ac", "2", "-movflags", "+faststart", source)
                plan = select_profile(media(None, None, "mp4", muxed=True), {}, caps("growing-muxed-fmp4-h264-aac-lc"))
                fixture.exercise(root, plan, [source], observe)
            else:
                v, a = root / "v.webm", root / "a.webm"
                fixture.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", v)
                fixture.ffmpeg("-f", "lavfi", "-i", "sine=sample_rate=48000:duration=16", "-c:a", "libopus", "-b:a", "128k", "-ac", "2", a)
                plan = select_profile(media(), {}, caps("separate-fmp4-vp9-opus"))
                fixture.exercise(root, plan, [v, a], observe)
        finally:
            if client and broker and broker.previous:
                try:
                    client.release(broker.previous["sessionId"])
                except (OSError, RuntimeError):
                    pass
            if pid:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass


if __name__ == "__main__":
    unittest.main()
