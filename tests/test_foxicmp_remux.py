"""Local stream-copy, append-only output and original packet preservation."""
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from scripts.foxicmp_preview import WriterSession, make_snapshot
from scripts.foxicmp_profiles import select_profile
from scripts.foxicmp_remux import LocalRemux, closed_fragment_prefix
from tests.test_foxicmp_profiles import caps, media


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RemuxTests(unittest.TestCase):
    def test_worker_finishing_during_prefix_scan_is_rescanned_before_error(self):
        from unittest.mock import Mock, patch
        path=Mock();path.exists.return_value=True;path.stat.return_value.st_size=200
        worker=Mock();worker.poll.return_value=0
        remux=LocalRemux.__new__(LocalRemux)
        remux.error="";remux.root=Path("unused")
        remux.jobs={"video":{"process":worker,"path":path,"confirmed":50,"done":True,"sent":200,"prefix":200}}
        with patch("scripts.foxicmp_remux.closed_fragment_prefix",side_effect=[100,200]), patch("scripts.foxicmp_remux.atomic_json") as publish:
            remux._publish()
        self.assertEqual(remux.error, "")
        self.assertEqual(publish.call_args.args[1]["tracks"]["video"]["availablePrefixBytes"],200)

    def ffmpeg(self, *args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, capture_output=True)

    def packets(self, path, stream):
        result = subprocess.check_output(["ffprobe", "-v", "quiet", "-select_streams", stream,
            "-show_packets", "-show_data_hash", "sha256", "-show_entries", "packet=data_hash", "-of", "json", str(path)])
        return [p["data_hash"] for p in json.loads(result)["packets"]]

    def exercise(self, root, plan, originals, observe=None):
        directory = root / "foxicmp-sessions" / uuid.uuid4().hex
        directory.mkdir(parents=True, mode=0o700)
        names = [p.name for p in originals]
        session = WriterSession(directory, names, [p.stat().st_size for p in originals], 160000000, plan=plan)
        remux = LocalRemux(session, shutil.which("ffmpeg"))
        published = {}
        try:
            for i, original in enumerate(originals):
                data = original.read_bytes()
                count = len(data) * 3 // 4
                (directory / names[i]).write_bytes(data[:count])
                session.progress(i, count, len(data))
                remux.progress(i, count, False)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if remux.error:
                    self.fail(remux.error)
                for rid, job in remux.jobs.items():
                    if job["path"].exists():
                        prefix = closed_fragment_prefix(job["path"])
                        if prefix > 1000:
                            published[rid] = job["path"].read_bytes()[:prefix]
                if len(published) == len(remux.jobs):
                    break
                time.sleep(.05)
            self.assertEqual(len(published), len(remux.jobs), "Must publish before source download ends")
            if observe:
                observe(session, "partial")
            for i, original in enumerate(originals):
                data = original.read_bytes()
                with (directory / names[i]).open("ab") as out:
                    out.write(data[len(data) * 3 // 4:])
                session.progress(i, len(data), len(data), True)
                remux.progress(i, len(data), True)
            remux.finish()
            self.assertEqual(remux.error, "")
            if observe:
                observe(session, "complete")
            for rid, before in published.items():
                after = remux.jobs[rid]["path"].read_bytes()
                self.assertEqual(hashlib.sha256(before).digest(), hashlib.sha256(after[:len(before)]).digest())
            for name, original in zip(names, originals):
                self.assertEqual((directory / name).read_bytes(), original.read_bytes())
            snapshot = make_snapshot(session.document)
            self.assertIsNotNone(snapshot)
            return directory, snapshot
        finally:
            remux.close()

    def test_webm_vp9_opus_keeps_packets_and_published_prefixes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            v, a = root / "v.webm", root / "a.webm"
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", v)
            self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=880:duration=16", "-c:a", "libopus", "-b:a", "128k", a)
            plan = select_profile(media(), {}, caps("separate-fmp4-vp9-opus"))
            directory, snapshot = self.exercise(root, plan, [v, a])
            self.assertEqual({t["codecHint"] for t in snapshot["tracks"]}, {"vp9", "opus"})
            self.assertEqual(self.packets(v, "v"), self.packets(directory / "playback-video.mp4", "v"))
            self.assertEqual(self.packets(a, "a"), self.packets(directory / "playback-audio.mp4", "a"))
            raw = (directory / "playback-audio.mp4").read_bytes()
            edit = raw.index(b"elst")
            config = raw.index(b"dOps")
            self.assertEqual(struct.unpack_from(">I", raw, edit + 16)[0], struct.unpack_from(">H", raw, config + 6)[0])

    def test_muxed_mp4_normalizes_without_changing_selected_streams(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "both.mp4"
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-f", "lavfi", "-i", "sine=duration=16",
                        "-c:v", "libx264", "-preset", "ultrafast", "-g", "25", "-c:a", "aac", "-movflags", "+faststart", source)
            plan = select_profile(media(None, None, "mp4", muxed=True), {}, caps("growing-muxed-fmp4-h264-aac-lc"))
            directory, snapshot = self.exercise(root, plan, [source])
            self.assertEqual(len(snapshot["resources"]), 1)
            self.assertEqual({t["codecHint"] for t in snapshot["tracks"]}, {"h264", "aac-lc"})
            self.assertEqual({t["containerHint"] for t in snapshot["tracks"]}, {"fmp4-muxed"})
            for kind in ("v", "a"):
                self.assertEqual(self.packets(source, kind), self.packets(directory / "playback-media.mp4", kind))

    def test_muxed_inputs_split_locally_with_unchanged_packet_payloads(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for case, encoder, codec, audio_encoder, audio_codec, ext in (
                ("avc", "libx264", "avc1", "aac", "mp4a.40.2", "mp4"),
                ("av1", "libaom-av1", "av01.0.08M.08", "libopus", "opus", "mp4"),
                ("vp9", "libvpx-vp9", "vp9", "libopus", "opus", "webm"),
            ):
                with self.subTest(case=case):
                    source = root / (case + "." + ext)
                    options = (["-preset", "ultrafast"] if encoder == "libx264"
                               else ["-deadline", "realtime", "-cpu-used", "8"])
                    flags = ["-movflags", "+delay_moov+frag_keyframe+default_base_moof"] if ext == "mp4" else []
                    self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16",
                                "-f", "lavfi", "-i", "sine=sample_rate=48000:duration=16",
                                "-c:v", encoder, *options, "-g", "25", "-c:a", audio_encoder, *flags, source)
                    canonical_video = "h264" if case == "avc" else case
                    canonical_audio = "aac-lc" if audio_codec == "mp4a.40.2" else audio_codec
                    plan = select_profile(media(codec, audio_codec, ext, muxed=True), {},
                                          caps(f"separate-fmp4-{canonical_video}-{canonical_audio}"))
                    self.assertTrue(plan["splitMuxed"])
                    directory, snapshot = self.exercise(root, plan, [source])
                    self.assertEqual(len(snapshot["resources"]), 2)
                    self.assertEqual({t["containerHint"] for t in snapshot["tracks"]}, {"fmp4"})
                    self.assertEqual(self.packets(source, "v"), self.packets(directory / "playback-video.mp4", "v"))
                    self.assertEqual(self.packets(source, "a"), self.packets(directory / "playback-audio.mp4", "a"))

    def test_partial_fragment_is_never_published(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fragment.mp4"
            box = lambda kind, data: struct.pack(">I4s", len(data) + 8, kind) + data
            prefix = box(b"ftyp", b"isom") + box(b"moov", b"data")
            fragment = box(b"moof", b"data") + box(b"mdat", b"payload")
            for count in range(len(fragment)):
                path.write_bytes(prefix + fragment[:count])
                self.assertEqual(closed_fragment_prefix(path), len(prefix))
            path.write_bytes(prefix + fragment)
            self.assertEqual(closed_fragment_prefix(path), path.stat().st_size)

    def test_muxed_mp4_opus_restores_missing_preskip_edit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video, audio, source = root / "v.mp4", root / "a.webm", root / "both.mp4"
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-c:v", "libx264",
                        "-preset", "ultrafast", "-g", "25", video)
            self.ffmpeg("-f", "lavfi", "-i", "sine=sample_rate=48000:duration=16", "-c:a", "libopus", audio)
            self.ffmpeg("-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
                        "-movflags", "+delay_moov+frag_keyframe+default_base_moof", source)
            plan = select_profile(media("avc1", "opus", "mp4", muxed=True), {},
                                  caps("separate-fmp4-h264-opus"))
            directory, snapshot = self.exercise(root, plan, [source])
            raw = (directory / "playback-audio.mp4").read_bytes()
            edit, config = raw.index(b"elst"), raw.index(b"dOps")
            self.assertEqual(struct.unpack_from(">I", raw, edit + 16)[0],
                             struct.unpack_from(">H", raw, config + 6)[0])
            self.assertEqual(self.packets(source, "a"), self.packets(directory / "playback-audio.mp4", "a"))

    def test_muxed_webm_opus_restores_reset_first_timestamp(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video, audio, source = root / "v.webm", root / "a.webm", root / "both.webm"
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=16", "-c:v", "libvpx-vp9",
                        "-deadline", "realtime", "-cpu-used", "8", "-g", "25", video)
            self.ffmpeg("-f", "lavfi", "-i", "sine=sample_rate=48000:duration=16", "-c:a", "libopus", audio)
            self.ffmpeg("-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", source)
            plan = select_profile(media("vp9", "opus", "webm", muxed=True), {}, caps("separate-fmp4-vp9-opus"))
            directory, snapshot = self.exercise(root, plan, [source])
            raw = (directory / "playback-audio.mp4").read_bytes()
            edit, config = raw.index(b"elst"), raw.index(b"dOps")
            self.assertEqual(struct.unpack_from(">I", raw, edit + 16)[0],
                             struct.unpack_from(">H", raw, config + 6)[0])
            self.assertEqual(self.packets(source, "a"), self.packets(directory / "playback-audio.mp4", "a"))

    def test_muxed_index_duration_includes_encoded_aac_tail(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            v, a, source = root / "v.mp4", root / "a.m4a", root / "source.mp4"
            flags = ["-movflags", "+delay_moov+frag_keyframe+default_base_moof"]
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=2", "-c:v", "libx264", "-preset", "ultrafast", *flags, v)
            self.ffmpeg("-f", "lavfi", "-i", "sine=sample_rate=48000:duration=2.02", "-c:a", "aac", *flags, a)
            self.ffmpeg("-i", v, "-i", a, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", source)
            plan = select_profile(media("avc1", "mp4a.40.2", "mp4", muxed=True), {}, caps("growing-muxed-mp4-h264-aac-lc"))
            session = WriterSession(root, [source.name], [source.stat().st_size], 20000000, plan=plan)
            session.progress(0, source.stat().st_size, source.stat().st_size, True)
            first = make_snapshot(session.document)
            self.assertGreater(int(first["timeline"]["duration"]), 20000000)
            self.assertEqual(make_snapshot(session.document, first)["timeline"], first["timeline"])


if __name__ == "__main__":
    unittest.main()
