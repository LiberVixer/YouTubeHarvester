import copy
import tempfile
import unittest
from pathlib import Path

from scripts.foxicmp_preview import WriterSession, make_snapshot
from scripts.foxicmp_profiles import select_profile


def caps(*profiles):
    return {"playbackSchemaVersions": [2], "readerLeaseProtocol": 1,
            "schema2Playback": {"integrity": {"algorithm": "sha256"}, "profiles": list(profiles)}}


def media(video="vp09.00.31.08", audio="opus", vc="webm", ac="webm", muxed=False):
    base = {"duration": 120, "protocol": "https", "id": "example", "format_id": "22",
            "url": "https://cdn.invalid/selected", "vcodec": video, "acodec": audio, "ext": vc}
    if not muxed:
        base["requested_formats"] = [dict(base, format_id="v", acodec="none"),
                                     dict(base, format_id="a", vcodec="none", ext=ac)]
    return base


class ProfileTests(unittest.TestCase):
    def test_muxed_prefers_advertised_separate_stream_copy_profile(self):
        for video, audio, ext, profile in (
            ("avc1", "mp4a.40.2", "mp4", "separate-fmp4-h264-aac-lc"),
            ("av01.0.08M.08", "opus", "mp4", "separate-fmp4-av1-opus"),
            ("vp9", "opus", "webm", "separate-fmp4-vp9-opus"),
            ("hevc", "mp4a.40.2", "mp4", "separate-fmp4-hevc-aac-lc"),
        ):
            with self.subTest(profile=profile):
                info = media(video, audio, ext, muxed=True)
                original = copy.deepcopy(info)
                plan = select_profile(info, {}, caps(profile))
                self.assertTrue(plan["splitMuxed"])
                self.assertTrue(plan["liveSubtitles"])
                self.assertEqual(plan["profile"], profile)
                self.assertEqual(len(plan["resources"]), 1)
                self.assertEqual({t["resourceId"] for t in plan["tracks"]}, {"video", "audio"})
                self.assertEqual(info, original)
                self.assertIsNone(select_profile(info, {}, caps()))

    def test_classic_srt_workaround_preserves_selected_formats(self):
        info = media("avc1", "mp4a.40.2", "mp4", "m4a")
        original = copy.deepcopy(info)
        capabilities = caps("separate-fmp4-h264-aac-lc")
        for edition, expected in (("classic", False), ("qt", True), (None, True)):
            with self.subTest(edition=edition):
                plan = select_profile(info, {}, {**capabilities, "edition": edition})
                self.assertEqual(plan["liveSubtitles"], expected)
                self.assertFalse(plan["muxed"])
                self.assertEqual([r["formatId"] for r in plan["resources"]], ["v", "a"])
                self.assertEqual(info, original)
        capabilities["schema2Playback"]["subtitles"] = {"emptyLabel": True}
        plan = select_profile(info, {}, {**capabilities, "edition": "classic"})
        self.assertTrue(plan["liveSubtitles"])

    def test_separate_profiles_and_mixed_containers(self):
        for video, audio, vc, ac, profile in (
            ("vp09.00.31.08", "opus", "webm", "webm", "separate-webm-vp9-opus"),
            ("av01.0.08M.08", "opus", "mp4", "webm", "separate-fmp4-webm-av1-opus"),
            ("hev1.1.6.L93.B0", "mp4a.40.2", "mp4", "m4a", "separate-fmp4-hevc-aac-lc"),
            ("vp9", "mp4a.40.2", "webm", "m4a", "separate-webm-fmp4-vp9-aac-lc"),
            ("vp8", "vorbis", "webm", "webm", "separate-webm-vp8-vorbis"),
        ):
            with self.subTest(profile=profile):
                info = media(video, audio, vc, ac)
                original = copy.deepcopy(info)
                plan = select_profile(info, {}, caps(profile))
                self.assertEqual(plan["profile"], profile)
                self.assertEqual(len(plan["resources"]), 2)
                self.assertEqual(info, original)
                self.assertIsNone(select_profile(info, {}, caps()))

    def test_muxed_is_one_resource_with_two_logical_tracks(self):
        profile = "growing-muxed-webm-vp9-opus"
        plan = select_profile(media(muxed=True), {}, caps(profile))
        self.assertTrue(plan["muxed"])
        self.assertEqual(len(plan["resources"]), 1)
        self.assertEqual({t["resourceId"] for t in plan["tracks"]}, {"media"})
        with tempfile.TemporaryDirectory() as root:
            session = WriterSession(Path(root), ["source.webm"], [100], 1200000000, plan=plan)
            (Path(root) / "source.webm").write_bytes(b"a" * 100)
            session.progress(0, 50, 100)
            snapshot = make_snapshot(session.document)
            self.assertEqual(len(snapshot["resources"]), 1)
            self.assertEqual(len(snapshot["tracks"]), 2)
            self.assertEqual({t["containerHint"] for t in snapshot["tracks"]}, {"webm-muxed"})
            self.assertEqual(snapshot["resources"][0]["ranges"][0]["length"], "50")
            with self.assertRaises(ValueError):
                session.progress(0, 49, 100)

    def test_capabilities_and_scope_fail_closed(self):
        info = media()
        good = caps("separate-webm-vp9-opus")
        self.assertIsNone(select_profile(info, {}, {}))
        for params in ({"simulate": True}, {"external_downloader": "aria2c"}, {"skip_download": True}):
            self.assertIsNone(select_profile(info, params, good))
        for changes in ({"duration": float("nan")}, {"duration": 0}, {"is_live": True}, {"has_drm": True}):
            self.assertIsNone(select_profile(dict(info, **changes), {}, good))
        for changes in ({"protocol": "m3u8_native"}, {"fragments": [{"url": "part"}]}, {"has_drm": True}):
            bad = copy.deepcopy(info)
            bad["requested_formats"][0].update(changes)
            self.assertIsNone(select_profile(bad, {}, good))

    def test_mp4_alternatives_are_not_guessed_when_not_advertised(self):
        info = media("avc1.640028", "mp4a.40.2", "mp4", "m4a", muxed=True)
        plan = select_profile(info, {}, caps("growing-muxed-mp4-h264-aac-lc"))
        self.assertEqual(plan["alternatives"], ["growing-muxed-mp4-h264-aac-lc"])
        self.assertIsNone(select_profile(media("av01.0.08M.08", "mp4a.40.2", "mp4", muxed=True), {}, caps("growing-muxed-mp4-h264-aac-lc")))

    def test_webm_normalization_requires_an_advertised_lossless_profile(self):
        info = media()
        plan = select_profile(info, {}, caps("separate-fmp4-vp9-opus"))
        self.assertTrue(plan["normalize"])
        self.assertEqual(plan["profile"], "separate-fmp4-vp9-opus")
        self.assertTrue(all(r["normalize"] for r in plan["resources"]))
        mixed = media("av01.0.08M.08", "opus", "mp4", "webm")
        plan = select_profile(mixed, {}, caps("separate-fmp4-av1-opus"))
        self.assertEqual([r["normalize"] for r in plan["resources"]], [False, True])
        self.assertEqual({t["containerHint"] for t in plan["tracks"]}, {"fmp4"})

    def test_unknown_vk_codecs_are_inspected_not_assumed(self):
        info = media(None, None, "mp4", muxed=True)
        plan = select_profile(info, {}, caps("growing-muxed-fmp4-h264-aac-lc"))
        self.assertTrue(plan["inspectCodecs"])
        self.assertTrue(plan["normalize"])
        self.assertEqual({t["codecHint"] for t in plan["tracks"]}, {"unknown"})
        self.assertIsNone(select_profile(info, {}, caps("separate-fmp4-h264-aac-lc")))


if __name__ == "__main__":
    unittest.main()
