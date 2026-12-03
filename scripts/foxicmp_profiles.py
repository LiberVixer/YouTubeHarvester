"""Plan local playback from the installed player's advertised scalar profiles."""
from __future__ import annotations

import copy
import math
from functools import lru_cache
from pathlib import Path

from scripts.foxicmp.progressive_client import ProgressiveClient


@lru_cache(maxsize=4)
def _capabilities(executable, size, modified):
    # API discovery is a short-lived CLI query, not a player GUI launch.
    return ProgressiveClient(executable).info


def player_capabilities(player):
    path = Path(player).resolve(strict=True)
    metadata = path.stat()
    return copy.deepcopy(_capabilities(str(path), metadata.st_size, metadata.st_mtime_ns))


def video_codec(value):
    value = str(value or "").lower()
    for prefixes, codec in ((("avc1", "avc3", "h264"), "h264"),
                            (("hvc1", "hev1", "hevc"), "hevc"),
                            (("av01", "av1"), "av1"), (("vp09", "vp9"), "vp9"),
                            (("vp08", "vp8"), "vp8")):
        if any(value == prefix or value.startswith(prefix + ".") for prefix in prefixes):
            return codec
    return None


def audio_codec(value):
    return {"mp4a.40.2": "aac-lc", "aac": "aac-lc", "opus": "opus", "vorbis": "vorbis"}.get(str(value or "").lower())


def container(ext):
    return "fmp4" if ext in {"mp4", "m4a"} else "webm" if ext == "webm" else None


def select_profile(info, params, capabilities):
    """Never change selected formats/URLs; return only a supported playback plan."""
    duration = info.get("duration")
    if (info.get("is_live") or info.get("has_drm") or type(duration) not in (int, float)
            or not math.isfinite(duration) or not 0 < duration < 2**63 / 10000000
            or any(params.get(k) for k in ("simulate", "skip_download", "external_downloader", "allow_unplayable_formats"))):
        return None
    playback = capabilities.get("schema2Playback", {})
    if (2 not in capabilities.get("playbackSchemaVersions", [])
            or capabilities.get("readerLeaseProtocol") != 1
            or playback.get("integrity", {}).get("algorithm") != "sha256"):
        return None
    supported = playback.get("profiles", [])
    formats = info.get("requested_formats") or [info]
    if len(formats) not in (1, 2) or any(
            f.get("protocol") not in {"http", "https"} or f.get("fragments") or f.get("has_drm")
            or container(f.get("ext")) is None for f in formats):
        return None
    if len(formats) == 2:
        if str(formats[0].get("format_id")) == str(formats[1].get("format_id")):
            return None
        videos = [f for f in formats if video_codec(f.get("vcodec")) and f.get("acodec") == "none"]
        audios = [f for f in formats if audio_codec(f.get("acodec")) and f.get("vcodec") == "none"]
        if len(videos) != 1 or len(audios) != 1:
            return None
        video, audio = videos[0], audios[0]
        vc, ac = container(video["ext"]), container(audio["ext"])
        codecs = (video_codec(video["vcodec"]), audio_codec(audio["acodec"]))
        profile = "separate-" + (vc if vc == ac else vc + "-" + ac) + "-" + "-".join(codecs)
        normalized = "separate-fmp4-" + "-".join(codecs)
        normalize = "webm" in (vc, ac) and normalized in supported
        if profile not in supported and not normalize:
            return None
        return {"profile": normalized if normalize else profile, "originalProfile": profile, "muxed": False,
                "normalize": normalize, "coverMetadataOnly": playback.get("coverMetadataOnly") is True,
                # Older Classic adapters crash on valid empty subtitle labels.
                "liveSubtitles": capabilities.get("edition") != "classic"
                                 or playback.get("subtitles", {}).get("emptyLabel") is True,
                "resources": [{"id": "video", "formatId": str(video["format_id"]), "container": vc, "normalize": normalize and vc == "webm"},
                              {"id": "audio", "formatId": str(audio["format_id"]), "container": ac, "normalize": normalize and ac == "webm"}],
                "tracks": [{"id": kind, "kind": kind, "codecHint": codec,
                            "containerHint": "fmp4" if normalize else hint, "resourceId": kind}
                           for kind, codec, hint in (("video", codecs[0], vc), ("audio", codecs[1], ac))]}
    source = formats[0]
    video, audio = video_codec(source.get("vcodec")), audio_codec(source.get("acodec"))
    if (not video and not audio and source.get("vcodec") is None and source.get("acodec") is None
            and source.get("ext") == "mp4"):
        candidates = [p for p in supported if p.startswith(("growing-muxed-fmp4-", "growing-muxed-mp4-"))]
        if candidates:
            normalize = any(p.startswith("growing-muxed-fmp4-") for p in candidates)
            return {"profile": "inspect-muxed-mp4", "muxed": True, "inspectCodecs": True,
                    "normalize": normalize, "alternatives": candidates,
                    "resources": [{"id": "media", "formatId": str(source["format_id"]), "container": "fmp4", "normalize": normalize}],
                    "tracks": [{"id": kind, "kind": kind, "codecHint": "unknown", "containerHint": "fmp4-muxed", "resourceId": "media"}
                               for kind in ("video", "audio")]}
    if not video or not audio:
        return None
    hint = container(source["ext"])
    profile = f"growing-muxed-{hint}-{video}-{audio}"
    separate = f"separate-fmp4-{video}-{audio}"
    if separate in supported:
        # One network source, two lossless local outputs with live subtitle support.
        return {"profile": separate, "originalProfile": profile, "muxed": True,
                "splitMuxed": True, "normalize": True, "coverMetadataOnly": playback.get("coverMetadataOnly") is True,
                "liveSubtitles": capabilities.get("edition") != "classic"
                                 or playback.get("subtitles", {}).get("emptyLabel") is True,
                "resources": [{"id": "media", "formatId": str(source["format_id"]),
                               "container": hint, "normalize": True}],
                "tracks": [{"id": kind, "kind": kind, "codecHint": codec,
                            "containerHint": "fmp4", "resourceId": kind}
                           for kind, codec in (("video", video), ("audio", audio))]}
    ordinary = "growing-muxed-mp4-h264-aac-lc"
    alternatives = [p for p in (profile, ordinary if (hint, video, audio) == ("fmp4", "h264", "aac-lc") else "") if p in supported]
    if not alternatives:
        return None
    normalize = hint == "fmp4" and profile in supported
    return {"profile": alternatives[0], "alternatives": alternatives, "muxed": True,
            "normalize": normalize,
            "resources": [{"id": "media", "formatId": str(source["format_id"]), "container": hint, "normalize": normalize}],
            "tracks": [{"id": kind, "kind": kind, "codecHint": codec,
                        "containerHint": hint + "-muxed", "resourceId": "media"}
                       for kind, codec in (("video", video), ("audio", audio))]}
