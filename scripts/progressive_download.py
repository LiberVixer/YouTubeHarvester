"""Opt-in yt-dlp adapter: original format choice, concurrent HTTP writers, usual merger."""
from __future__ import annotations

import concurrent.futures
import copy
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.progressive_session import Session, read_json


def report(path=None, ready=False, reason="", **details):
    print("[FoxicMP] " + json.dumps({"manifest": str(path) if path else "", "ready": ready, "reason": reason, **details}, ensure_ascii=False), flush=True)


def eligible(info, params, *, schema2=False):
    formats = info.get("requested_formats") or []
    if len(formats) != 2 or info.get("is_live") or params.get("simulate") or params.get("skip_download"):
        return False
    if params.get("external_downloader") or params.get("allow_unplayable_formats"):
        return False
    video, audio = formats
    return all(f.get("protocol") in {"http", "https"} and not f.get("has_drm") and not f.get("fragments") for f in formats) and (
        video.get("ext") == "mp4" and (
            str(video.get("vcodec", "")).startswith("avc1")
            or schema2 and str(video.get("vcodec", "")).startswith("av01.")
        ) and video.get("acodec") == "none"
        and audio.get("ext") == "m4a" and str(audio.get("acodec", "")).lower() == "mp4a.40.2" and audio.get("vcodec") == "none")



def eligible_hls(info,params):
    return (not info.get('requested_formats') and info.get('protocol')=='m3u8_native'
            and not info.get('is_live') and not info.get('has_drm')
            and isinstance(info.get('duration'),(int,float)) and info['duration']>0 and str(info.get('vcodec','')).startswith('avc1')
            and str(info.get('acodec','')).lower()=='mp4a.40.2'
            and not any(params.get(k) for k in ['simulate','skip_download','external_downloader','allow_unplayable_formats']))

