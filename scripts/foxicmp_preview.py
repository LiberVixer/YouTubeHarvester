"""Desktop schema-2 bridge. Only an explicit request opens a player."""
from __future__ import annotations

import copy
import json
import math
import os
import shutil
import stat
import subprocess
import sys
import time
import uuid
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from pathlib import Path

from scripts.foxicmp.progressive_client import ApiError, ProgressiveClient
from scripts.foxicmp.progressive_integrity import (
    externalize_integrity,
    protect_snapshot,
)
from scripts.foxicmp.progressive_v2 import V2PreviewSession
from scripts.progressive_session import Session, _atoms, _head, atomic_json, read_json

BLOCK_BYTES = 4 * 1024 * 1024
SUBTITLE_BYTES = 4 * 1024 * 1024
SUBTITLE_SOURCE_BYTES = 16 * 1024 * 1024
TERMINAL = {"complete", "cancelled", "failed"}


def bundled_player(app_dir=None):
    root = Path(app_dir or os.environ.get("YTD_APP_DIR") or
                (Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]))
    explicit = os.environ.get("YTD_FOXICMP_PLAYER", "")
    if explicit:
        candidate = Path(explicit).expanduser()
        return candidate.resolve() if candidate.is_file() else None
    names = ("foxicmp-qt", "FoxicMP/foxicmp-qt", "foxicmp/foxicmp-qt", "FoxicMP/AppRun", "FoxicMP.AppImage")
    if os.name == "nt":
        qt = ("FoxicMPq/FoxicMPq.exe", "FoxicMPq/foxicmp-qt.exe", "FoxicMP/FoxicMPq.exe", "FoxicMPq.exe", "foxicmp-qt.exe")
        classic = ("FoxicMP/FoxicMP64.exe", "FoxicMP/FoxicMP.exe", "FoxicMP64.exe", "FoxicMP.exe")
        edition = os.environ.get("YTD_FOXICMP_EDITION", "auto")
        names = classic if edition == "classic" else qt if edition == "qt" else qt + classic
    roots = [root]
    if getattr(sys, "frozen", False):
        # PyInstaller's resources live in _internal, players beside the EXE.
        executable_root = Path(sys.executable).resolve().parent
        if executable_root not in roots:
            roots.append(executable_root)
    for directory in roots:
        for name in names:
            candidate = directory / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate.resolve()
    return None


def session_roots(temp_dir):
    default = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "YouTubeHarvester" / "Cache" if os.name == "nt" else Path.home() / ".cache" / "YTD"
    cache = Path(os.environ.get("YTD_CACHE_DIR") or default)
    return [Path(temp_dir).resolve() / "foxicmp-sessions", cache.resolve() / "foxicmp-sessions"]


def private_session_root(temp_dir):
    # Shared VirtualBox/Windows folders may ignore chmod; keep IPC/media on a
    # local private filesystem rather than weakening the player's path checks.
    for root in session_roots(temp_dir):
        try:
            if os.name == "nt":
                from scripts.foxicmp_windows import private_root
                return private_root(root)
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
            info = root.stat()
            if not root.is_symlink() and info.st_uid == os.getuid() and not info.st_mode & 0o077:
                return root
        except (OSError, ValueError):
            continue
    raise OSError("No private filesystem available for FoxicMP preview")


def player_profile(root):
    if os.name == "nt":
        from scripts.foxicmp_windows import private_root
        # Keep discovery replies within the API bound even with long download
        # paths. Qt profiles need not share the physical media directory.
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "YTH" / "p"
        private_root(base)
        return private_root(base / Path(root).name)
    profile = Path(root) / "player-profile"
    profile.mkdir(mode=0o700, exist_ok=True)
    return profile


def checked_session(path, temp_dir):
    path = Path(path)
    if path.name != "session.json" or path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Invalid preview path")
    path = path.resolve(strict=True)
    if path.parent.parent not in session_roots(temp_dir) or len(path.parent.name) != 32:
        raise ValueError("Preview is outside the download session directory")
    for item in (path.parent, path):
        if os.name == "nt":
            from scripts.foxicmp_windows import require_private
            require_private(item)
            continue
        info = item.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Preview must belong to the current user and be private")
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Invalid preview manifest")
    return path


