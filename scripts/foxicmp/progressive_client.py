#!/usr/bin/env python3
"""FoxicMP progressive API client for Linux and Windows. Python standard library only.

Import ProgressiveClient in a downloader, or use this file as a CLI test client.
This client does not download, copy, remux or delete media.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import time

MAX_BYTES = 65536


def player_environment(*, discovery=False):
    env = os.environ.copy()
    # Frozen Harvester uses Qt 5; FoxicMP Qt ships its own Qt 6 plugins.
    for key in ('QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'QML_IMPORT_PATH', 'QML2_IMPORT_PATH'):
        env.pop(key, None)
    if discovery:
        env['QT_QPA_PLATFORM'] = 'offscreen'
    return env


def read_snapshot(path: Path) -> dict:
    with path.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Session snapshot exceeds the limit')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON field')
            result[key] = value
        return result
    def constant(value):
        raise ValueError('Non-finite JSON number: ' + value)
    value = json.loads(raw, object_pairs_hook=unique, parse_constant=constant)
    if not isinstance(value, dict):
        raise ValueError('Expected a session object')
    return value


class ApiError(RuntimeError):
    def __init__(self, reply: dict):
        self.reply = reply
        self.code = reply.get("code", "api_error")
        super().__init__(reply.get("error", self.code))


class ProgressiveClient:
    def __init__(self, player: str, profile: str | None = None):
        resolved = shutil.which(player) or str(Path(player).expanduser().resolve())
        self.player = str(Path(resolved).resolve())
        args = [self.player, "--progressive-api-info"]
        if profile is not None:
            args += ["--profile", str(Path(profile).resolve())]
        query = subprocess.run(args, capture_output=True, timeout=5,
                               creationflags=0x08000000 if os.name == "nt" else 0,
                               env=player_environment(discovery=True))
        if query.returncode or len(query.stdout) > MAX_BYTES:
            raise RuntimeError(f"Cannot discover FoxicMP progressive API (exit={query.returncode}, bytes={len(query.stdout)}): " +
                               query.stderr.decode(errors="replace")[:1024])
        self.info = json.loads(query.stdout)
        if self.info.get("version") != 1 or self.info.get("transport") not in {"unix-json-lines", "windows-pipe-json-lines"}:
            raise RuntimeError("Unsupported FoxicMP progressive API")
        self.endpoint = self.info["endpoint"]
        self.profile = self.info["profile"]
        if (profile is not None and self.info.get("profileSelectable") is False and
                os.path.normcase(os.path.abspath(profile)) != os.path.normcase(os.path.abspath(self.profile))):
            raise ValueError("This Classic installation uses its own portable profile directory")

    def request(self, message: dict, timeout: float = 5) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            try:
                reply = self._request_once(message, max(.001, deadline-time.monotonic()))
                self._finish_window_activation(reply)
                return reply
            except OSError as error:
                # Classic may disconnect its previous byte-pipe connection just
                # as the next reader connects. Retry only idempotent queries.
                if (self.info.get('transport') != 'windows-pipe-json-lines'
                        or message.get('action') not in {'capabilities', 'status', 'readerStatus', 'readers'}
                        or getattr(error, 'winerror', None) not in {109, 232, 233}
                        or time.monotonic() >= deadline):
                    raise
                time.sleep(min(.02, max(0, deadline-time.monotonic())))
            except ApiError as error:
                busy = error.code == 'reader_registry_busy' and message.get('action') in {
                    'readerStatus', 'readerRelease', 'readerForget', 'readers'}
                closing = error.code == 'player_closing' and message.get('action') in {
                    'capabilities', 'status', 'readerStatus', 'readers'}
                if not (busy or closing) or time.monotonic() >= deadline:
                    raise
                time.sleep(min(.02, max(0, deadline-time.monotonic())))

    def _finish_window_activation(self, reply: dict) -> None:
        pending = getattr(self, "_window_activation", None)
        if pending is None:
            return
        session_id, generation, expires = pending
        process = getattr(self, "launched_process", None)
        if time.monotonic() >= expires or process is None or process.poll() is not None:
            self._window_activation = None
            return
        if reply.get("sessionId") != session_id or reply.get("generation") != generation:
            return
        if reply.get("active") is False or reply.get("state") in {"stopped", "error", "failed"}:
            self._window_activation = None
            return
        if reply.get("state") == "paused" or (reply.get("state") == "playing"
                and reply.get("positionSeconds", 0) >= .5):
            # A hidden native window must not leave successful playback invisible.
            # Repair once after loading, only for the child owned by this click.
            self._window_activation = None
            from .progressive_windows import show_owned_classic_window, show_owned_qt_window
            try:
                show = show_owned_classic_window if self.info.get("edition") == "classic" else show_owned_qt_window
                show(process)
            except OSError:
                pass  # Activation must not invalidate an accepted reader lease.

    def _request_once(self, message: dict, timeout: float = 5) -> dict:
        raw = json.dumps(message, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":")).encode() + b"\n"
        if len(raw) > MAX_BYTES:
            raise ValueError("Request exceeds 65536 bytes")
        if self.info["transport"] == "windows-pipe-json-lines":
            from .progressive_windows import exchange
            reply = exchange(self.endpoint, raw, timeout, MAX_BYTES)
        else:
            deadline = time.monotonic() + timeout
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.settimeout(timeout)
                connection.connect(self.endpoint)
                _, uid, _ = struct.unpack("3i", connection.getsockopt(
                    socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
                if uid != os.getuid():
                    raise RuntimeError("FoxicMP API belongs to another user")
                connection.sendall(raw)
                reply = bytearray()
                while b"\n" not in reply:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("FoxicMP API did not reply")
                    connection.settimeout(remaining)
                    data = connection.recv(min(4096, MAX_BYTES + 1 - len(reply)))
                    if not data:
                        raise RuntimeError("FoxicMP API closed without a reply")
                    reply.extend(data)
                    if len(reply) > MAX_BYTES:
                        raise RuntimeError("FoxicMP API reply exceeds the limit")

        result = json.loads(reply)
        if result.get("version") != 1:
            raise RuntimeError("Invalid FoxicMP API reply")
        if result.get("ok") is not True:
            raise ApiError(result)
        return result

    def ensure_running(self, timeout: float = 10) -> None:
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.request({"version": 1, "action": "capabilities"})
                return
            except ApiError as error:
                if error.code != 'player_closing':
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError("FoxicMP is still closing its previous graph") from error
                time.sleep(.05)
            except (OSError, RuntimeError):
                break
        # Classic's ordinary single-instance forwarding is global, whereas its
        # API endpoint is profile-specific. Never forward into another install.
        arguments = ([self.player, "/new", "/nofocus"] if self.info.get("edition") == "classic" else
                     [self.player, "--profile", self.profile, "--reuse-instance", "--no-activate"])
        startup = None
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 4  # SW_SHOWNOACTIVATE; the explicit start request activates playback.
        process = subprocess.Popen(
            arguments,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True,
            env=player_environment(), startupinfo=startup)
        self.launched_process = process
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                self.request({"version": 1, "action": "capabilities"}, timeout=1)
                return
            except (OSError, RuntimeError):
                if process.poll() not in (None, 0):
                    raise RuntimeError("FoxicMP could not start; check the profile and desktop session")
                time.sleep(.05)
        raise TimeoutError("Progressive API unavailable; restart an older player if it is running")

    def start(self, session: dict, *, title: str = "", replace: bool = False,
              activate: bool = True, session_directory: str | None = None,
              track_reader: bool = False) -> dict:
        self._window_activation = None
        message = {"version": 1, "action": "start", "session": session,
                   "title": title, "replace": replace, "activate": activate}
        if session_directory is not None: message["sessionDirectory"] = str(Path(session_directory).resolve())
        if track_reader: message["trackReader"] = True
        reply = self.request(message)
        if os.name == "nt" and activate:
            self._window_activation = (session.get("sessionId"), session.get("generation"),
                                       time.monotonic() + 30)
            self._finish_window_activation(reply)
        return reply

    def update(self, session: dict, *, complete: bool = False,
               session_directory: str | None = None, reader_id: str | None = None) -> dict:
        message = {"version": 1, "action": "complete" if complete else "update",
                   "sessionId": session["sessionId"], "session": session}
        if session_directory is not None: message["sessionDirectory"] = str(Path(session_directory).resolve())
        if reader_id is not None: message["readerId"] = reader_id
        return self.request(message)

    def probe(self, session: dict, session_directory: str | None = None) -> dict:
        message = {"version": 1, "action": "probe", "session": session}
        if session_directory is not None:
            message["sessionDirectory"] = str(Path(session_directory).resolve())
        return self.request(message)

    def command(self, action: str, session_id: str, **fields) -> dict:
        return self.request({"version": 1, "action": action, "sessionId": session_id, **fields})

    def validate_session(self, snapshot: dict, previous: dict | None = None) -> dict:
        """Validate the v2 metadata model. This never starts or promises playback."""
        message = dict(version=1, action="validate", session=snapshot)
        if previous is not None:
            message["previous"] = previous
        return self.request(message)

    def reader_status(self, reader_id: str) -> dict:
        return self.request(dict(version=1, action="readerStatus", readerId=reader_id))["reader"]

    def forget_reader(self, reader_id: str) -> dict:
        """Acknowledge a verified release; unknown thereafter never means released."""
        return self.request(dict(version=1, action="readerForget", readerId=reader_id))

    def readers(self, session_id: str, generation: int) -> list[dict]:
        from .progressive_schema import unsigned64
        message = dict(version=1, action="readers", sessionId=session_id,
                       generation=unsigned64(generation, positive=True))
        result = []
        for _ in range(128):
            page = self.request(message)
            result.extend(page["readers"])
            if len(result) > 128:
                raise RuntimeError("Invalid reader enumeration")
            if page.get("hasMore") is False:
                return result
            cursor = page.get("nextReaderId")
            if not isinstance(cursor, str) or cursor <= message.get("afterReaderId", ""):
                raise RuntimeError("Invalid reader pagination")
            message["afterReaderId"] = cursor
        raise RuntimeError("Reader enumeration did not terminate")

    def release_reader(self, reader_id: str, timeout: float = 2) -> dict:
        """Close only this reader, including after replacement or process restart."""
        if not 0 <= timeout <= 60:
            raise ValueError("Release timeout must be between 0 and 60 seconds")
        deadline = time.monotonic() + timeout
        action = "readerRelease"
        while True:
            reply = self.request(dict(version=1, action=action, readerId=reader_id),
                                 timeout=max(.001, min(5, deadline-time.monotonic())))
            reader = reply["reader"]
            result = dict(version=1, ok=True, readerId=reader_id,
                          released=reader.get("released") is True, reader=reader)
            if result["released"] or time.monotonic() >= deadline:
                return result
            action = "readerStatus"
            time.sleep(min(.05, max(0, deadline-time.monotonic())))

    def release(self, session_id: str, timeout: float = 2) -> dict:
        """Detach this reader, waiting for an explicit file-handle acknowledgement.

        released=False (or an exception) means the writer must retain its files.
        This never cancels the download or deletes any resource.
        """
        if not 0 <= timeout <= 60:
            raise ValueError("Release timeout must be between 0 and 60 seconds")
        deadline = time.monotonic() + timeout
        def send(action):
            return self.request(dict(version=1, action=action, sessionId=session_id),
                                timeout=max(.001, min(5, deadline - time.monotonic())))
        reply = send("release")
        while reply.get("released") is not True and time.monotonic() < deadline:
            time.sleep(min(.05, max(0, deadline - time.monotonic())))
            if time.monotonic() < deadline:
                reply = send("status")
        return reply


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_player = Path(__file__).resolve().parent.parent / "foxicmp-qt"
    parser.add_argument("--player", default=str(default_player))
    parser.add_argument("--profile")
    parser.add_argument("--ensure", action="store_true", help="start/reuse the player if needed")
    parser.add_argument("action", choices=("capabilities", "validate", "probe", "start", "update", "complete",
                                           "heartbeat", "status", "cancel", "release", "error",
                                           "readerStatus", "readerRelease", "readerForget", "readers"))
    parser.add_argument("--snapshot", type=Path, help="JSON session snapshot for start/update/complete")
    parser.add_argument("--previous-snapshot", type=Path, help="Previous schema-2 snapshot for validate")
    parser.add_argument("--session-directory", type=Path, help="Directory containing relative progressive tracks")
    parser.add_argument("--session-id")
    parser.add_argument("--reader-id")
    parser.add_argument("--generation", type=int)
    parser.add_argument("--track-reader", action="store_true", help="Opt in to persistent reader receipts on start")
    parser.add_argument("--title", default="")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--message", default="")
    args = parser.parse_args()
    try:
        client = ProgressiveClient(args.player, args.profile)
        if args.ensure:
            client.ensure_running()
        if args.action in {"probe", "validate", "start", "update", "complete"}:
            if args.snapshot is None:
                parser.error("--snapshot is required")
            session = read_snapshot(args.snapshot)
            if args.action == "validate":
                previous = read_snapshot(args.previous_snapshot) if args.previous_snapshot else None
                reply = client.validate_session(session, previous)
            elif args.action == "probe":
                reply = client.probe(session, args.session_directory)
            elif args.action == "start":
                reply = client.start(session, title=args.title, replace=args.replace,
                                     session_directory=args.session_directory, track_reader=args.track_reader)
            else:
                reply = client.update(session, complete=args.action == "complete",
                                      session_directory=args.session_directory, reader_id=args.reader_id)
        elif args.action in {"readerStatus", "readerRelease", "readerForget"}:
            if not args.reader_id: parser.error("--reader-id is required")
            if args.action == "readerStatus": reply = dict(version=1, ok=True, reader=client.reader_status(args.reader_id))
            elif args.action == "readerRelease": reply = client.release_reader(args.reader_id)
            else: reply = client.forget_reader(args.reader_id)
        elif args.action == "readers":
            if args.session_id is None or args.generation is None: parser.error("--session-id and --generation are required")
            reply = dict(version=1, ok=True, readers=client.readers(args.session_id, args.generation))
        elif args.action == "capabilities":
            reply = client.request({"version": 1, "action": "capabilities"})
        else:
            if not args.session_id:
                parser.error("--session-id is required")
            fields = {"message": args.message} if args.action == "error" else {}
            if args.reader_id is not None: fields["readerId"] = args.reader_id
            reply = client.command(args.action, args.session_id, **fields)
        # CLI pipes may use a Windows code page; ASCII JSON escapes preserve
        # every Unicode value without depending on the console encoding.
        print(json.dumps(reply, ensure_ascii=True))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
