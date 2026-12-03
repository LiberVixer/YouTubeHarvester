import copy
import os
import shutil
import tempfile
import sys
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.foxicmp_preview import (PreviewBroker, WriterSession, bundled_player,
    checked_session, make_snapshot, preview_status, request_playback, save_metadata, save_auxiliary)
from scripts.progressive_session import atomic_json, read_json


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.starts = []
        self.updates = []
        self.released = False
        self.fail_update = False
        self.info = {"transport": "unix-json-lines"}
        self.reader = "d" * 32
        self.playback_state = None

    def ensure_running(self):
        pass

    def request(self, message):
        return {"playbackSchemaVersions": [2], "schema2Playback": {
            "mode": "separate-fmp4-h264-aac-lc", "integrity": {"algorithm": "sha256"}}, "readerLeaseProtocol": 1}

    def probe(self, snapshot, directory):
        return {"supported": True}

    def start(self, snapshot, **kwargs):
        self.starts.append((copy.deepcopy(snapshot), kwargs))
        self.writer_id = snapshot["writer"]["instanceId"]
        return {"readerId": self.reader, "generation": snapshot["generation"],
                "writerInstanceId": self.writer_id, "revision": snapshot["revision"]}

    def update(self, snapshot, **kwargs):
        self.updates.append(copy.deepcopy(snapshot))
        if self.fail_update:
            self.fail_update = False
            raise TimeoutError("lost reply")
        return {"ok": True, "revision": snapshot["revision"]}

    def command(self, *args, **kwargs):
        return {"ok": True, "state": self.playback_state}

    def reader_status(self, reader):
        return {"readerId": reader, "released": self.released, "reason": "files-closed" if self.released else "active"}

    def release_reader(self, reader, timeout):
        return {"released": self.released, "reader": self.reader_status(reader)}

    def forget_reader(self, reader):
        pass

    def readers(self, *args):
        return [{"readerId": self.reader, "released": self.released, "writerInstanceId": self.writer_id}]