def preview_status(path, temp_dir):
    path = checked_session(path, temp_dir)
    result = read_json(path.parent / "preview.json")
    if result.get("sessionId") != read_json(path).get("sessionId"):
        raise ValueError("Preview identity changed")
    if time.time() - float(result.get("updatedAt", 0)) > 15:
        return {"state": "unavailable", "ready": False}
    return result


def request_playback(path, temp_dir):
    path = checked_session(path, temp_dir)
    current = preview_status(path, temp_dir)
    if current.get("ready") is not True:
        raise ValueError("Preview is not ready")
    atomic_json(path.parent / "play-request.json", {
        "sessionId": current["sessionId"], "nonce": uuid.uuid4().hex,
    })


def save_metadata(root, info):
    # No CDN addresses, cookies, request headers or extractor internals in the sidecar.
    chapters = []
    for row in info.get("chapters") or []:
        if not isinstance(row, dict):
            continue
        start, end = row.get("start_time"), row.get("end_time")
        if all(type(x) in (int, float) and math.isfinite(x) for x in (start, end)) and 0 <= start < end < 2**63 / 10000000:
            chapters.append({"start100ns": str(round(start * 10000000)),
                             "end100ns": str(round(end * 10000000)), "title": str(row.get("title") or "")[:80]})
    atomic_json(root / "metadata.json", {"title": str(info.get("title") or "")[:1000],
                "uploader": str(info.get("uploader") or "")[:1000], "chapters": chapters[:128]})


def save_auxiliary(root, info, ffmpeg):
    resources, tracks = [], []
    cover = None
    for thumb in reversed(info.get("thumbnails") or []):
        path = Path(thumb.get("filepath") or "")
        try:
            if path.is_symlink() or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                continue
            with path.open("rb") as stream:
                data = stream.read(4 * 1024 * 1024 + 1)
            if not data or len(data) > 4 * 1024 * 1024:
                continue
            name = "cover" + path.suffix.lower()
            with (root / name).open("xb") as target:
                target.write(data)
            cover = "cover"
            resources.append({"id": cover, "name": name, "length": str(len(data)), "state": "complete",
                              "ranges": [{"offset": "0", "length": str(len(data))}]})
            break
        except OSError:
            continue
    for i, (language, sub) in enumerate(list((info.get("requested_subtitles") or {}).items())[:4]):
        source = Path(sub.get("filepath") or "")
        name, rid = "subtitle-" + str(i) + ".srt", "subtitle-" + str(i)
        target = root / name
        try:
            source_limit = SUBTITLE_BYTES if source.suffix.lower() == ".srt" else SUBTITLE_SOURCE_BYTES
            if source.is_symlink() or not source.is_file() or source.stat().st_size > source_limit:
                continue
            if source.suffix.lower() == ".srt":
                with target.open("xb") as out:
                    out.write(source.read_bytes())
            elif ffmpeg:
                subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-n", "-i", str(source), str(target)],
                    check=True, timeout=5, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                continue
            size = target.stat().st_size
            if not 0 < size <= SUBTITLE_BYTES:
                continue
            target.read_text(encoding="utf-8-sig")
            resources.append({"id": rid, "name": name, "length": str(size), "state": "complete",
                              "ranges": [{"offset": "0", "length": str(size)}]})
            tracks.append({"id": rid, "kind": "subtitle", "required": False, "codecHint": "srt",
                           "containerHint": "srt", "initializationReady": True, "state": "complete",
                           "language": str(language)[:64], "default": not tracks, "source": {"resourceId": rid}})
        except (OSError, UnicodeError, subprocess.SubprocessError):
            continue  # A missing optional sidecar never changes the primary download.
    atomic_json(root / "auxiliary.json", {"resources": resources, "tracks": tracks, "cover": cover})


