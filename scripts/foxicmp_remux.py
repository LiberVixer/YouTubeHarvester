"""Stream-copy confirmed source bytes into immutable, closed local MP4 fragments."""
from __future__ import annotations

import copy
import json
import os
import shutil
import struct
import subprocess
import threading
from pathlib import Path

from scripts.progressive_session import atomic_json


def closed_fragment_prefix(path, start=0):
    physical = path.stat().st_size
    with path.open("rb", buffering=0) as stream:
        def box(at):
            if at + 8 > physical:
                return None
            stream.seek(at)
            size, kind = struct.unpack(">I4s", stream.read(8))
            header = 8
            if size == 1:
                if at + 16 > physical:
                    return None
                size = struct.unpack(">Q", stream.read(8))[0]
                header = 16
            if size < header or size > physical - at:
                return None
            return size, kind
        at = start
        while at < physical:
            current = box(at)
            if current is None:
                break
            size, kind = current
            if kind == b"moof":
                payload = box(at + size)
                if payload is None or payload[1] != b"mdat":
                    break
                at += size + payload[0]
            elif kind == b"mdat":
                break
            else:
                at += size
        return at


class LocalRemux:
    """No URLs/cookies/network input; failures disable only this optional preview."""
    def __init__(self, session, ffmpeg):
        self.session = session
        self.root = session.root
        self.condition = threading.Condition()
        self.halt = threading.Event()
        self.jobs = {}
        self.error = ""
        self.ffmpeg = ffmpeg
        try:
            plan = session.document["previewPlan"]
            specs = ([dict(plan["resources"][0], id=kind, sourceId="media") for kind in ("video", "audio")]
                     if plan.get("splitMuxed") else plan["resources"])
            for index, spec in enumerate(specs):
                if not spec.get("normalize"):
                    continue
                rid = spec["id"]
                target = self.root / ("playback-" + rid + ".mp4")
                log = (self.root / ("remux-" + rid + ".log")).open("wb")
                self.jobs[rid] = {"process": None, "log": log, "path": target, "index": index,
                                  "sourceId": spec.get("sourceId", rid),
                                  "prefix": 0, "done": False, "sent": 0, "confirmed": 0, "complete": False}
                if plan.get("splitMuxed"):
                    self.jobs[rid]["index"] = 0
            self.feeders = [threading.Thread(target=self._feed, args=(rid,), daemon=True) for rid in self.jobs]
            for feeder in self.feeders:
                feeder.start()
            self.monitor = threading.Thread(target=self._monitor, daemon=True)
            self.monitor.start()
        except BaseException:
            self.close()
            raise

    def _start(self, rid, source):
        job = self.jobs[rid]
        offset = 0
        track = next((t for t in self.session.document["previewPlan"]["tracks"] if t["kind"] == "audio"), {})
        source_track = self.session.document["tracks"][job["sourceId"]]
        if rid == "audio" and track.get("codecHint") == "opus":
            probe = Path(self.ffmpeg).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
            executable = str(probe) if probe.is_file() else shutil.which("ffprobe")
            result = subprocess.run([executable, "-v", "quiet", "-protocol_whitelist", "file,pipe",
                "-select_streams", "a:0", "-read_intervals", "%+#1", "-show_streams", "-show_packets", "-show_entries",
                "packet=pts_time:stream=initial_padding,codec_name", "-of", "json", str(source)],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=3, check=True,
                creationflags=0x08000000 if os.name == "nt" else 0)
            data = json.loads(result.stdout)
            streams, packets = data.get("streams", []), data.get("packets", [])
            streams = [s for s in streams if s.get("codec_name") == "opus"]
            if len(streams) != 1 or not packets:
                raise ValueError("Cannot determine Opus delay")
            # Matroska rounds the initial Opus timestamp to its 1 ms clock.
            # Restore the exact codec pre-skip, never invent a larger A/V shift.
            offset = -int(streams[0]["initial_padding"]) / 48000 - float(packets[0]["pts_time"])
            # A WebM-origin 1-ms rounding error can also survive a later MP4 mux.
            rounded_delay = abs(offset) <= .000501
            # Some stream-copy muxers reset the first Opus PTS to zero while
            # retaining pre-skip. Restore only that delay, never an arbitrary edit.
            padding = int(streams[0]["initial_padding"])
            reset_delay = (source_track.get("container") in {"fmp4", "webm"} and 0 <= padding <= 65535
                         and (abs(offset) <= .000001 or abs(float(packets[0]["pts_time"])) <= .000001))
            if not (rounded_delay or reset_delay):
                raise ValueError("Opus timing is outside the supported rounding window")
        command = [self.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                   "-protocol_whitelist", "file,pipe", "-probesize", "1048576", "-analyzeduration", "1000000",
                   "-copyts", "-i", "pipe:0"]
        for kind in (("video", "audio") if rid == "media" else (rid,)):
            command += ["-map", "0:v:0" if kind == "video" else "0:a:0"]
        command += ["-c", "copy", "-avoid_negative_ts", "disabled", "-output_ts_offset", f"{offset:.9f}",
                    "-movflags", "+delay_moov+frag_keyframe+default_base_moof+skip_trailer",
                    "-frag_duration", "1000000", "-flush_packets", "1", "-f", "mp4", str(job["path"])]
        with self.condition:
            if self.halt.is_set():
                return False
            job["process"] = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                               stderr=job["log"], close_fds=True,
                                               creationflags=0x08000000 if os.name == "nt" else 0)
        return True

    def progress(self, index, prefix, finished):
        with self.condition:
            for job in self.jobs.values():
                if job["index"] == index:
                    job.update(prefix=prefix, done=finished)
            self.condition.notify_all()

    def _feed(self, rid):
        job = self.jobs[rid]
        source = self.root / self.session.document["tracks"][job["sourceId"]]["path"]
        try:
            while not self.halt.is_set():
                with self.condition:
                    if job["process"] is None and job["prefix"] < 65536 and not job["done"]:
                        self.condition.wait(.1)
                        continue
                    if job["sent"] >= job["prefix"]:
                        if job["done"]:
                            break
                        self.condition.wait(.1)
                        continue
                    count = min(65536, job["prefix"] - job["sent"])
                if job["process"] is None and not self._start(rid, source):
                    return
                with source.open("rb", buffering=0) as stream:
                    stream.seek(job["sent"])
                    data = stream.read(count)
                if len(data) != count:
                    raise ValueError("Confirmed remux input disappeared")
                job["process"].stdin.write(data)
                job["process"].stdin.flush()
                job["sent"] += len(data)
            if job["process"]:
                job["process"].stdin.close()
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            self.error = "local_remux_input_failed"

    def _publish(self):
        tracks = {}
        for rid, job in self.jobs.items():
            if job["process"] is None or not job["path"].exists():
                continue
            job["confirmed"] = closed_fragment_prefix(job["path"], job["confirmed"])
            ended = job["process"].poll()
            complete = ended == 0 and job["done"] and job["sent"] == job["prefix"]
            if ended is not None and not complete:
                self.error = "local_remux_worker_failed"
            size = job["path"].stat().st_size
            if complete:
                # The worker may finish between the first scan and poll().
                # Re-scan its now-stable output before diagnosing truncation.
                job["confirmed"] = closed_fragment_prefix(job["path"], job["confirmed"])
            if complete and size != job["confirmed"]:
                self.error = "local_remux_unclosed_fragment"
            job["complete"] = complete
            tracks[rid] = {"path": job["path"].name, "container": "fmp4", "fragmented": True,
                           "availablePrefixBytes": job["confirmed"], "expectedTotalBytes": size if complete else None,
                           "initializationReady": job["confirmed"] > 32, "state": "complete" if complete else "downloading"}
        value = {"tracks": tracks, "error": self.error}
        if value != getattr(self, "last", None):
            atomic_json(self.root / "playback.json", value)
            self.last = copy.deepcopy(value)

    def _monitor(self):
        try:
            while not self.halt.wait(.15):
                self._publish()
        except (OSError, ValueError):
            self.error = "local_remux_output_failed"

    def finish(self):
        for feeder in self.feeders:
            feeder.join(timeout=15)
        for job in self.jobs.values():
            if job["process"] is None:
                continue
            try:
                job["process"].wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.error = "local_remux_timeout"
        self.close()

    def close(self):
        self.halt.set()
        for job in self.jobs.values():
            try:
                if job["process"] is not None and job["process"].poll() is None:
                    job["process"].terminate()
                    try:
                        job["process"].wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        job["process"].kill()
                        job["process"].wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                self.error = "local_remux_cleanup_failed"
        if hasattr(self, "monitor"):
            self.monitor.join(timeout=2)
        for feeder in getattr(self, "feeders", []):
            feeder.join(timeout=2)
        if self.jobs:
            try:
                self._publish()
            except (OSError, ValueError):
                self.error = "local_remux_output_failed"
                try:
                    atomic_json(self.root / "playback.json", {"tracks": {}, "error": self.error})
                except OSError:
                    pass
        for job in self.jobs.values():
            job["log"].close()
