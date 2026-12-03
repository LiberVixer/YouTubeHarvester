"""Deterministic media corpus for installed-Harvester offline acceptance."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


CASES = {
    "h264-aac": [("h264.mp4", "mp4", "avc1", "none"), ("aac.m4a", "m4a", "none", "mp4a.40.2")],
    "vp9-opus": [("vp9.webm", "webm", "vp9", "none"), ("opus.webm", "webm", "none", "opus")],
    "av1-opus": [("av1.mp4", "mp4", "av01.0.00M.08", "none"), ("opus.webm", "webm", "none", "opus")],
    "hevc-aac": [("hevc.mp4", "mp4", "hvc1", "none"), ("aac.m4a", "m4a", "none", "mp4a.40.2")],
    "h264-opus": [("h264.mp4", "mp4", "avc1", "none"), ("opus.webm", "webm", "none", "opus")],
    "vp9-aac": [("vp9.webm", "webm", "vp9", "none"), ("aac.m4a", "m4a", "none", "mp4a.40.2")],
    "av1-aac": [("av1.mp4", "mp4", "av01.0.00M.08", "none"), ("aac.m4a", "m4a", "none", "mp4a.40.2")],
    "vp8-vorbis": [("vp8.webm", "webm", "vp8", "none"), ("vorbis.webm", "webm", "none", "vorbis")],
    "muxed-h264-aac": [("muxed.mp4", "mp4", "avc1", "mp4a.40.2")],
    "muxed-vp9-opus": [("muxed-vp9.webm", "webm", "vp9", "opus")],
    "muxed-av1-opus": [("muxed-av1.mp4", "mp4", "av01.0.00M.08", "opus")],
    "muxed-hevc-aac": [("muxed-hevc.mp4", "mp4", "hvc1", "mp4a.40.2")],
}


def formats(case, base):
    result = []
    for index, (filename, ext, video, audio) in enumerate(CASES[case]):
        item = {"format_id": str(index), "url": base + "/" + filename,
                "protocol": "http", "ext": ext, "vcodec": video, "acodec": audio}
        if video != "none":
            item.update(width=320, height=180, fps=25)
        if audio != "none":
            item["abr"] = 128
        result.append(item)
    return result


def prepare(root):
    from tests.run_foxicmp_offline_acceptance import prepare as prepare_base
    prepare_base(root)
    fragmented = ["-movflags", "+delay_moov+frag_keyframe+default_base_moof", "-frag_duration", "1000000"]
    commands = [
        ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=30", "-c:v", "libx265", "-preset", "ultrafast",
         "-x265-params", "pools=1:frame-threads=1:keyint=25:min-keyint=25:scenecut=0", "-tag:v", "hvc1", *fragmented, "hevc.mp4"],
        ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=30", "-c:v", "libvpx", "-deadline", "realtime",
         "-cpu-used", "8", "-g", "25", "-cluster_time_limit", "1000", "vp8.webm"],
        ["-f", "lavfi", "-i", "anoisesrc=color=white:amplitude=0.02:sample_rate=48000:duration=30:seed=12345",
         "-c:a", "libvorbis", "-ac", "2", "-q:a", "8", "-cluster_time_limit", "1000", "vorbis.webm"],
        ["-i", str(root / "vp9.webm"), "-i", str(root / "opus.webm"), "-map", "0:v", "-map", "1:a",
         "-c", "copy", "-cluster_time_limit", "1000", "muxed-vp9.webm"],
        ["-i", str(root / "av1.mp4"), "-i", str(root / "opus.webm"), "-map", "0:v", "-map", "1:a",
         "-c", "copy", *fragmented, "muxed-av1.mp4"],
        ["-i", str(root / "hevc.mp4"), "-i", str(root / "aac.m4a"), "-map", "0:v", "-map", "1:a",
         "-c", "copy", "-tag:v", "hvc1", *fragmented, "muxed-hevc.mp4"],
    ]
    for command in commands:
        output = command[-1]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *command[:-1], str(root / output)],
                       check=True, capture_output=True, timeout=180)
    manifest = json.loads((root / "fixtures.json").read_text())
    for path in root.iterdir():
        if path.suffix not in {".mp4", ".m4a", ".webm"}:
            continue
        packets = json.loads(subprocess.check_output(["ffprobe", "-v", "quiet", "-show_packets",
            "-show_entries", "packet=pts_time,pos,size", "-of", "json", str(path)]))["packets"]
        manifest["prefixes"][path.name] = max(int(p["pos"]) + int(p["size"]) for p in packets if float(p["pts_time"]) < 15)
        manifest["sha256"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (root / "fixtures.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"cases": list(CASES), "mediaFiles": len(manifest["sha256"])}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", required=True, type=Path)
    prepare(parser.parse_args().prepare)