def make_downloader_class(yt_dlp, *, schema2=False, capabilities=None):
    from yt_dlp.downloader.hls import HlsFD
    from yt_dlp.downloader.http import HttpFD
    from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
    from yt_dlp.utils import DownloadError

    class WrittenHttpFD(HttpFD):
        def sanitize_open(self, *args, **kwargs):
            stream, name = super().sanitize_open(*args, **kwargs)
            # HttpFD publishes its progress hook after write(). Unbuffered I/O makes
            # those bytes visible to other processes before the manifest is updated.
            mode = stream.mode
            stream.close()
            return open(name, mode, buffering=0), name

    class ProgressiveYDL(yt_dlp.YoutubeDL):
        def report_pair(self, ready=False, reason=""):
            tracks = list(self._session.document["tracks"].values())
            downloaded = sum(t["availablePrefixBytes"] for t in tracks)
            total = sum(t.get("expectedTotalBytes") or 0 for t in tracks) if all(t.get("expectedTotalBytes") for t in tracks) else 0
            speed = sum(getattr(self, "_speeds", [0, 0]))
            thumbnail = next(self._directory.glob("cover.*"), None)
            report(self._session.path, ready, reason, title=str(self._source.get("title") or ""),
                   mediaId=str(self._source.get("id") or ""), downloaded=downloaded, total=total, speed=speed,
                   thumbnail=str(thumbnail) if thumbnail else "")

        def process_info(self, info):
            if eligible_hls(info,self.params):
                if not schema2:
                    return self.process_hls_info(info)
                from scripts.foxicmp_preview import bundled_player
                from scripts.foxicmp_profiles import player_capabilities
                hls_enabled=False
                try:
                    caps=capabilities if capabilities is not None else player_capabilities(bundled_player())
                    playback=caps.get('schema2Playback',{})
                    if (caps.get('readerLeaseProtocol')==1 and 2 in caps.get('playbackSchemaVersions',[])
                            and playback.get('integrity',{}).get('algorithm')=='sha256'
                            and 'separate-fmp4-h264-aac-lc' in playback.get('profiles',[])):
                        self._hls_plan={'profile':'separate-fmp4-h264-aac-lc','muxed':False,'growingLocalFragments':True,
                            'coverMetadataOnly':playback.get('coverMetadataOnly') is True,
                            'liveSubtitles':caps.get('edition')!='classic' or playback.get('subtitles',{}).get('emptyLabel') is True,
                            'resources':[{'id':k,'container':'fmp4','formatId':str(info['format_id'])} for k in ('video','audio')],
                            'tracks':[{'id':k,'kind':k,'codecHint':c,'containerHint':'fmp4','resourceId':k}
                                      for k,c in (('video','h264'),('audio','aac-lc'))]}
                        hls_enabled=True
                except (OSError,ValueError,TypeError,RuntimeError,subprocess.SubprocessError):
                    pass
                if hls_enabled:
                    return self.process_hls_info(info)
            plan = None
            if schema2:
                from scripts.foxicmp_preview import bundled_player
                from scripts.foxicmp_profiles import player_capabilities, select_profile
                try:
                    caps = capabilities if capabilities is not None else player_capabilities(bundled_player())
                    plan = select_profile(info, self.params, caps)
                except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
                    pass
            if (schema2 and plan is None) or (not schema2 and not eligible(info, self.params)):
                self._session, self._parallel_done, self._directory = None, True, None
                report(reason="Выбранные форматы не поддерживают предварительный просмотр")
                return super().process_info(info)
            previous = {key: copy.deepcopy(self.params.get(key)) for key in ("keepvideo",)}
            self._session = None
            self._remux = None
            self._parallel_done = False
            self._merged = False
            self._cancel = threading.Event()
            self._plan = plan
            formats = info.get("requested_formats") or [info]
            self._pair = ([dict(next(f for f in formats if str(f["format_id"]) == r["formatId"]))
                           for r in plan["resources"]] if plan else [dict(f) for f in formats])
            self._speeds = [0] * len(self._pair)
            template = self.params["outtmpl"]["default"]
            temp_dir = Path(os.environ.get("YTD_TEMP_DIR") or Path(template).parent).absolute()
            if schema2:
                from scripts.foxicmp_preview import private_session_root
                try:
                    session_root = private_session_root(temp_dir)
                except OSError:
                    self._parallel_done = True
                    report(reason="FoxicMP requires a private local cache; normal download continues")
                    return super().process_info(info)
            else:
                session_root = temp_dir / "foxicmp-sessions"
            directory = session_root / uuid.uuid4().hex
            directory.mkdir(parents=True, mode=0o700)
            if os.name == "nt":
                from scripts.progressive_pipe import Win32
                Win32().protect_directory(directory)
            self.params["keepvideo"] = True
            self._directory, self._source = directory, dict(info)
            if schema2:
                from scripts.foxicmp_preview import save_metadata
                save_metadata(directory, info)
            try:
                result = super().process_info(info)
                self._merged = info.get("__write_download_archive") is True and bool(info.get("filepath")) and Path(info["filepath"]).is_file()
                if self._merged:
                    self.to_screen(f"[download] Destination: {info['filepath']}")
                if self._session:
                    self._session.state("complete" if self._merged else "failed")
                    report(self._session.path, ready=self._merged and self._session.ready(), reason="" if self._merged else "Итоговая сборка не завершена")
                return result
            except BaseException:
                self._cancel.set()
                if self._session:
                    self._session.state("cancelled" if os.environ.get("YTD_STOP_FILE") and Path(os.environ["YTD_STOP_FILE"]).exists() else "failed")
                    report(self._session.path, reason="Загрузка отменена или завершилась ошибкой")
                raise
            finally:
                if self._remux is not None:
                    self._remux.close()
                self.params.update(previous)
                self._session = None
                self._directory = None
                report(reason="Просмотр текущей загрузки завершён")

        def process_hls_info(self,info):
            self._hls_info=dict(info);self._hls_preview=None;self._cancel=threading.Event()
            try:
                result=super().process_info(info)
                if self._hls_preview and self._hls_preview.session.document['state']=='merging':
                    success=info.get('__write_download_archive') is True and bool(info.get('filepath')) and Path(info['filepath']).exists()
                    self._hls_preview.session.state('complete' if success else 'failed')
                return result
            except BaseException:
                if self._hls_preview:self._hls_preview.abort(self._stopping())
                raise
            finally:
                self._hls_info=None
                report(reason='Просмотр текущей загрузки завершён')

        def dl_hls(self,name,info):
            from scripts.progressive_hls import HlsPreview
            executable=FFmpegPostProcessor(self).executable
            if not executable:return super().dl(name,info)
            template=self.params['outtmpl']['default']
            temp=Path(os.environ.get('YTD_TEMP_DIR') or Path(template).parent).absolute()
            directory=temp/'foxicmp-sessions'/uuid.uuid4().hex
            try:
                if schema2:
                    from scripts.foxicmp_preview import private_session_root,save_metadata,save_auxiliary
                    directory=private_session_root(temp)/uuid.uuid4().hex
                    directory.mkdir(mode=0o700)
                    save_metadata(directory,self._hls_info)
                    save_auxiliary(directory,self._hls_info,executable)
                def launch(path,owner):
                    return provider_command(path,owner,schema2=schema2)
                self._hls_preview=HlsPreview(directory,info['duration'],executable,launch,report,self._stopping,
                                           plan=self._hls_plan if schema2 else None)
            except (OSError,ValueError):
                report(reason='Локальный просмотр HLS недоступен; обычное скачивание продолжается')
                return super().dl(name,info)
            preview=self._hls_preview;owner=self
            class CachedHlsFD(HlsFD):
                def _append_fragment(fd,ctx,content):
                    if owner._stopping():raise DownloadError('Harvester download cancelled')
                    super()._append_fragment(ctx,content)
                    if not preview.error:
                        preview.feed(ctx['tmpfilename'],Path(ctx['tmpfilename']).stat().st_size)
            params=dict(self.params,nopart=True)
            fd=CachedHlsFD(self,params)
            def cancelled(event):
                if self._stopping():raise DownloadError('Harvester download cancelled')
            fd.add_progress_hook(cancelled)
            try:
                result=fd.download(name,info,False)
                if result[0]:preview.finish()
                else:preview.abort(self._stopping())
                return result
            except BaseException:
                preview.abort(self._stopping());raise

        def run_pp(self, pp, infodict):
            result = super().run_pp(pp, infodict)
            if getattr(self, "_session", None):
                moves = result.get("__files_to_move", {})
                for track in self._session.document["tracks"].values():
                    source = str(self._session.root / track["path"])
                    if source in moves:
                        # keepvideo alone still moves source files to the final folder.
                        # An explicit identical destination pins their paths in the session.
                        moves[source] = source
            return result

        def post_process(self, filename, info, files_to_move=None):
            result = super().post_process(filename, info, files_to_move)
            if getattr(self, "_session", None):
                desired = Path(super().prepare_filename(result))
                actual = Path(result["filepath"])
                if actual != desired:
                    desired.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(actual, desired)
                    result["filepath"] = str(desired)
            return result

        def prepare_filename(self, info_dict, dir_type="", **kwargs):
            if dir_type == "temp" and getattr(self, "_directory", None):
                return str(self._directory / ("media." + info_dict["ext"]))
            return super().prepare_filename(info_dict, dir_type, **kwargs)

        def _stopping(self):
            stop = os.environ.get("YTD_STOP_FILE")
            return bool(getattr(self,"_cancel",None) and self._cancel.is_set()) or bool(stop and Path(stop).exists())

        def dl(self, name, info, subtitle=False, test=False):
            if not subtitle and not test and getattr(self,'_hls_info',None) and info.get('format_id')==self._hls_info.get('format_id'):
                return self.dl_hls(name,info)
            if subtitle or test or not hasattr(self, "_pair") or self._session is None and self._parallel_done:
                return super().dl(name, info, subtitle, test)
            if info.get("format_id") not in {f["format_id"] for f in self._pair}:
                return super().dl(name, info, subtitle, test)
            if not self._parallel_done:
                # Use yt-dlp's own prepared filename to keep its merger bookkeeping.
                first = next(f for f in self._pair if f["format_id"] == info["format_id"])
                muxed = bool(schema2 and self._plan["muxed"])
                if muxed:
                    names = [self._directory / ("source." + first["ext"])]
                else:
                    suffix = f".f{first['format_id']}.{first['ext']}"
                    if not str(name).endswith(suffix):
                        raise DownloadError("Unsupported yt-dlp output naming for progressive playback")
                    base = str(name)[:-len(suffix)]
                    names = [Path(f"{base}.f{f['format_id']}.{f['ext']}") for f in self._pair]
                if any(p.parent != self._directory or len(str(p)) > 240 for p in names):
                    raise DownloadError("Progressive session paths must be local and at most 240 characters")
                session_class = Session
                if schema2:
                    from scripts.foxicmp_preview import WriterSession, save_auxiliary
                    session_class = WriterSession
                    save_auxiliary(self._directory, self._source, FFmpegPostProcessor(self).executable)
                session_options = {}
                if schema2:
                    session_options["plan"] = self._plan
                self._session = session_class(self._directory, [p.name for p in names], [None] * len(names), int((self._source.get("duration") or 0)*10000000), **session_options)
                if schema2 and self._plan.get("normalize"):
                    from scripts.foxicmp_remux import LocalRemux
                    try:
                        self._remux = LocalRemux(self._session, FFmpegPostProcessor(self).executable)
                    except (OSError, ValueError):
                        report(reason="Local preview remux unavailable; original download continues")
                try:
                    self._provider = launch_provider(self._session.path, os.getpid(), schema2=schema2)
                except (OSError, RuntimeError) as error:
                    if not schema2:
                        raise DownloadError("FoxicMP session provider unavailable") from error
                    self._provider = None
                    report(reason="FoxicMP preview unavailable; download continues")
                self.report_pair(reason="Подготовка дорожек для предварительного просмотра")
                last_report = [0.0]
                def download(index):
                    params = dict(self.params)
                    params.update(nopart=True, continuedl=True, noprogress=True, http_chunk_size=0)
                    if schema2:
                        # Large auto-grown reads can hold received bytes until the next burst,
                        # hiding a usable audio/video prefix from the player during network stalls.
                        params.update(buffersize=65536, noresizebuffer=True)
                    if params.get("ratelimit"):
                        params["ratelimit"] = max(1, int(params["ratelimit"]) // len(names))
                    fd = WrittenHttpFD(self, params)
                    source = self._copy_infodict(self._source)
                    source.pop("requested_formats", None)
                    source.update(self._pair[index])
                    if source.get("http_headers") is None:
                        source["http_headers"] = self._calc_headers(source)
                    def progress(event):
                        if self._stopping():
                            raise DownloadError("Harvester download cancelled")
                        finished = event["status"] == "finished"
                        prefix = int(event.get("downloaded_bytes") or 0)
                        total = event.get("total_bytes")
                        if finished:
                            prefix = names[index].stat().st_size
                            total = total or prefix
                        # Keep every hook: metadata waits are independent of GUI progress.
                        self._session.progress(index, prefix, total, finished)
                        if self._remux is not None:
                            self._remux.progress(index, prefix, finished)
                        with self._session.lock:
                            self._speeds[index] = 0 if finished else float(event.get("speed") or 0)
                            if finished or time.monotonic() - last_report[0] >= .5:
                                ready = self._session.ready()
                                self.report_pair(ready, "" if ready else "Ожидание индексов либо известной длины дорожек")
                                last_report[0] = time.monotonic()
                    fd.add_progress_hook(progress)
                    success, actual = fd.download(str(names[index]), source, False)
                    if not success:
                        raise DownloadError("One progressive track failed")
                    return success, actual
                with concurrent.futures.ThreadPoolExecutor(max_workers=len(names)) as pool:
                    futures = [pool.submit(download, i) for i in range(len(names))]
                    try:
                        for future in concurrent.futures.as_completed(futures):
                            future.result()
                    except BaseException:
                        self._cancel.set()
                        raise
                if self._remux is not None:
                    self._remux.finish()
                self._session.state("merging")
                self._parallel_done = True
                if muxed:
                    # Postprocessors may rewrite/move their input. Keep the
                    # published original pinned; final processing uses a local copy.
                    shutil.copyfile(names[0], name)
            # Both calls from process_info use exactly the downloaded pair, no second HTTP request.
            return True, True

    return ProgressiveYDL


def python_archive(path):
    if Path(path).name!='yt-dlp.pyz' or not zipfile.is_zipfile(path):
        return False
    with zipfile.ZipFile(path) as archive:
        return {'__main__.py','yt_dlp/__init__.py','yt_dlp/version.py'} <= set(archive.namelist())


def progressive_arguments(command):
    """Remove only a recognized executable/interpreter prefix, preserving all options."""
    if not command:
        return None
    if command[1:3] == ["-m", "yt_dlp"]:
        return command[3:]
    if len(command)>1 and python_archive(command[1]):
        return command[2:]
    if command[1:2] == ["--run-yt-dlp"]:
        return command[2:]
    if len(command) > 2 and command[1] == "--run-script" and command[2] in {"progressive_download", "progressive_download.py"}:
        return command[3:]
    if len(command) > 1 and Path(command[1]).name in {"progressive_download.py", "__main__.py", "yt-dlp.py"}:
        return command[2:]
    if Path(command[0]).name.lower() in {"yt-dlp", "yt-dlp.exe", "yt_dlp", "yt_dlp.exe"}:
        return command[1:]
    return None  # Unknown wrappers can add credentials/options internally: retain their behavior.


def provider_command(path, owner=0, *, schema2=False):
    prefix = [sys.executable, "--run-script", "progressive_download.py"] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve())]
    return [*prefix, "--v2-provider" if schema2 else "--provider", str(path), str(owner), os.environ.get("YTD_STOP_FILE", "")]


