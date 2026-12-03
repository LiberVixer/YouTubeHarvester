"""Desktop batch queue validation and reversible archive updates."""

import json
import os
import tempfile
from pathlib import Path

from yth_common import (
    archive_entry_media_id,
    archive_entry_source,
    extract_media_id,
    looks_like_supported_media_url,
    media_key,
    media_source_from_url,
    normalize_media_source,
)


def _read(path):
    return Path(path).read_bytes() if Path(path).exists() else None


def _text(content):
    return content.decode("utf-8-sig") if content is not None else ""


def _lines_bytes(lines):
    return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")


def _stage(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
    return pending


def _commit(changes):
    # Stage every new file and rollback image before touching the archive.
    staged, backups, replaced = {}, {}, []
    try:
        for path, (old, new) in changes.items():
            staged[path] = _stage(path, new)
            if old is not None:
                backups[path] = _stage(path, old)
        try:
            for path, pending in staged.items():
                os.replace(pending, path)
                replaced.append(path)
        except OSError as error:
            rollback_errors = []
            for path in reversed(replaced):
                try:
                    if path in backups:
                        os.replace(backups[path], path)
                    else:
                        path.unlink(missing_ok=True)
                except OSError as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if rollback_errors:
                # Keep recovery images when restoring the original data fails.
                recovery = ", ".join(str(path) for path in backups.values() if path.exists())
                backups.clear()
                raise OSError(f"{error}; rollback: {'; '.join(rollback_errors)}; recovery: {recovery}") from error
            raise
    finally:
        for pending in [*staged.values(), *backups.values()]:
            pending.unlink(missing_ok=True)


def add_queue_batch(text, queue_file, archive_file, details_file, *, redownload=False):
    queue_file, archive_file, details_file = map(Path, (queue_file, archive_file, details_file))
    originals = {path: _read(path) for path in (queue_file, archive_file, details_file)}
    queue_lines = _text(originals[queue_file]).splitlines()
    queued = {line.strip() for line in queue_lines if line.strip() and not line.lstrip().startswith("#")}
    queued_keys = {media_key(media_source_from_url(url), extract_media_id(url)) for url in queued}
    service_lines = _text(originals[archive_file]).splitlines()
    service_keys = []
    for line in service_lines:
        parts = line.split()
        service_keys.append(media_key(normalize_media_source(parts[0]), parts[1]) if len(parts) >= 2 else "")
    detail_lines = _text(originals[details_file]).splitlines()
    detail_keys = []
    for line in detail_lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            entry = None
        detail_keys.append(media_key(archive_entry_source(entry), archive_entry_media_id(entry)) if isinstance(entry, dict) else "")
    archived_keys = {key for key in [*service_keys, *detail_keys] if key}
    seen, resets, additions, errors = set(), set(), [], []
    result = {"added": 0, "duplicates": 0, "archived": 0, "reset": 0}
    for number, raw in enumerate(text.splitlines(), 1):
        url = raw.strip().lstrip("\ufeff").strip()
        if not url:
            continue
        if not looks_like_supported_media_url(url):
            errors.append((number, raw))
            continue
        key = media_key(media_source_from_url(url), extract_media_id(url))
        if key in seen:
            result["duplicates"] += 1
            continue
        seen.add(key)
        if key in archived_keys:
            if not redownload:
                result["archived"] += 1
                continue
            resets.add(key)
        if key in queued_keys or url in queued:
            result["duplicates"] += 1
            continue
        additions.append(url)
        queued_keys.add(key)
    changes = {}
    for path, lines, keys in ((archive_file, service_lines, service_keys), (details_file, detail_lines, detail_keys)):
        if any(key in resets for key in keys):
            changes[path] = (originals[path], _lines_bytes([line for line, key in zip(lines, keys) if key not in resets]))
    if additions:
        prefix = _text(originals[queue_file])
        new_queue = prefix + ("\n" if prefix and not prefix.endswith("\n") else "") + "\n".join(additions) + "\n"
        changes[queue_file] = (originals[queue_file], new_queue.encode("utf-8"))
    _commit(changes)
    result.update(added=len(additions), reset=len(resets), errors=errors,
                  remaining="\n".join(raw for _, raw in errors))
    return result