def playable_buffer(root, snapshot):
    directory = os.environ.get("YTD_FFMPEG_DIR", "")
    probe = Path(directory) / ("ffprobe.exe" if os.name == "nt" else "ffprobe") if directory else None
    probe = str(probe) if probe and probe.is_file() else shutil.which("ffprobe")
    if not probe:
        raise RuntimeError("ffprobe is required for bounded preview readiness")
    seconds = min(10, int(snapshot["timeline"]["duration"]) / 10000000)
    for resource in snapshot["resources"]:
        prefix = int(resource["ranges"][0]["length"])
        try:
            result = subprocess.run([probe, "-v", "quiet", "-protocol_whitelist", "file,pipe",
                "-probesize", "1048576", "-analyzeduration", "10000000",
                "-read_intervals", "%+#4096", "-show_packets", "-show_streams",
                "-show_entries", "packet=pts_time,duration_time,pos,size,stream_index:stream=index,codec_type,codec_name",
                "-of", "json", str(root / resource["name"])],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=2, check=False,
                creationflags=0x08000000 if os.name == "nt" else 0)
            details = json.loads(result.stdout)
            for track in snapshot["tracks"]:
                if track["source"].get("resourceId") != resource["id"]:
                    continue
                codec = "aac" if track["codecHint"] == "aac-lc" else track["codecHint"]
                streams = [s["index"] for s in details.get("streams", [])
                           if s.get("codec_type") == track["kind"] and s.get("codec_name") == codec]
                if len(streams) != 1:
                    return False
                # Physical bytes not published by the writer never count as a buffer.
                packets = [p for p in details.get("packets", []) if p.get("stream_index") == streams[0]
                           and 0 <= int(p["pos"]) and int(p["pos"]) + int(p["size"]) <= prefix]
                end = max((float(p["pts_time"]) + float(p.get("duration_time", 0)) for p in packets), default=0)
                if not math.isfinite(end) or end < seconds - .05:
                    return False
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            return False
    return True


class WriterSession(Session):
    """Keep the legacy writer bookkeeping, but never expose its v1 document to FoxicMP."""

    def __init__(self, *args, video_codec="h264", plan=None, **kwargs):
        if plan is None and video_codec not in {"h264", "av1"}:
            raise ValueError("Unsupported preview video codec")
        super().__init__(*args, **kwargs)
        if plan is not None:
            resources = list(self.document["tracks"].values())
            if len(resources) != len(plan["resources"]):
                raise ValueError("Playback plan does not match physical sources")
            self.document["tracks"] = {spec["id"]: {**resource, "container": spec["container"]}
                                       for spec, resource in zip(plan["resources"], resources)}
            self.document["previewPlan"] = copy.deepcopy(plan)
            self.document["sessionDirectory"] = str(self.root.resolve())
        else:
            self.document["tracks"]["video"]["codecHint"] = video_codec
        self.document["writerInstanceId"] = uuid.uuid4().hex
        self.publish()
        if os.name != "nt":
            self.path.chmod(0o600)

    def publish(self):
        super().publish()
        if os.name != "nt":
            self.path.chmod(0o600)

    def ready(self):
        try:
            return read_json(self.root / "preview.json").get("ready") is True
        except (OSError, ValueError):
            return False

    def inspect_track(self, track, path, prefix, total, kind):
        if "previewPlan" not in self.document:
            return super().inspect_track(track, path, prefix, total, kind)
        # FFprobe gates the actual stream buffer; the native API validates the
        # confirmed bytes on Play. Do not duplicate its WebM/codec parsers here.
        track["initializationReady"] = prefix >= 32


