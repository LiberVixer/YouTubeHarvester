from __future__ import annotations

import json
import contextlib
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from yth_updater import managed_yt_dlp_path


MOJIBAKE_HINTS = (
    "Рџ", "Р’", "Рђ", "РЅ", "Р°", "Рµ", "Рё", "Рѕ", "СЂ", "СЃ", "С‚", "СЊ",
    "Ð", "Ñ", "вЂ", "вњ", "вљ", "рџ", "�",
)

YOUTUBE_URL_PREFIXES = (
    "https://www.youtube.com/",
    "https://youtube.com/",
    "https://m.youtube.com/",
    "https://youtu.be/",
)

SUPPORTED_MEDIA_SOURCES = ("youtube", "rutube", "vk")

MEDIA_RESOLUTION_RE = re.compile(r"\[(?P<height>\d{3,4})p\]", re.IGNORECASE)
PREVIEW_IMAGE_MAX_BYTES = 12 * 1024 * 1024
PREVIEW_IMAGE_TIMEOUT_SECONDS = 15


def download_preview_image(
    url: str,
    target: str | Path,
    *,
    max_bytes: int = PREVIEW_IMAGE_MAX_BYTES,
    timeout: int = PREVIEW_IMAGE_TIMEOUT_SECONDS,
) -> str:
    """Download a bounded HTTP(S) image to the cache using an atomic replace."""
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("preview URL must use HTTP or HTTPS")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("preview URL must not contain credentials")
    if max_bytes <= 0:
        raise ValueError("preview size limit must be positive")

    target_path = Path(target)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        parsed.geturl(),
        headers={"User-Agent": "YouTube-Harvester/preview"},
    )
    temporary_path = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            final_url = urllib.parse.urlsplit(response.geturl())
            if final_url.scheme.lower() not in {"http", "https"} or not final_url.hostname:
                raise ValueError("preview redirect left HTTP(S)")
            declared_size = response.headers.get("Content-Length")
            if declared_size:
                try:
                    parsed_size = int(declared_size)
                except ValueError:
                    parsed_size = None
                if parsed_size is not None and parsed_size > max_bytes:
                    raise ValueError("preview image is too large")

            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=f".{target_path.name}.",
                suffix=".part",
                dir=target_path.parent,
                delete=False,
            ) as output:
                temporary_path = Path(output.name)
                downloaded = 0
                while True:
                    chunk = response.read(min(256 * 1024, max_bytes - downloaded + 1))
                    if not chunk:
                        break
                    output.write(chunk)
                    downloaded += len(chunk)
                    if downloaded > max_bytes:
                        raise ValueError("preview image is too large")
        if not temporary_path or temporary_path.stat().st_size == 0:
            raise ValueError("preview image is empty")
        os.replace(temporary_path, target_path)
        return str(target_path)
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def text_quality(text: str) -> int:
    cyrillic = sum(1 for char in text if "\u0400" <= char <= "\u04ff")
    emoji = sum(1 for char in text if ord(char) >= 0x1F000)
    bad = sum(text.count(marker) for marker in MOJIBAKE_HINTS)
    bad += text.count("\ufffd") * 3
    return cyrillic + emoji * 2 - bad * 8


def fix_mojibake(value):
    if not isinstance(value, str) or not any(marker in value for marker in MOJIBAKE_HINTS):
        return value
    best = value
    best_score = text_quality(value)
    for encoding in ("cp1251", "latin1"):
        try:
            candidate = value.encode(encoding).decode("utf-8")
        except UnicodeError:
            continue
        score = text_quality(candidate)
        if score > best_score + 2:
            best = candidate
            best_score = score
    return best


def normalize_text_value(value):
    if isinstance(value, str):
        return fix_mojibake(value)
    if isinstance(value, dict):
        return {key: normalize_text_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_text_value(item) for item in value]
    return value