def launch_provider(path, owner, *, schema2=False):
    process = subprocess.Popen(provider_command(path, owner, schema2=schema2), stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
        creationflags=0x08000000 if os.name == "nt" else 0,
        start_new_session=schema2 and os.name != "nt")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            if read_json(path.parent / "provider.json").get("ready"):
                return process
        except (OSError, ValueError):
            pass
        if process.poll() is not None:
            raise RuntimeError("Preview provider exited")
        time.sleep(.05)
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2)
    raise RuntimeError("Preview provider timed out")


def recover_providers(root):
    if not root.exists():
        return
    from scripts.progressive_pipe import Win32
    win = Win32()
    for manifest in root.glob("*/session.json"):
        try:
            state = read_json(manifest)
            try:
                provider = read_json(manifest.parent / "provider.json")
                actual = win.identity(provider["pid"])
                if actual is None or actual == provider.get("born"):
                    continue
            except (OSError, ValueError, KeyError):
                pass
            # A stopped writer must be retried as a fresh generation/session, never resumed in place.
            if state["state"] in {"downloading", "paused", "merging"}:
                state["state"] = "failed"
                state["revision"] += 1
                for track in state["tracks"].values():
                    if track["state"] != "complete":
                        track["state"] = "failed"
                from scripts.progressive_session import atomic_json
                atomic_json(manifest, state)
            schema2 = "writerInstanceId" in state
            subprocess.Popen(provider_command(manifest, schema2=schema2), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, creationflags=0x08000000)
        except (OSError, ValueError, KeyError):
            continue


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--v2-provider":
        from scripts.foxicmp_preview import PreviewBroker, bundled_player
        return PreviewBroker(Path(args[1]), int(args[2]), bundled_player(),
                             stop_file=Path(args[3]) if len(args)>3 and args[3] else None).run()
    if args and args[0] == "--provider":
        from scripts.progressive_pipe import Provider
        return Provider(Path(args[1]), int(args[2]), Path(args[3]) if len(args) > 3 and args[3] else None).run()
    schema2 = sys.platform.startswith("linux") or os.name == "nt"
    source_prefix = json.loads(os.environ.get("YTD_PROGRESSIVE_SOURCE_PREFIX", "[]"))
    if len(source_prefix)==2 and python_archive(source_prefix[1]):
        sys.path.insert(0,source_prefix[1])
    if schema2 and len(source_prefix) == 1:
        executable = Path(source_prefix[0])
        if zipfile.is_zipfile(executable):
            # Use the selected/up-to-date executable's Python package, not an older system yt-dlp.
            sys.path.insert(0, str(executable))
        elif os.name != "nt" or executable.suffix.lower() != ".exe":
            report(reason="This yt-dlp executable cannot supply the preview adapter; normal download continues")
            return subprocess.call([*source_prefix, *args])
        # Windows' standalone yt-dlp EXE is not an importable zipapp. The
        # shipped Python package executes its arguments without spawning it twice.
    import yt_dlp
    try:
        _, options, urls, ydl_opts = yt_dlp.parse_options(args)
    except SystemExit as error:
        if error.code and source_prefix:
            report(reason="Preview options unavailable; normal download continues")
            return subprocess.call([*source_prefix, *args])
        raise
    if schema2:
        from scripts.foxicmp_preview import bundled_player
        if bundled_player() is None:
            report(reason="FoxicMP is not installed beside Harvester")
            downloader_class = yt_dlp.YoutubeDL
        else:
            downloader_class = make_downloader_class(yt_dlp, schema2=True)
    else:
        downloader_class = make_downloader_class(yt_dlp)
    with downloader_class(ydl_opts) as ydl:
        return ydl.download_with_info_file(options.load_info_filename) if options.load_info_filename else ydl.download(urls)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
