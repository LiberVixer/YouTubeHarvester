import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile

from verify_ytdlp_source import verify_android, verify_payload


class YtdlpSourceTests(unittest.TestCase):
    def test_real_bundled_sources_correspond_without_claiming_apk_review(self):
        result = verify_android(Path(__file__).resolve().parents[1])
        self.assertGreater(result['preferredPythonFilesMatched'], 1000)
        self.assertFalse(result['exactApkReviewComplete'])

    def test_changed_or_unknown_python_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / 'source.tar.gz'
            with tarfile.open(source, 'w:gz') as archive:
                info = tarfile.TarInfo('yt-dlp/yt_dlp/__main__.py')
                info.size = 4
                archive.addfile(info, io.BytesIO(b'code'))
            expected = hashlib.sha256(source.read_bytes()).hexdigest()
            for content, extra in [(b'code', False), (b'edit', False), (b'code', True)]:
                bundled = root / 'bundled.zip'
                with zipfile.ZipFile(bundled, 'w') as archive:
                    archive.writestr('__main__.py', content)
                    if extra:
                        archive.writestr('unknown.py', b'code')
                if content == b'code' and not extra:
                    self.assertEqual(verify_payload(bundled, source, expected, {})['preferredPythonFilesMatched'], 1)
                else:
                    with self.assertRaises(ValueError):
                        verify_payload(bundled, source, expected, {})


if __name__ == '__main__':
    unittest.main()