def read_text_for_display(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return fix_mojibake(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return fix_mojibake(raw.decode("utf-8", errors="replace"))


def truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on", "да"}


def positive_int(value: str | None, default: int) -> int:
    try:
        parsed = int(str(value or "").strip())
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def env_quote_value(line: str) -> tuple[str, str] | None:
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    if text.startswith("export "):
        text = text[7:].strip()
    try:
        parts = shlex.split(text, comments=False, posix=True)
    except ValueError:
        parts = [text]
    if not parts or "=" not in parts[0]:
        return None
    key, value = parts[0].split("=", 1)
    return key.strip(), value


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    try:
        text = path.read_text(encoding="utf-8-sig", errors="ignore").replace("\r\n", "\n")
    except OSError:
        return values
    for line in text.splitlines():
        item = env_quote_value(line)
        if item:
            values[item[0]] = item[1]
    return values


def yt_dlp_command(allow_missing: bool = True) -> list[str]:
    configured_json = os.environ.get("YTD_YT_DLP_COMMAND_JSON", "").strip()
    if configured_json:
        try:
            configured = json.loads(configured_json)
            if isinstance(configured, list) and all(isinstance(item, str) for item in configured):
                return configured
        except json.JSONDecodeError:
            pass
    configured = os.environ.get("YTD_YT_DLP_COMMAND", "").strip()
    if configured:
        try:
            parts = shlex.split(configured, posix=(os.name != "nt"))
            if os.name == "nt":
                parts = [part[1:-1] if len(part) >= 2 and part[0] == part[-1] == '"' else part for part in parts]
            return parts
        except ValueError:
            return [configured]
    managed = managed_yt_dlp_path()
    if managed.is_file():
        return [str(managed)]
    app_dir = Path(os.environ.get("YTD_APP_DIR") or Path(__file__).resolve().parent)
    bundled = app_dir / "tools" / "linux" / "yt-dlp"
    if os.name != "nt" and bundled.is_file():
        return [sys.executable, str(bundled)]
    found = shutil.which("yt-dlp")
    if found:
        return [found]
    return ["yt-dlp"] if allow_missing else []


def deno_runtime_arg() -> str:
    configured = os.environ.get("YTD_DENO_PATH", "").strip()
    if configured and Path(configured).is_file():
        return f"deno:{configured}"
    found = shutil.which("deno")
    if found:
        return f"deno:{found}"
    return "deno"


def utf8_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8:replace"
    env["PYTHONLEGACYWINDOWSSTDIO"] = "0"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def safe_print(message: object, *, file=None) -> None:
    stream = file if file is not None else sys.stdout
    if stream is None:
        return
    text = fix_mojibake(str(message))
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        safe_text = text.encode(encoding, errors="replace").decode(encoding, errors="replace")
        print(safe_text, file=stream)


def _redirected_windows_output(number: int):
    if os.name != "nt":
        return None
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes = [w.DWORD]
    kernel.GetStdHandle.restype = w.HANDLE
    kernel.GetFileType.argtypes = [w.HANDLE]
    kernel.GetFileType.restype = w.DWORD
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.DuplicateHandle.argtypes = [w.HANDLE, w.HANDLE, w.HANDLE, c.POINTER(w.HANDLE), w.DWORD, w.BOOL, w.DWORD]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    handle = kernel.GetStdHandle(number & 0xffffffff)
    if not handle or kernel.GetFileType(handle) not in {1, 3}:
        return None
    process = kernel.GetCurrentProcess()
    duplicate = w.HANDLE()
    if not kernel.DuplicateHandle(process, handle, process, c.byref(duplicate), 0, False, 2):
        return None
    # The windowed bootloader leaves sys.stdout=None even when the parent
    # supplies a valid pipe. Own a duplicate, never close the parent's handle.
    try:
        fd = msvcrt.open_osfhandle(duplicate.value, os.O_WRONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(duplicate)
        raise
    try:
        return open(fd, "w", encoding="utf-8", errors="replace", buffering=1)
    except BaseException:
        os.close(fd)
        raise


@contextlib.contextmanager
def helper_stdio():
    previous = {name: getattr(sys, name) for name in ("stdout", "stderr")}
    owned = []
    try:
        for name, number in (("stdout", -11), ("stderr", -12)):
            if previous[name] is None:
                try:
                    stream = _redirected_windows_output(number)
                except (OSError, ValueError):
                    stream = None
                if stream is None:
                    stream = open(os.devnull, "w", encoding="utf-8")
                owned.append(stream)
                setattr(sys, name, stream)
        yield
    finally:
        for name, stream in previous.items():
            setattr(sys, name, stream)
        for stream in owned:
            with contextlib.suppress(OSError):
                stream.close()


def looks_like_youtube_url(url: str) -> bool:
    return str(url or "").strip().startswith(YOUTUBE_URL_PREFIXES)


def extract_video_id(url: str) -> str:
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        if parsed.netloc.lower().endswith("youtu.be"):
            candidate = parsed.path.strip("/").split("/")[0]
            if len(candidate) == 11:
                return candidate
        query = urllib.parse.parse_qs(parsed.query)
        candidate = (query.get("v") or [""])[0]
        if len(candidate) == 11:
            return candidate
        parts = [part for part in parsed.path.split("/") if part]
        for marker in ("shorts", "live", "embed"):
            if marker in parts:
                index = parts.index(marker)
                if index + 1 < len(parts) and len(parts[index + 1]) == 11:
                    return parts[index + 1]
    except Exception:
        return ""
    return ""


def media_source_from_url(url: str) -> str:
    try:
        host = (urllib.parse.urlparse(str(url or "").strip()).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com"):
        return "youtube"
    if host == "rutube.ru" or host.endswith(".rutube.ru"):
        return "rutube"
    if host in {"vk.com", "vk.ru", "vkvideo.ru"} or host.endswith((".vk.com", ".vk.ru", ".vkvideo.ru")):
        return "vk"
    return ""


def normalize_media_source(value: str | None, url: str = "") -> str:
    source = str(value or "").strip().lower()
    if source.startswith("youtube"):
        return "youtube"
    if source.startswith("rutube"):
        return "rutube"
    if source == "vk" or source.startswith("vk:"):
        return "vk"
    return media_source_from_url(url)


def normalize_channel_url(url: str) -> str:
    """Validate tracked channels and Rutube shows separately from video links."""
    text = str(url or "").strip()
    if re.search(r"[\s\x00-\x1f\x7f]", text):
        return ""
    try:
        parsed = urllib.parse.urlsplit(text)
        if (parsed.scheme not in {"http", "https"} or parsed.username is not None
                or parsed.password is not None or parsed.port is not None):
            return ""
        host = (parsed.hostname or "").lower()
        path = parsed.path.rstrip("/")
        if re.search(r"%(?:2f|5c|00)", path, re.IGNORECASE):
            return ""
        if host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            match = re.fullmatch(
                r"/(@[^/#?\\]+|(?:channel|c|user)/[^/#?\\]+)"
                r"(?:/(?:videos|shorts|streams|featured|about|community|playlists))?", path,
            )
            return f"https://www.youtube.com/{match[1]}" if match else ""
        if host in {"rutube.ru", "www.rutube.ru"}:
            show = re.fullmatch(r"/metainfo/tv/([0-9]+)", path)
            if show:
                return f"https://rutube.ru/metainfo/tv/{int(show[1])}"
            match = re.fullmatch(r"/(channel/[0-9]+|u/\w+)(?:/(?:videos|shorts))?", path)
            if match:
                root = match[1]
                if root.startswith("channel/"):
                    root = f"channel/{int(root.split('/')[1])}"
                return f"https://rutube.ru/{root}"
    except ValueError:
        pass
    return ""


def is_rutube_collection(channel: str) -> bool:
    return normalize_channel_url(channel).startswith("https://rutube.ru/metainfo/tv/")


def channel_sections(channel: str) -> tuple[str, ...]:
    source = media_source_from_url(normalize_channel_url(channel))
    if source == "youtube":
        return ("videos", "shorts", "streams")
    if source == "rutube":
        return ("videos",) if is_rutube_collection(channel) else ("videos", "shorts")
    return ()


def channel_section_url(channel: str, section: str) -> str:
    normalized = normalize_channel_url(channel)
    if section not in channel_sections(normalized):
        return ""
    if is_rutube_collection(normalized):
        return normalized
    return f"{normalized}/{section}"


def channel_recent_playlist_args(channel: str, limit: int) -> list[str]:
    if is_rutube_collection(channel):
        # Rutube show playlists run oldest-first; yt-dlp's range end is inclusive.
        return ["--playlist-items", f"-1:-{limit}:-1", "--no-lazy-playlist"]
    return ["--playlist-items", f"1-{limit}"]


def channel_supports_paid_check(channel: str) -> bool:
    return media_source_from_url(normalize_channel_url(channel)) == "youtube"


def _rutube_artwork_url(candidate: str) -> str:
    try:
        image_url = urllib.parse.urlsplit(candidate)
        host = (image_url.hostname or "").lower()
        if (image_url.scheme == "https" and image_url.username is None
                and image_url.password is None and image_url.port is None
                and any(host == domain or host.endswith("." + domain)
                        for domain in ("rutube.ru", "rtbcdn.ru", "rutubelist.ru"))):
            return candidate
    except ValueError:
        pass
    return ""


def rutube_channel_metadata(channel: str, command: list[str], *, env=None) -> dict:
    """Resolve tracked Rutube sources and fetch their own public artwork."""
    normalized = normalize_channel_url(channel)
    if media_source_from_url(normalized) != "rutube":
        raise ValueError("Invalid Rutube channel URL")
    result = subprocess.run(
        command + ["--ignore-config", "--no-cache-dir", "--flat-playlist", "--playlist-items", "1",
                   "--dump-single-json", "--skip-download", "--socket-timeout", "10",
                   "--retries", "0", "--extractor-retries", "0", normalized],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env if env is not None else utf8_subprocess_env(), timeout=45, check=False,
    )
    if result.returncode:
        raise ValueError((result.stderr or "Rutube channel metadata unavailable").strip()[-500:])
    data = json.loads(result.stdout)
    channel_id = str(data.get("id") or "") if isinstance(data, dict) else ""
    if not re.fullmatch(r"[0-9]+", channel_id):
        raise ValueError("Rutube did not return a channel ID")
    collection = is_rutube_collection(normalized)
    if collection and int(channel_id) != int(normalized.rsplit("/", 1)[1]):
        raise ValueError("Rutube returned a different collection ID")
    canonical = normalized if collection else f"https://rutube.ru/channel/{int(channel_id)}"
    entry = next((e for e in (data.get("entries") or []) if isinstance(e, dict)), {})
    title = str((data.get("title") if collection else entry.get("uploader")) or f"Rutube {channel_id}")
    thumbnail = ""
    # Flat playlists omit channel avatars and show posters.
    metadata_url = (f"https://rutube.ru/api/metainfo/tv/{channel_id}/?format=json" if collection
                    else f"https://rutube.ru/api/video/person/{channel_id}/?page=1&format=json")
    request = urllib.request.Request(
        metadata_url,
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://rutube.ru/"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # nosec B310
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) <= 2 * 1024 * 1024:
            page = json.loads(raw)
            if collection and str(page.get("id")) == channel_id:
                title = str(page.get("name") or title)
                thumbnail = next((url for field in ("picture", "poster_url", "vertical_poster_url")
                                  if (url := _rutube_artwork_url(str(page.get(field) or "")))), "")
            for video in ([] if collection else page.get("results", [])):
                author = video.get("author") or {}
                if str(author.get("id")) == channel_id:
                    title = str(author.get("name") or title)
                    thumbnail = _rutube_artwork_url(str(author.get("avatar_url") or ""))
                    break
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # Missing artwork must not prevent adding or scanning a channel.
    return {"channel": canonical, "title": title, "thumbnail_url": thumbnail}


def extract_media_id(url: str, source: str = "") -> str:
    text = str(url or "").strip()
    source = normalize_media_source(source, text)
    if source == "youtube":
        return extract_video_id(text)
    try:
        parsed = urllib.parse.urlparse(text)
        decoded = urllib.parse.unquote(text)
    except ValueError:
        return ""
    if source == "rutube":
        match = re.search(
            r"/(?:live/)?video(?:/private)?/(?P<id>[a-z0-9]{8,64})(?:[/#?]|$)|"
            r"/(?:play/)?embed/(?P<embed_id>[a-z0-9]{8,64})(?:[/#?]|$)",
            parsed.path,
            re.IGNORECASE,
        )
        return (match.group("id") or match.group("embed_id")) if match else ""
    if source == "vk":
        match = re.search(r"(?:video|clip)(?P<id>-?\d+_\d+)", decoded, re.IGNORECASE)
        if match:
            return match.group("id")
        query = urllib.parse.parse_qs(parsed.query)
        owner_id = (query.get("oid") or [""])[0]
        video_id = (query.get("id") or [""])[0]
        if re.fullmatch(r"-?\d+", owner_id) and re.fullmatch(r"\d+", video_id):
            return f"{owner_id}_{video_id}"
    return ""


def looks_like_supported_media_url(url: str) -> bool:
    text = str(url or "").strip()
    source = media_source_from_url(text)
    return source in SUPPORTED_MEDIA_SOURCES and bool(extract_media_id(text, source))


def media_key(source: str, media_id: str, url: str = "") -> str:
    normalized_source = normalize_media_source(source, url)
    normalized_id = str(media_id or "").strip()
    if not normalized_source or not normalized_id or normalized_id == "unknown":
        return ""
    return f"{normalized_source}:{normalized_id}"


def canonical_media_url(source: str, media_id: str, fallback: str = "") -> str:
    source = normalize_media_source(source, fallback)
    media_id = str(media_id or "").strip()
    if not media_id or media_id == "unknown":
        return str(fallback or "").strip()
    if source == "youtube":
        return f"https://www.youtube.com/watch?v={media_id}"
    if source == "rutube":
        return f"https://rutube.ru/video/{media_id}/"
    if source == "vk":
        return f"https://vk.com/video{media_id}"
    return str(fallback or "").strip()


def archive_entry_source(entry: dict) -> str:
    source_url = str(entry.get("source_url") or entry.get("youtube_url") or "").strip()
    source = normalize_media_source(entry.get("source") or entry.get("extractor"), source_url)
    if source:
        return source
    # Detailed archive entries created before multi-source support are YouTube records.
    return "youtube" if entry.get("video_id") else ""


def archive_entry_media_id(entry: dict) -> str:
    return str(entry.get("media_id") or entry.get("video_id") or "").strip()


def archive_entry_source_url(entry: dict) -> str:
    source_url = str(entry.get("source_url") or entry.get("youtube_url") or "").strip()
    if source_url:
        return source_url
    return canonical_media_url(archive_entry_source(entry), archive_entry_media_id(entry))


def media_resolution_from_path(value: str | Path | None) -> str:
    match = MEDIA_RESOLUTION_RE.search(str(value or ""))
    return match.group("height") if match else ""


def archive_entry_file_exists(entry: dict) -> bool:
    path_text = str(entry.get("file_path") or "").strip()
    if not path_text:
        return False
    path = Path(path_text)
    candidates = [path]
    if path.name and not path.name.startswith("+"):
        candidates.append(path.with_name("+" + path.name))
    elif path.name.startswith("+") and len(path.name) > 1:
        candidates.append(path.with_name(path.name[1:]))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return True
        except OSError:
            continue
    return False


def archive_entry_matches_variant(
    entry: dict,
    *,
    resolution: str,
    audio_format_id: str = "",
    audio_language: str = "",
    subtitle_selection: str = "none",
    audio_format_ids: list[str] | None = None,
    audio_languages: list[str] | None = None,
    subtitle_selections: list[str] | None = None,
) -> bool:
    requested_resolution = str(entry.get("requested_resolution") or entry.get("resolution") or "").strip().lower()
    if not requested_resolution:
        requested_resolution = media_resolution_from_path(entry.get("filename") or entry.get("file_path"))
    if requested_resolution.rstrip("p") != str(resolution or "").strip().lower().rstrip("p"):
        return False

    selected_audio_ids = sorted({
        str(value or "").strip()
        for value in (audio_format_ids if audio_format_ids is not None else [audio_format_id])
        if str(value or "").strip()
    })
    selected_audio_languages = sorted({
        str(value or "").strip().lower()
        for value in (audio_languages if audio_languages is not None else [audio_language])
        if str(value or "").strip().lower() not in {"", "auto"}
    })
    entry_audio_tracks = entry.get("audio_tracks")
    if isinstance(entry_audio_tracks, list):
        entry_audio_ids = sorted({
            str(track.get("format_id") or "").strip()
            for track in entry_audio_tracks
            if isinstance(track, dict) and str(track.get("format_id") or "").strip()
        })
        entry_audio_languages = sorted({
            str(track.get("language") or "").strip().lower()
            for track in entry_audio_tracks
            if isinstance(track, dict) and str(track.get("language") or "").strip().lower() not in {"", "auto"}
        })
    else:
        entry_audio_id = str(entry.get("audio_format_id") or "").strip()
        entry_audio_ids = [entry_audio_id] if entry_audio_id else []
        entry_audio_language = str(entry.get("audio_language") or "").strip().lower()
        entry_audio_languages = [entry_audio_language] if entry_audio_language not in {"", "auto"} else []
    if selected_audio_ids:
        if entry_audio_ids:
            if entry_audio_ids != selected_audio_ids:
                return False
        elif not selected_audio_languages or entry_audio_languages != selected_audio_languages:
            return False
    elif entry_audio_ids or entry_audio_languages:
        return False

    selected_subtitles = sorted({
        str(value or "").strip().lower()
        for value in (subtitle_selections if subtitle_selections is not None else [subtitle_selection])
        if str(value or "").strip().lower() not in {"", "none"}
    })
    entry_subtitle_values = entry.get("subtitle_selections")
    if isinstance(entry_subtitle_values, list):
        entry_subtitles = sorted({
            str(value or "").strip().lower()
            for value in entry_subtitle_values
            if str(value or "").strip().lower() not in {"", "none"}
        })
    else:
        legacy_subtitle = str(entry.get("subtitle_selection") or "none").strip().lower()
        entry_subtitles = [] if legacy_subtitle in {"", "none"} else [legacy_subtitle]
    return entry_subtitles == selected_subtitles


class SingleInstanceLock:
    def __init__(self, name: str, lock_dir: str | Path | None = None) -> None:
        configured = os.environ.get("YTD_LOCK_DIR", "").strip()
        if lock_dir is not None:
            lock_dir = Path(lock_dir)
        elif configured:
            lock_dir = Path(configured)
        elif os.name == "nt":
            lock_dir = Path(os.environ.get("TEMP", tempfile.gettempdir()))
        else:
            runtime_dir = os.environ.get("XDG_RUNTIME_DIR", "").strip()
            lock_dir = (
                Path(runtime_dir) / "yt-harvester"
                if runtime_dir
                else Path(tempfile.gettempdir()) / f"yt-harvester-{os.getuid()}"
            )
        self.path = lock_dir / name
        self.handle = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            with contextlib.suppress(OSError):
                if self.path.parent.resolve() != Path(tempfile.gettempdir()).resolve():
                    self.path.parent.chmod(0o700)
        if os.name == "nt":
            self.handle = self.path.open("a+")
        else:
            flags = os.O_RDWR | os.O_CREAT
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                descriptor = os.open(self.path, flags, 0o600)
            except OSError:
                return False
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid():
                os.close(descriptor)
                return False
            self.handle = os.fdopen(descriptor, "a+")
            with contextlib.suppress(OSError):
                os.fchmod(self.handle.fileno(), 0o600)
        try:
            if os.name == "nt":
                import msvcrt

                try:
                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    return False
            else:
                import fcntl

                try:
                    fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return False
        except Exception:
            return True
        return True

    def release(self) -> None:
        if not self.handle:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        with contextlib.suppress(Exception):
            self.handle.close()
        self.handle = None
