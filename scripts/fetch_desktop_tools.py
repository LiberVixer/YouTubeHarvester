"""Stage hash-pinned desktop media tools without modifying system packages."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

TOOLS = {
    "linux": {
        "ffmpeg": (
            "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-03-12-48/ffmpeg-n9.1-7-gb19b76de55-linux64-gpl-9.1.tar.xz",
            "8ad2a4b59a8b5021fdf9c62738df697a7e3cf366f2369ca2049bf8e8a6967223",
            ("ffmpeg", "ffprobe")),
        "deno": (
            "https://github.com/denoland/deno/releases/download/v2.9.8/deno-x86_64-unknown-linux-gnu.zip",
            "e890975bc2549807bbcc0b584ffafda72cc7c93349dd99c80483dd784f6c4609",
            ("deno",)),
    },
    "windows": {
        "ffmpeg": (
            "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip",
            "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
            ("ffmpeg.exe", "ffprobe.exe")),
        "deno": (
            "https://github.com/denoland/deno/releases/download/v2.9.8/deno-x86_64-pc-windows-msvc.zip",
            "cba84b26e0df5ae7f74fc66b86a95b866872a86292ebd84fa1e959927edd93bf",
            ("deno.exe",)),
    },
}


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def unpack(archive, directory, wanted, *, notices=False):
    found = set()
    selected = set(wanted) | ({"LICENSE", "LICENSE.txt", "README.txt"} if notices else set())
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                name = Path(entry.filename).name
                if name not in selected:
                    continue
                if name in found or entry.file_size > 400 * 1024 * 1024:
                    raise ValueError("Unexpected tool archive entry")
                with source.open(entry) as inp, (directory / name).open('xb') as out:
                    shutil.copyfileobj(inp, out)
                found.add(name)
    else:
        with tarfile.open(archive) as source:
            for entry in source:
                name = Path(entry.name).name
                if name not in selected:
                    continue
                if name in found or not entry.isfile() or entry.size > 400 * 1024 * 1024:
                    raise ValueError("Unexpected tool archive entry")
                with source.extractfile(entry) as inp, (directory / name).open('xb') as out:
                    shutil.copyfileobj(inp, out)
                found.add(name)
    if not set(wanted) <= found:
        raise ValueError("Required executables absent")
    if notices and not found.intersection({"LICENSE", "LICENSE.txt"}):
        raise ValueError("Required upstream license absent")
    for name in wanted:
        (directory / name).chmod(0o755)


def fetch(platform, output, cache):
    cache.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    for tool, (url, expected, names) in TOOLS[platform].items():
        target = output / tool
        if target.exists() or target.is_symlink():
            raise ValueError(f"Refusing to overwrite {target}")
        archive = cache / (expected + ('.zip' if url.endswith('.zip') else '.tar.xz'))
        if not archive.exists():
            temporary = archive.with_suffix(archive.suffix + '.part')
            subprocess.run(['curl', '-fLSs', '--retry', '4', '--connect-timeout', '20',
                            '--max-time', '1200', url, '-o', str(temporary)], check=True)
            actual = sha256_file(temporary)
            if actual != expected:
                temporary.unlink()
                raise ValueError("Downloaded archive SHA-256 mismatch")
            temporary.replace(archive)
        if sha256_file(archive) != expected:
            raise ValueError("Cached archive SHA-256 mismatch")
        with tempfile.TemporaryDirectory(prefix=tool + '-', dir=output) as staging:
            staging = Path(staging)
            unpack(archive, staging, names, notices=tool == 'ffmpeg')
            if platform == 'linux':
                result = subprocess.run([str(staging / names[0]), '-version' if tool == 'ffmpeg' else '--version'],
                                        capture_output=True, text=True, check=True)
                line = result.stdout.splitlines()[0]
                if not line.startswith('ffmpeg version n9.1' if tool == 'ffmpeg' else 'deno 2.9.8'):
                    raise ValueError("Unexpected executable version")
                print(line, flush=True)
            staging.rename(target)
        print(f"Verified {platform} {tool}: {expected}", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--platform', choices=TOOLS, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, default=Path('dist/component-cache'))
    args = parser.parse_args()
    fetch(args.platform, args.output, args.cache)