def planned_snapshot(writer, previous):
    sources = copy.deepcopy(writer["tracks"])
    plan = writer["previewPlan"]
    if plan.get("normalize"):
        try:
            playback = read_json(Path(writer["sessionDirectory"]) / "playback.json")
        except FileNotFoundError:
            return None
        if playback.get("error"):
            raise ValueError(playback["error"])
        if plan.get("splitMuxed"):
            if not {"video", "audio"} <= playback["tracks"].keys():
                return None
            sources = {kind: playback["tracks"][kind] for kind in ("video", "audio")}
        else:
            for spec in plan["resources"]:
                if not spec.get("normalize"):
                    continue
                if spec["id"] not in playback["tracks"]:
                    return None
                sources[spec["id"]] = playback["tracks"][spec["id"]]
    if not all(t["initializationReady"] and (plan.get("normalize") or t.get("expectedTotalBytes")
               or plan.get("growingLocalFragments") and t.get("fragmented") and t.get("container")=="fmp4") for t in sources.values()):
        return None
    tracks = copy.deepcopy(plan["tracks"])
    if plan["muxed"] and not plan.get("splitMuxed") and plan["resources"][0]["container"] == "fmp4":
        # An ordinary head-indexed MP4 and an fMP4 need different native paths.
        source = sources["media"]
        head = _head(Path(writer["sessionDirectory"]) / source["path"], source["availablePrefixBytes"], source["expectedTotalBytes"])
        if not head:
            return None
        fragmented = b"mvex" in _atoms(head[0])
        if plan.get("inspectCodecs"):
            probe_dir = os.environ.get("YTD_FFMPEG_DIR", "")
            executable = str(Path(probe_dir) / ("ffprobe.exe" if os.name == "nt" else "ffprobe")) if probe_dir else shutil.which("ffprobe")
            if not executable:
                return None
            try:
                result = subprocess.run([executable, "-v", "quiet", "-protocol_whitelist", "file,pipe",
                                         "-show_streams", "-show_entries", "stream=codec_type,codec_name,profile", "-of", "json",
                                         str(Path(writer["sessionDirectory"]) / source["path"])],
                                        stdin=subprocess.DEVNULL, capture_output=True, timeout=2, check=False,
                                        creationflags=0x08000000 if os.name == "nt" else 0)
                streams = json.loads(result.stdout).get("streams", [])
            except (subprocess.SubprocessError, ValueError):
                return None
            for track in tracks:
                matches = [s for s in streams if s.get("codec_type") == track["kind"]]
                if len(matches) != 1:
                    return None
                codec = matches[0].get("codec_name")
                if codec == "aac":
                    if matches[0].get("profile") != "LC":
                        return None
                    codec = "aac-lc"
                track["codecHint"] = codec
        profile = (f"growing-muxed-fmp4-{tracks[0]['codecHint']}-{tracks[1]['codecHint']}" if fragmented
                   else "growing-muxed-mp4-h264-aac-lc")
        if (not fragmented and (tracks[0]["codecHint"], tracks[1]["codecHint"]) != ("h264", "aac-lc")) or profile not in plan["alternatives"]:
            return None
        for track in tracks:
            track["containerHint"] = "fmp4-muxed" if fragmented else "mp4-muxed"
    duration = str(writer["duration100ns"]) if previous is None else previous["timeline"]["duration"]
    if plan["muxed"] and previous is None:
        # Extractor duration can be rounded below the actual final AAC packet.
        # A complete ordinary-MP4 head index describes the full source timeline
        # even before its media bytes arrive. Never infer it from a growing tail.
        original = writer["tracks"]["media"]
        path = Path(writer["sessionDirectory"]) / original["path"]
        head = _head(path, original["availablePrefixBytes"], original["expectedTotalBytes"])
        if head and b"mvex" not in _atoms(head[0]):
            probe_dir = os.environ.get("YTD_FFMPEG_DIR", "")
            executable = str(Path(probe_dir) / ("ffprobe.exe" if os.name == "nt" else "ffprobe")) if probe_dir else shutil.which("ffprobe")
            if not executable:
                return None
            try:
                details = subprocess.run([executable, "-v", "quiet", "-protocol_whitelist", "file,pipe", "-show_entries",
                    "stream=codec_type,start_time,duration:format=duration", "-of", "json", str(path)],
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=2, check=False,
                    creationflags=0x08000000 if os.name == "nt" else 0)
                metadata = json.loads(details.stdout)
                ends = [Decimal(s["duration"]) + Decimal(s.get("start_time", "0")) for s in metadata.get("streams", [])
                        if s.get("codec_type") in {"video", "audio"} and "duration" in s]
                if not ends or not all(t.is_finite() and 0 < t < Decimal(2**63) / 10000000 for t in ends):
                    return None
                duration = str(max(int(duration), int((max(ends) * 10000000).to_integral_value(rounding=ROUND_CEILING))
                                   - writer.get("timestampOffset100ns", 0)))
            except (subprocess.SubprocessError, ValueError, InvalidOperation):
                return None
    model = {"schemaVersion": 2, "sessionId": writer["sessionId"], "generation": "1",
             "revision": "1" if previous is None else str(int(previous["revision"]) + 1),
             "writer": {"instanceId": writer["writerInstanceId"],
                        "state": writer["state"] if writer["state"] in TERMINAL else "downloading"},
             "timeline": {"timebase": {"numerator": 1, "denominator": 10000000}, "live": False,
                          "duration": duration, "timestampOffset": str(writer.get("timestampOffset100ns", 0))},
             "resources": [], "tracks": []}
    old = {r["id"]: r for r in previous["resources"]} if previous else {}
    for rid, source in sources.items():
        prefix = source["availablePrefixBytes"]
        if previous and source["state"] != "complete":
            quantum = max(16384, min(BLOCK_BYTES, math.ceil(source["expectedTotalBytes"] / 128))) if source.get("expectedTotalBytes") else 65536
            prefix = max(int(old[rid]["ranges"][0]["length"]), prefix // quantum * quantum)
        model["resources"].append({"id": rid, "name": source["path"], "length": str(source["expectedTotalBytes"]) if source.get("expectedTotalBytes") else None,
            "state": source["state"], "ranges": [{"offset": "0", "length": str(prefix)}]})
    for track in tracks:
        rid = track.pop("resourceId")
        model["tracks"].append({**track, "source": {"resourceId": rid}, "required": True,
                                "initializationReady": True, "state": sources[rid]["state"]})
    return model


def make_snapshot(writer, previous=None):
    tracks = writer["tracks"]
    if writer["state"] in {"failed", "cancelled"} and previous is None:
        return None
    if "previewPlan" in writer:
        return planned_snapshot(writer, previous)
    if not all(t["initializationReady"] and t.get("fragmented") and t.get("expectedTotalBytes")
               for t in tracks.values()):
        return None
    duration = writer.get("duration100ns")
    if type(duration) is not int or not 0 < duration < 2**63:
        return None
    state = writer["state"] if writer["state"] in TERMINAL else "downloading"
    model = {"schemaVersion": 2, "sessionId": writer["sessionId"], "generation": "1",
             "revision": "1" if previous is None else str(int(previous["revision"]) + 1),
             "writer": {"instanceId": writer["writerInstanceId"], "state": state},
             "timeline": {"timebase": {"numerator": 1, "denominator": 10000000},
                          "live": False, "duration": str(duration), "timestampOffset": "0"},
             "resources": [], "tracks": []}
    old = {r["id"]: r for r in previous["resources"]} if previous else {}
    for kind, track in tracks.items():
        prefix = track["availablePrefixBytes"]
        if previous and track["state"] != "complete":
            # Publish bounded append blocks, not a new tiny digest for every progress hook.
            quantum = max(16384, min(BLOCK_BYTES, math.ceil(track["expectedTotalBytes"] / 128)))
            prefix = max(int(old[kind]["ranges"][0]["length"]), prefix // quantum * quantum)
        model["resources"].append({"id": kind, "name": track["path"],
            "length": str(track["expectedTotalBytes"]), "state": track["state"],
            "ranges": [{"offset": "0", "length": str(prefix)}]})
        model["tracks"].append({"id": kind, "kind": kind, "required": True,
            "codecHint": track.get("codecHint", "h264") if kind == "video" else "aac-lc", "containerHint": "fmp4",
            "initializationReady": True, "state": track["state"], "source": {"resourceId": kind}})
    return model


class PreviewBroker:
    def __init__(self, path, owner, player, client_factory=ProgressiveClient, buffer_check=playable_buffer, *, stop_file=None):
        self.path, self.root, self.owner, self.player = Path(path), Path(path).parent, owner, player
        self.client_factory = client_factory
        self.previous = self.wire = self.preview = self.client = None
        self.last_writer_revision = None
        self.last_nonce = None
        self.last_sent = None
        self.error = ""
        self.disabled = False
        self.uncertain = False
        self.receipt = None
        self.title = ""
        self.buffer_check = buffer_check
        self.buffer_ready = False
        self.awaiting_reconnect = False
        self.stop_file = Path(stop_file) if stop_file else None

    def status(self, state, ready=False):
        writer = read_json(self.path)
        atomic_json(self.root / "preview.json", {"sessionId": writer["sessionId"], "state": state,
                    "ready": bool(ready), "error": self.error, "updatedAt": time.time()})

    def reconcile(self):
        # A lost start reply is not permission to create another reader or remove files.
        readers = self.client.readers(self.previous["sessionId"], 1)
        active = [r for r in readers if not r.get("released") and
                  r.get("writerInstanceId") == self.previous["writer"]["instanceId"]]
        if len(active) != 1:
            raise RuntimeError("Ambiguous player reader; source files retained")
        reader_id = active[0].get("readerId")
        if not isinstance(reader_id, str) or len(reader_id) != 32:
            raise RuntimeError("Invalid player reader; source files retained")
        self.preview.reader_id = reader_id
        self.preview.started = True
        self.preview.uncertain = False
        self.preview.last = copy.deepcopy(self.wire)
        self.uncertain = False
        atomic_json(self.root / "reader.json", {"readerId": reader_id, "sessionId": self.previous["sessionId"]})

    def tick(self):
        writer = read_json(self.path)
        terminal = writer["state"] in TERMINAL
        request = self.root / "play-request.json"
        control = read_json(request) if request.exists() else {}
        requested = (control.get("sessionId") == writer["sessionId"]
                     and control.get("nonce") and control["nonce"] != self.last_nonce)
        if self.disabled:
            if self.preview and self.preview.started:
                receipt = self.preview.close()
                if receipt.get("released") is True:
                    atomic_json(self.root / "release.json", receipt)
            self.status("unavailable")
            return terminal
        if self.uncertain:
            self.reconcile()
        if self.preview and self.preview.started:
            # Reader receipts outlive playback sessions. Inspect them before any
            # update/status call, which may fail after a normal close/replacement.
            try:
                if self.awaiting_reconnect and requested:
                    # Only a fresh user click may restart a closed player. The
                    # restarted native registry verifies the old lease first.
                    self.client.ensure_running()
                reader = self.client.reader_status(self.preview.reader_id)
            except ApiError as error:
                if error.code != "player_closing":
                    raise  # Unknown/busy registry state is not a release proof.
                self.awaiting_reconnect = True
                self.error = ""
                self.status("ready" if self.wire is not None and not terminal else "unavailable",
                            self.wire is not None and not terminal)
                return terminal  # Retain the reader; closing is not a release acknowledgement.
            except (OSError, RuntimeError):
                self.awaiting_reconnect = True
                ready = self.wire is not None and not terminal
                self.status("ready" if ready else "unavailable", ready)
                return terminal  # Retain all files; never manufacture a release receipt.
            self.awaiting_reconnect = False
            self.error = ""
            if reader.get("released") is True:
                self.receipt = {"released": True, "reader": reader}
                atomic_json(self.root / "release.json", self.receipt)
                try:
                    self.client.forget_reader(self.preview.reader_id)
                except (OSError, RuntimeError):
                    pass
                if terminal:
                    self.status("released")
                    return True
                self.preview = None
                self.receipt = None
                self.last_sent = None
                if not requested:
                    self.status("ready", True)
                    return False
        # Retry exactly the pending revision after an ambiguous update timeout.
        if self.preview and self.wire and self.last_sent != self.wire["revision"]:
            self.preview.publish(self.wire)
            self.last_sent = self.wire["revision"]
        playback_path = self.root / "playback.json"
        playback_revision = playback_path.stat().st_mtime_ns if playback_path.exists() else 0
        changed = (writer["revision"] != self.last_writer_revision
                   or playback_revision != getattr(self, "last_playback_revision", 0))
        if changed and not self.disabled:
            draft = make_snapshot(writer, self.previous)
            if draft and not self.buffer_ready:
                self.buffer_ready = self.buffer_check(self.root, draft)
                if not self.buffer_ready:
                    draft = None
            if draft:
                meta = read_json(self.root / "metadata.json")
                duration = int(draft["timeline"]["duration"])
                chapters = sorted((c for c in meta.get("chapters", []) if 0 <= int(c["start100ns"]) <= duration),
                                  key=lambda c: int(c["start100ns"]))
                draft["metadata"] = {"revision": "1", "title": meta.get("title", ""), "chapters": [
                    {"id": "chapter-" + str(i), "time": c["start100ns"], "title": c["title"]}
                    for i, c in enumerate(chapters)]}
                try:
                    auxiliary = read_json(self.root / "auxiliary.json")
                except FileNotFoundError:
                    auxiliary = {}
                # The current Qt media bridge rejects untracked cover resources.
                # Keep the cover locally for Harvester/final muxing, not in this playback profile.
                plan = writer.get("previewPlan", {})
                if (not plan.get("muxed") or plan.get("splitMuxed")) and plan.get("liveSubtitles", True):
                    draft["resources"].extend(r for r in auxiliary.get("resources", []) if r["id"] != auxiliary.get("cover"))
                    draft["tracks"].extend(auxiliary.get("tracks", []))
                if plan.get("coverMetadataOnly") and auxiliary.get("cover"):
                    cover_id = auxiliary["cover"]
                    draft["resources"].extend(r for r in auxiliary.get("resources", []) if r["id"] == cover_id)
                    draft["metadata"]["coverResourceId"] = cover_id
                protected = protect_snapshot(draft, self.root, previous=self.previous, block_bytes=BLOCK_BYTES)
                # Keep inline hashes for the next append, externalize only an oversized wire copy.
                self.previous = protected
                self.wire = protected
                if len(json.dumps(protected, ensure_ascii=False, separators=(",", ":")).encode()) > 60000:
                    cap = self.preview.integrity_index if self.preview else {}
                    if not all(t["containerHint"] in cap.get("playbackContainers", []) for t in protected["tracks"]):
                        self.disabled = True
                        self.error = "preview_integrity_limit"
                        return False
                    self.wire = externalize_integrity(protected, self.root)
                atomic_json(self.root / "snapshot.json", self.wire)
                self.last_writer_revision = writer["revision"]
                if self.preview and not self.uncertain:
                    self.preview.publish(self.wire)
                    self.last_sent = self.wire["revision"]
            self.last_writer_revision = writer["revision"]
            self.last_playback_revision = playback_revision
        ready = self.wire is not None and not self.disabled and writer["state"] not in {"cancelled", "failed"}
        if ready and requested:
            self.last_nonce = control["nonce"]
            self.status("opening")
            if not self.preview:
                (self.root / "release.json").unlink(missing_ok=True)
                self.client = self.client_factory(str(self.player))
                if self.client.info.get("profileSelectable") is not False:
                    profile = player_profile(self.root)
                    ini = profile / "FoxicMPQt.ini"
                    if not ini.exists():
                        with ini.open("x", encoding="utf-8") as out:
                            out.write("[integration]\nprompted=true\n")
                    self.client = self.client_factory(str(self.player), profile=str(profile))
                self.client.ensure_running()
                probe = self.client.probe(self.wire, str(self.root))
                if probe.get("supported") is not True:
                    raise RuntimeError("Player refused this media profile")
                self.preview = V2PreviewSession(self.client, str(self.root), title=self.title, activate=True)
                self.uncertain = True
                try:
                    self.preview.publish(self.wire)
                except ApiError:
                    self.uncertain = False
                    self.preview = None
                    raise
                self.uncertain = False
                self.last_sent = self.wire["revision"]
                atomic_json(self.root / "reader.json", {"sessionId": writer["sessionId"], "readerId": self.preview.reader_id})
            else:
                # Do not replace another video in an already busy player.
                self.preview.status()
        if self.preview and self.preview.started:
            if writer["state"] in {"failed", "cancelled"}:
                receipt = self.preview.close()
                self.receipt = receipt
            else:
                receipt = self.preview.status()
                if writer["state"] != "complete":
                    self.preview.heartbeat()
                reader = self.client.reader_status(self.preview.reader_id)
                if reader.get("released") is True:
                    self.receipt = {"released": True, "reader": reader}
            if self.receipt and self.receipt.get("released") is True:
                atomic_json(self.root / "release.json", self.receipt)
                if not terminal:
                    # Explicitly released readers may be reopened; an unknown/crashed reader may not.
                    self.preview = None
                    self.receipt = None
                    self.last_sent = None
                    self.status("ready", True)
                    return False
                self.status("released")
                # Keep sources for diagnostics/recovery; cleanup never infers release from process death.
                return terminal
            pending = receipt.get("state") in {"buffering", "waiting-downloader", "loading"}
            self.status("opening" if pending else "playing")
        elif self.disabled:
            self.status("unavailable")
        elif "previewPlan" not in writer and any(t["initializationReady"] and not t.get("fragmented") for t in writer["tracks"].values()):
            self.status("unsupported")
        else:
            self.status("ready" if ready else "loading", ready)
        return terminal and not self.uncertain and (self.preview is None or self.receipt and self.receipt.get("released") is True)

    def run(self):
        self.title = read_json(self.root / "metadata.json").get("title", "")
        provider = {"ready": True}
        if os.name == "nt":
            from scripts.progressive_pipe import Win32
            provider.update(pid=os.getpid(), born=Win32().identity(os.getpid()))
        atomic_json(self.root / "provider.json", provider)
        errors = 0
        while True:
            try:
                stopped = self.stop_file is not None and self.stop_file.exists()
                if stopped or self.owner and not process_alive(self.owner):
                    writer = read_json(self.path)
                    if writer["state"] not in TERMINAL:
                        writer["state"] = "cancelled" if stopped else "failed"
                        writer["revision"] += 1
                        for track in writer['tracks'].values():
                            if track['state'] not in TERMINAL:
                                track['state']=writer['state']
                        atomic_json(self.path, writer)
                if self.tick():
                    return 0
                errors = 0
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
                # Preview errors are isolated from the downloader and never disclose CDN credentials.
                self.error = "preview_unavailable"
                errors += 1
                if self.uncertain and self.client and self.preview:
                    pass  # Reconcile the reader registry on the next tick; never replay an uncertain start.
                elif (isinstance(error, ApiError) and error.code in {"unknown_session", "reader_mismatch", "player_closing"}
                      and self.preview and self.preview.started):
                    errors = 0  # Close/replacement can race the last registry check; query it again.
                elif isinstance(error, OSError) and self.preview and self.preview.started:
                    pass  # Retry the same pending update, not a newly numbered snapshot.
                else:
                    self.disabled = True
                self.status("unavailable")
                if errors >= 3:
                    return 1  # Unknown reader state: retain everything, including the recovery record.
            time.sleep(1)


def process_alive(pid):
    if os.name == "nt":
        from scripts.foxicmp_windows import process_alive as windows_process_alive
        return windows_process_alive(pid)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
