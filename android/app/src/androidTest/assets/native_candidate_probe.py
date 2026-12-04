"""Offline functional smoke probe, run with the candidate's own Python runtime."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def probe(args, report):
    import mutagen
    import Cryptodome
    from Cryptodome.Cipher import AES, ARC4
    from Cryptodome.Hash import SHA256
    from mutagen.id3 import APIC, CHAP, ID3, TIT2
    from mutagen.mp4 import MP4

    report.update(python=sys.version, machine=platform.machine(), platform=sys.platform,
                  androidApiLevel=sys.getandroidapilevel() if hasattr(sys, "getandroidapilevel") else None,
                  mutagen=mutagen.version_string, cryptodome=Cryptodome.__version__)
    require(sys.version_info[:2] == (3, 12), "Candidate Python version differs")
    require(mutagen.version_string == args.mutagen_version, "Mutagen version differs")
    require(Cryptodome.__version__ == args.crypto_version, "Cryptodome version differs")
    checks = report["checks"]
    plaintext = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
    key = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
    iv = bytes(range(16))
    encrypted = AES.new(key, AES.MODE_CBC, iv).encrypt(plaintext)
    require(encrypted.hex() == "7649abac8119b246cee98e9b12e9197d", "AES-CBC known-answer failure")
    require(AES.new(key, AES.MODE_CBC, iv).decrypt(encrypted) == plaintext, "AES-CBC decrypt failure")
    encrypted, tag = AES.new(bytes(16), AES.MODE_GCM, nonce=bytes(12)).encrypt_and_digest(bytes(16))
    require(encrypted.hex() == "0388dace60b6a392f328c2b971b2fe78", "AES-GCM known-answer failure")
    require(tag.hex() == "ab6e47d42cec13bdf53a67b21257bddf", "AES-GCM tag failure")
    require(AES.new(bytes(16), AES.MODE_GCM, nonce=bytes(12)).decrypt_and_verify(encrypted, tag) == bytes(16),
            "AES-GCM decrypt failure")
    try:
        AES.new(bytes(16), AES.MODE_GCM, nonce=bytes(12)).decrypt_and_verify(encrypted, bytes(16))
    except ValueError:
        pass
    else:
        raise ValueError("AES-GCM accepted a corrupt tag")
    require(ARC4.new(b"Key").encrypt(b"Plaintext").hex() == "bbf316e8d940af0ad3", "ARC4 known-answer failure")
    require(SHA256.new(b"abc").hexdigest() == hashlib.sha256(b"abc").hexdigest(), "SHA-256 failure")
    checks.append("Native AES-CBC/GCM, authentication rejection, ARC4 and SHA-256")

    def run(binary, *arguments):
        result = subprocess.run([str(binary), *map(str, arguments)], capture_output=True, text=True, timeout=90)
        report["commands"].append({"tool": Path(binary).name, "arguments": list(map(str, arguments)),
                                   "exitCode": result.returncode, "stderr": result.stderr[-4000:]})
        require(result.returncode == 0, f"{binary}: {result.stderr[-4000:]}")
        return result.stdout

    for binary, name in ((args.ffmpeg, "ffmpeg"), (args.ffprobe, "ffprobe")):
        banner = run(binary, "-version").splitlines()[0]
        report[name + "Banner"] = banner
        require(banner.startswith(f"{name} version {args.ffmpeg_version} "), "FFmpeg tool version differs: " + banner)
    checks.append("Both candidate FFmpeg tool versions")

    with tempfile.TemporaryDirectory(prefix="yth-native-smoke-", dir=args.workspace) as temporary:
        folder = Path(temporary)
        sample, final = folder / "sample.mp4", folder / "final.mp4"
        subtitle, chapters = folder / "subtitle.srt", folder / "chapters.ffmeta"
        cover, image = folder / "cover.jpg", folder / "cover.ppm"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:00,800\nNative runtime subtitle\n", encoding="utf-8")
        chapters.write_text(";FFMETADATA1\ntitle=Native candidate\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=500\ntitle=First\n"
                            "[CHAPTER]\nTIMEBASE=1/1000\nSTART=500\nEND=1200\ntitle=Second\n", encoding="utf-8")
        image.write_bytes(b"P6\n32 32\n255\n" + bytes([80, 160, 220]) * (32 * 32))
        run(args.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x64:rate=5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1.2",
            "-threads", "1", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", sample)
        run(args.ffmpeg, "-v", "error", "-y", "-i", image, "-frames:v", "1", cover)
        run(args.ffmpeg, "-v", "error", "-y", "-i", sample, "-i", subtitle, "-i", cover, "-i", chapters,
            "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0", "-map", "2:v:0", "-map_metadata", "3",
            "-map_chapters", "3", "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
            "-disposition:v:1", "attached_pic", final)
        details = json.loads(run(args.ffprobe, "-v", "error", "-show_streams", "-show_chapters", "-of", "json", final))
        streams = details["streams"]
        for codec in ("h264", "aac", "mov_text"):
            require(any(s["codec_name"] == codec for s in streams), "Missing final stream: " + codec)
        require(any(s.get("disposition", {}).get("attached_pic") == 1 for s in streams), "Missing attached MP4 cover")
        require([c["tags"]["title"] for c in details["chapters"]] == ["First", "Second"], "MP4 chapters differ")
        run(args.ffmpeg, "-v", "error", "-i", final, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")
        checks.append("H.264/AAC processing and decode; MP4 subtitles, chapters and attached cover")
        tags = MP4(final)
        require(tags.tags and tags.tags.get("covr"), "Mutagen cannot read the MP4 cover")
        tags["\xa9ART"] = ["Harvester native probe"]
        tags.save()
        require(MP4(final)["\xa9ART"] == ["Harvester native probe"], "Mutagen MP4 tag roundtrip failure")
        tagged = folder / "id3-test.bin"
        tags = ID3()
        tags.add(TIT2(encoding=3, text=["Native probe"]))
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="cover", data=cover.read_bytes()))
        tags.add(CHAP(element_id="ch1", start_time=0, end_time=1200, start_offset=0xFFFFFFFF, end_offset=0xFFFFFFFF,
                      sub_frames=[TIT2(encoding=3, text=["Chapter"])]))
        tags.save(tagged)
        loaded = ID3(tagged)
        require(loaded["TIT2"].text == ["Native probe"] and loaded.getall("APIC") and loaded.getall("CHAP"),
                "Mutagen ID3 title/cover/chapter roundtrip failure")
        checks.append("Mutagen MP4 and ID3 metadata/cover/chapter roundtrips")
        playlist = folder / "local.m3u8"
        run(args.ffmpeg, "-v", "error", "-y", "-i", sample, "-c", "copy", "-f", "hls", "-hls_time", "0.5",
            "-hls_list_size", "0", "-hls_segment_filename", folder / "segment-%03d.ts", playlist)
        run(args.ffmpeg, "-v", "error", "-i", playlist, "-f", "null", "-")
        webm = folder / "test.webm"
        run(args.ffmpeg, "-v", "error", "-y", "-i", sample, "-threads", "1", "-c:v", "libvpx-vp9",
            "-deadline", "realtime", "-cpu-used", "8", "-c:a", "libopus", webm)
        run(args.ffmpeg, "-v", "error", "-i", webm, "-f", "null", "-")
        checks.append("Offline local HLS and VP9/Opus WebM processing and decode")
        for codec, options in (
            ("libaom-av1", ["-cpu-used", "8", "-crf", "45", "-b:v", "0"]),
            ("libx265", ["-x265-params", "pools=none:frame-threads=1:log-level=error"]),
        ):
            encoded = folder / (codec + ".mp4")
            run(args.ffmpeg, "-v", "error", "-y", "-i", sample, "-threads", "1", "-c:v", codec,
                *options, "-c:a", "copy", encoded)
            run(args.ffmpeg, "-v", "error", "-i", encoded, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")
        checks.append("AV1/AAC and HEVC/AAC MP4 processing and decode")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ffmpeg", "ffprobe", "workspace", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ffmpeg-version", required=True)
    parser.add_argument("--mutagen-version", required=True)
    parser.add_argument("--crypto-version", required=True)
    args = parser.parse_args()
    report = {"passed": False, "checks": [], "commands": [], "networkRequired": False,
              "scope": "Offline native smoke on the reported host/ABI, not UI acceptance or a full format matrix",
              "publicationApproved": False}
    try:
        probe(args, report)
        report["passed"] = True
    except Exception as error:
        report["error"] = str(error)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "commands"}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
