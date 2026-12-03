"""Match bundled Python sources to their pinned preferred-source distribution."""
import argparse
import configparser
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
import zipfile


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_payload(bundled, source, expected_source_sha256, auxiliary):
    if digest(source) != expected_source_sha256:
        raise ValueError('yt-dlp preferred-source archive checksum mismatch')
    preferred = {}
    with tarfile.open(source) as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('Unsafe source path')
            if member.isfile() and path.suffix == '.py' and len(path.parts) > 1:
                key = str(PurePosixPath(*path.parts[1:]))
                if key in preferred:
                    raise ValueError('Duplicate Python source')
                preferred[key] = archive.extractfile(member).read()
    matched = 0
    with zipfile.ZipFile(bundled) as archive:
        for name in archive.namelist():
            if name in auxiliary:
                if hashlib.sha256(archive.read(name)).hexdigest() != auxiliary[name]:
                    raise ValueError('Previously reviewed auxiliary changed: ' + name)
            elif name.endswith('.py'):
                key = 'yt_dlp/__main__.py' if name == '__main__.py' else name
                if key not in preferred or archive.read(name) != preferred[key]:
                    raise ValueError('Bundled Python differs from preferred source: ' + name)
                matched += 1
        if not matched or not set(auxiliary) <= set(archive.namelist()):
            raise ValueError('Missing Python or auxiliary sources')
    return {'preferredPythonFilesMatched': matched, 'unchangedAuxiliaryFiles': len(auxiliary)}


def verify_android(android):
    lock = json.loads((android / 'native/yt-dlp-source-lock.json').read_text())
    runtime = configparser.ConfigParser(interpolation=None)
    runtime.read_string('[runtime]\n' + (android / 'runtime.properties').read_text())
    bundled = android / 'app/src/main/res/raw/ytdlp'
    if lock['version'] != runtime['runtime']['version'] or digest(bundled) != runtime['runtime']['sha256']:
        raise ValueError('Bundled runtime version or checksum differs from its source lock')
    report = verify_payload(bundled, android / 'native' / lock['archive'], lock['sha256'], lock['auxiliarySha256'])
    return {**report, 'version': lock['version'], 'sourceSha256': lock['sha256'], 'exactApkReviewComplete': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--android', type=Path, default=Path(__file__).resolve().parents[1])
    print(json.dumps(verify_android(parser.parse_args().android), indent=2))