class PreviewTests(unittest.TestCase):
    def test_stop_marker_survives_writer_cancellation_until_files_closed(self):
        self.broker.tick()
        request_playback(self.session.path,self.temp)
        self.broker.tick()
        marker=self.temp/'stop_requested';marker.touch()
        self.broker.stop_file=marker
        receipt={'released':True,'reader':{'readerId':self.client.reader,'released':True,'filesClosed':True,'reason':'files-closed'}}
        with patch.object(self.client,'release_reader',return_value=receipt):
            self.assertEqual(self.broker.run(),0)
        self.assertEqual(read_json(self.session.path)['state'],'cancelled')
        self.assertTrue(read_json(self.root/'release.json')['reader']['filesClosed'])

    def test_schema2_provider_has_a_separate_signal_group(self):
        from scripts.progressive_download import launch_provider
        atomic_json(self.root/'provider.json',{'ready':True})
        with patch('scripts.progressive_download.subprocess.Popen') as launch:
            self.assertIs(launch_provider(self.session.path,123,schema2=True),launch.return_value)
        self.assertEqual(launch.call_args.kwargs['start_new_session'],os.name!='nt')

    def test_closing_player_retains_reader_and_allows_explicit_reconnect(self):
        from scripts.foxicmp.progressive_client import ApiError
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        reader = self.broker.preview.reader_id
        with patch.object(self.client, "reader_status", side_effect=ApiError({"code": "player_closing"})), \
                patch.object(self.client, "forget_reader") as forget:
            self.assertFalse(self.broker.tick())
        self.assertFalse(self.broker.disabled)
        self.assertTrue(self.broker.awaiting_reconnect)
        self.assertTrue(preview_status(self.session.path, self.temp)["ready"])
        self.assertEqual(self.broker.preview.reader_id, reader)
        self.assertFalse((self.root / "release.json").exists())
        forget.assert_not_called()

    def test_classic_policy_keeps_srt_local_without_publishing_it(self):
        subtitle = self.root / "subtitle-0.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nExample\n", encoding="utf-8")
        auxiliary = {"resources": [{"id": "subtitle-0", "name": subtitle.name,
                                   "length": str(subtitle.stat().st_size), "state": "complete",
                                   "ranges": [{"offset": "0", "length": str(subtitle.stat().st_size)}]}],
                     "tracks": [{"id": "subtitle-0", "kind": "subtitle", "required": False,
                                 "codecHint": "srt", "containerHint": "srt", "state": "complete",
                                 "initializationReady": True, "source": {"resourceId": "subtitle-0"}}]}
        atomic_json(self.root / "auxiliary.json", auxiliary)
        original = make_snapshot(self.session.document)
        def snapshot(writer, previous):
            return {**copy.deepcopy(original),
                    "revision": "1" if previous is None else str(int(previous["revision"]) + 1)}
        with patch("scripts.foxicmp_preview.make_snapshot", side_effect=snapshot):
            for enabled in (False, True):
                self.session.document["previewPlan"] = {"liveSubtitles": enabled}
                self.session.publish()
                self.broker.tick()
                wire = read_json(self.root / "snapshot.json")
                self.assertEqual(any(t["kind"] == "subtitle" for t in wire["tracks"]), enabled)
                self.assertEqual(any(r["id"] == "subtitle-0" for r in wire["resources"]), enabled)
                self.assertTrue(subtitle.exists())
        self.assertEqual(read_json(self.root / "auxiliary.json"), auxiliary)

    def test_native_buffering_is_not_reported_as_playing(self):
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.client.playback_state = "buffering"
        self.broker.tick()
        self.assertEqual(preview_status(self.session.path, self.temp)["state"], "opening")
        self.client.playback_state = "playing"
        self.broker.tick()
        self.assertEqual(preview_status(self.session.path, self.temp)["state"], "playing")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.temp = Path(self.tmp.name)
        self.root = self.temp / "foxicmp-sessions" / uuid.uuid4().hex
        self.session = WriterSession(self.root, ["video.mp4", "audio.m4a"], [10, 10], 20000000)
        for track in self.session.document["tracks"].values():
            (self.root / track["path"]).write_bytes(b"0123456789")
            track.update(initializationReady=True, fragmented=True, availablePrefixBytes=5)
        self.session.publish()
        save_metadata(self.root, {"title": "Example", "chapters": [{"start_time": 0, "end_time": 2, "title": "Intro"}]})
        self.client = FakeClient()
        self.factory = Mock(return_value=self.client)
        self.broker = PreviewBroker(self.session.path, 0, "/test/player", self.factory, buffer_check=lambda *args: True)

    def test_no_autostart_then_single_click_and_reader_release(self):
        self.assertFalse(self.broker.tick())
        self.factory.assert_not_called()
        self.assertTrue(preview_status(self.session.path, self.temp)["ready"])
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        self.assertEqual(len(self.client.starts), 1)
        self.assertFalse(self.client.starts[0][1]["replace"])
        self.assertTrue(self.client.starts[0][1]["activate"])
        self.broker.tick()
        self.assertEqual(len(self.client.starts), 1)
        self.assertTrue((self.root / "reader.json").exists())
        for track in self.session.document["tracks"].values():
            track.update(state="complete", availablePrefixBytes=10)
        self.session.state("complete")
        self.assertFalse(self.broker.tick())  # Complete is not a release acknowledgement.
        self.assertFalse((self.root / "release.json").exists())
        self.client.released = True
        self.assertTrue(self.broker.tick())
        self.assertTrue(read_json(self.root / "release.json")["released"])
        self.assertTrue((self.root / "video.mp4").exists())

    def test_hashes_exact_strings_no_readiness_from_single_track(self):
        self.session.document["tracks"]["audio"]["initializationReady"] = False
        self.session.publish()
        self.broker.tick()
        self.assertFalse(preview_status(self.session.path, self.temp)["ready"])
        self.session.document["tracks"]["audio"]["initializationReady"] = True
        self.session.publish()
        self.broker.tick()
        snapshot = read_json(self.root / "snapshot.json")
        self.assertEqual(snapshot["schemaVersion"], 2)
        self.assertEqual(snapshot["revision"], "1")
        import hashlib
        for resource in snapshot["resources"]:
            self.assertEqual(resource["ranges"], [{"offset": "0", "length": "5"}])
            self.assertEqual(resource["integrity"]["blocks"][0]["sha256"], hashlib.sha256(b"01234").hexdigest())

    def test_indexed_mp4_is_not_mislabeled_as_fmp4(self):
        self.session.document["tracks"]["video"]["fragmented"] = False
        self.session.publish()
        self.broker.tick()
        self.assertEqual(preview_status(self.session.path, self.temp)["state"], "unsupported")
        self.assertIsNone(self.broker.wire)

    def test_pending_update_retries_identical_revision_and_bytes(self):
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        for track in self.session.document["tracks"].values():
            track.update(state="complete", availablePrefixBytes=10)
        self.session.publish()
        self.client.fail_update = True
        with self.assertRaises(TimeoutError):
            self.broker.tick()
        self.broker.tick()
        self.assertEqual(self.client.updates[0], self.client.updates[1])
        self.assertEqual(len(self.client.starts), 1)

    def test_lost_start_reply_is_reconciled_not_restarted(self):
        original = self.client.start
        def lost(*args, **kwargs):
            original(*args, **kwargs)
            raise TimeoutError("lost start")
        self.client.start = lost
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        with self.assertRaises(TimeoutError):
            self.broker.tick()
        self.assertTrue(self.broker.uncertain)
        self.broker.tick()
        self.assertEqual(len(self.client.starts), 1)
        self.assertEqual(read_json(self.root / "reader.json")["readerId"], self.client.reader)

    def test_private_paths_stale_status_and_metadata_without_credentials(self):
        self.broker.tick()
        with self.assertRaises((ValueError, OSError)):
            checked_session(self.root / "../session.json", self.temp)
        state = read_json(self.root / "preview.json")
        state["updatedAt"] = time.time() - 20
        atomic_json(self.root / "preview.json", state)
        self.assertFalse(preview_status(self.session.path, self.temp)["ready"])
        with self.assertRaises(ValueError):
            request_playback(self.session.path, self.temp)
        save_metadata(self.root, {"title": "Title", "url": "secret", "http_headers": {"Cookie": "secret"},
                       "chapters": [{"start_time": 1, "end_time": 2, "title": "Chapter"}]})
        metadata = read_json(self.root / "metadata.json")
        self.assertNotIn("secret", str(metadata))
        self.assertEqual(metadata["chapters"][0]["start100ns"], "10000000")
        if os.name == "nt":
            from scripts.foxicmp_windows import require_private
            require_private(self.session.path)
        else:
            self.assertEqual(self.session.path.stat().st_mode & 0o077, 0)

    def test_bundled_player_no_path_fallback(self):
        with patch.dict(os.environ, {"YTD_FOXICMP_PLAYER": "", "YTD_FOXICMP_EDITION": "auto"}):
            self.assertIsNone(bundled_player(self.temp))
            executable = self.temp / ("FoxicMPq.exe" if os.name == "nt" else "foxicmp-qt")
            executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o700)
            self.assertEqual(bundled_player(self.temp), executable.resolve())

    @unittest.skipIf(os.name == "nt", "POSIX modes; Windows ACLs have separate checks")
    def test_shared_folder_uses_private_local_cache_without_weakening_paths(self):
        from scripts.foxicmp_preview import private_session_root
        public = self.temp / "shared" / "foxicmp-sessions"
        public.mkdir(parents=True, mode=0o777)
        public.chmod(0o777)
        cache = self.temp / "private-cache"
        with patch.dict(os.environ, {"YTD_CACHE_DIR": str(cache)}):
            root = private_session_root(public.parent)
            self.assertEqual(root, cache / "foxicmp-sessions")
            self.assertEqual(root.stat().st_mode & 0o077, 0)
            session = WriterSession(root / uuid.uuid4().hex, ["v.mp4", "a.m4a"], [None, None], 10000000, video_codec="av1")
            self.assertEqual(checked_session(session.path, public.parent), session.path)
            session.path.chmod(0o644)
            with self.assertRaises(ValueError):
                checked_session(session.path, public.parent)

    def test_classic_uses_its_existing_portable_profile_without_overriding_ini(self):
        self.client.info.update(edition="classic", profileSelectable=False, profile="C:/private/classic")
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        self.assertFalse((self.root / "player-profile").exists())
        self.assertEqual(self.factory.call_args.kwargs, {})
        self.assertEqual(len(self.client.starts), 1)

    def test_av1_codec_is_not_published_as_h264(self):
        from scripts.foxicmp_preview import make_snapshot
        self.session.document["tracks"]["video"]["codecHint"] = "av1"
        snapshot = make_snapshot(self.session.document)
        self.assertEqual(snapshot["tracks"][0]["codecHint"], "av1")

    def test_headers_alone_do_not_make_play_ready(self):
        self.broker.buffer_check = Mock(return_value=False)
        self.broker.tick()
        self.assertFalse(preview_status(self.session.path, self.temp)["ready"])
        self.assertIsNone(self.broker.wire)
        self.broker.buffer_check.return_value = True
        self.session.publish()
        self.broker.tick()
        self.assertTrue(preview_status(self.session.path, self.temp)["ready"])

    def test_cancel_waits_for_explicit_release_and_can_reopen_closed_reader(self):
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        self.client.released = True
        self.assertFalse(self.broker.tick())
        self.assertTrue(preview_status(self.session.path, self.temp)["ready"])
        self.client.released = False
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        self.assertEqual(len(self.client.starts), 2)
        self.session.state("cancelled")
        self.assertFalse(self.broker.tick())
        self.assertTrue((self.root / "audio.m4a").exists())
        self.client.released = True
        self.assertTrue(self.broker.tick())

    def test_closed_session_is_checked_before_pending_updates(self):
        from scripts.foxicmp.progressive_client import ApiError
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        self.session.publish()
        self.client.released = True
        with patch.object(self.client, "command", side_effect=ApiError({"code": "unknown_session"})), \
                patch.object(self.client, "update") as update:
            self.assertFalse(self.broker.tick())
        update.assert_not_called()
        self.assertTrue(preview_status(self.session.path, self.temp)["ready"])
        self.client.released = False
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        self.assertEqual(len(self.client.starts), 2)
        self.assertFalse((self.root / "release.json").exists())

    def test_player_exit_allows_explicit_reopen_without_autostart_or_fake_release(self):
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        alive = False
        original_reader_status = self.client.reader_status
        original_start = self.client.start
        def reader_status(reader):
            if not alive:
                raise ConnectionRefusedError("Player exited")
            return original_reader_status(reader)
        def ensure_running():
            nonlocal alive
            alive = True
            self.client.released = True  # The restarted native registry verifies the old lease.
        def start(*args, **kwargs):
            self.client.released = False
            self.client.reader = uuid.uuid4().hex
            return original_start(*args, **kwargs)
        self.session.publish()
        with patch.object(self.client, "reader_status", side_effect=reader_status), \
                patch.object(self.client, "ensure_running", side_effect=ensure_running) as ensure, \
                patch.object(self.client, "start", side_effect=start):
            for _ in range(4):
                self.assertFalse(self.broker.tick())
                self.assertTrue(preview_status(self.session.path, self.temp)["ready"])
            ensure.assert_not_called()
            self.assertFalse((self.root / "release.json").exists())
            self.assertIsNotNone(self.broker.preview)
            request_playback(self.session.path, self.temp)
            self.broker.tick()
            self.assertEqual(len(self.client.starts), 2)
            self.assertFalse(self.broker.awaiting_reconnect)
            self.assertFalse((self.root / "release.json").exists())
            self.assertEqual(read_json(self.root / "reader.json")["readerId"], self.client.reader)

    def test_unknown_reader_never_authorizes_new_playback(self):
        from scripts.foxicmp.progressive_client import ApiError
        self.broker.tick()
        request_playback(self.session.path, self.temp)
        self.broker.tick()
        with patch.object(self.client, "reader_status", side_effect=ApiError({"code": "unknown_reader"})):
            with self.assertRaises(ApiError):
                self.broker.tick()
        self.assertEqual(len(self.client.starts), 1)
        self.assertIsNotNone(self.broker.preview)
        self.assertFalse((self.root / "release.json").exists())

    def test_optional_subtitle_and_cover_are_immutable_local_resources(self):
        subtitle = self.temp / "test.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
        cover = self.temp / "test.png"
        cover.write_bytes(b"cover-fixture")
        save_auxiliary(self.root, {"thumbnails": [{"filepath": str(cover)}],
                       "requested_subtitles": {"en": {"filepath": str(subtitle)}}}, None)
        self.broker.tick()
        model = self.broker.wire
        self.assertNotIn("coverResourceId", model["metadata"])
        optional = next(t for t in model["tracks"] if t["kind"] == "subtitle")
        self.assertFalse(optional["required"])
        self.assertEqual(optional["language"], "en")
        self.assertTrue(optional["default"])
        self.assertEqual((self.root / "subtitle-0.srt").read_bytes(), subtitle.read_bytes())
        self.assertFalse(any(r["id"] == "cover" for r in model["resources"]))
        self.assertEqual((self.root / "cover.png").read_bytes(), cover.read_bytes())

    def test_cover_is_published_only_with_explicit_metadata_isolation(self):
        cover = self.temp / "new-cover.png"
        cover.write_bytes(b"cover-fixture")
        save_auxiliary(self.root, {"thumbnails": [{"filepath": str(cover)}]}, None)
        self.session.document["previewPlan"] = {"coverMetadataOnly": True}
        self.session.publish()
        original = make_snapshot({k:v for k,v in self.session.document.items() if k != "previewPlan"})
        with patch("scripts.foxicmp_preview.make_snapshot", return_value=original):
            self.broker.tick()
        self.assertEqual(self.broker.wire["metadata"]["coverResourceId"], "cover")
        self.assertEqual(sum(r["id"] == "cover" for r in self.broker.wire["resources"]), 1)
        self.assertFalse(any(t.get("source", {}).get("resourceId") == "cover" for t in self.broker.wire["tracks"]))

    def test_parent_preserves_title_skip_identity_and_aggregate_progress(self):
        from scripts.downloader import Downloader
        import json
        with patch.dict(os.environ, {"YTD_APP_DIR": str(self.temp), "YTD_DATA_DIR": str(self.temp),
                "YTD_CONFIG_DIR": str(self.temp), "YTD_TEMP_DIR": str(self.temp / "temp"),
                "YTD_FINAL_DIR": str(self.temp / "final")}, clear=True):
            downloader = Downloader()
        downloader.prepare()
        downloader.channel_url = "https://youtu.be/aaaaaaaaaaa"
        payload = {"manifest": str(self.session.path), "mediaId": "aaaaaaaaaaa", "title": "Actual video title",
                   "downloaded": 50, "total": 100, "speed": 10}
        service_path = self.root / "media.f137.mp4"
        code = "print(" + repr("[FoxicMP] " + json.dumps(payload)) + "); print(" + repr("[download] Destination: " + str(service_path)) + ")"
        downloader.network_waiting = True
        downloader._run_yt_dlp_once([sys.executable, "-c", code], "queue")
        self.assertFalse(downloader.network_waiting)  # Clear waiting as soon as structured media bytes arrive.
        self.assertEqual(downloader.video_title, "Actual video title")
        self.assertEqual(downloader.active_media["id"], "aaaaaaaaaaa")
        self.assertEqual(downloader.active_media["source"], "youtube")
        # A destination header resets the bar; the next structured hook restores the aggregate values.
        downloader.run_yt_dlp([sys.executable, "-c", "print(" + repr("[FoxicMP] " + json.dumps(payload)) + ")"], "queue")
        self.assertEqual(downloader.download_percent, "50")
        self.assertEqual(downloader.download_stage, "download")

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_large_vtt_is_checked_after_conversion_to_bounded_srt(self):
        source = self.temp / "large.vtt"
        source.write_text("WEBVTT\n\nNOTE\n" + "metadata " * 70000 +
                          "\n\n00:00:00.000 --> 00:00:01.000\nReal subtitle\n", encoding="utf-8")
        self.assertGreater(source.stat().st_size, 524288)
        save_auxiliary(self.root, {"requested_subtitles": {"en": {"filepath": str(source)}}}, shutil.which("ffmpeg"))
        auxiliary = read_json(self.root / "auxiliary.json")
        self.assertEqual(len(auxiliary["tracks"]), 1)
        self.assertTrue(auxiliary["tracks"][0]["default"])
        srt = self.root / auxiliary["resources"][0]["name"]
        self.assertLess(srt.stat().st_size, 524288)
        self.assertIn("Real subtitle", srt.read_text())

    def test_long_srt_above_old_byte_limit_is_retained(self):
        source = self.temp / "long.srt"
        source.write_text("1\n00:00:00,000 --> 00:00:01,000\n" + "caption " * 30 + "\n\n", encoding="utf-8")
        content = source.read_bytes() * 5000
        source.write_bytes(content)
        self.assertGreater(len(content), 524288)
        save_auxiliary(self.root, {"requested_subtitles": {"en": {"filepath": str(source)}}}, None)
        self.assertEqual((self.root / "subtitle-0.srt").read_bytes(), content)
        self.assertEqual(len(read_json(self.root / "auxiliary.json")["tracks"]), 1)


if __name__ == "__main__":
    unittest.main()
