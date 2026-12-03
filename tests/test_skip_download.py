import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from scripts.downloader import Downloader
from i18n_locales import SKIP_TRANSLATIONS


class SkipDownloadTests(unittest.TestCase):
    def run_skip(self, mode, playlist=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(os.environ, {
                'YTD_APP_DIR': directory, 'YTD_DATA_DIR': directory,
                'YTD_CONFIG_DIR': directory, 'YTD_TEMP_DIR': str(root / 'temp'),
                'YTD_FINAL_DIR': str(root / 'final'),
            }, clear=True):
                downloader = Downloader()
            downloader.prepare()
            downloader.channel_url = 'https://youtu.be/aaaaaaaaaaa'
            destination = root / 'temp' / 'Title [youtube] [aaaaaaaaaaa] [queue] [720p].mp4'
            code = f"import time; print({'[download] Destination: ' + str(destination)!r}, flush=True); time.sleep(20)"
            def request():
                deadline = time.monotonic() + 4
                while not downloader.active_media and time.monotonic() < deadline:
                    time.sleep(.02)
                if downloader.active_media:
                    (root / 'skip-request.json').write_text(json.dumps({'media': downloader.active_media, 'mode': mode}))
            writer = threading.Thread(target=request)
            writer.start()
            original_popen = subprocess.Popen
            restarted = []
            def child(command, **kwargs):
                if '--match-filter' in command:
                    restarted.append(command)
                    return original_popen([sys.executable, '-u', '-c', "print('NEXT VIDEO')"], **kwargs)
                return original_popen(command, **kwargs)
            try:
                with patch('scripts.downloader.subprocess.Popen', side_effect=child):
                    lines = downloader.run_yt_dlp([sys.executable, '-u', '-c', code], 'videos' if playlist else 'queue')
            finally:
                writer.join(5)
            if playlist:
                self.assertEqual(lines, ['NEXT VIDEO'])
                self.assertEqual(restarted[0][restarted[0].index('--match-filter') + 1], "id != 'aaaaaaaaaaa'")
            else:
                self.assertEqual(lines, ['[HarvesterSkip] ' + mode])
            self.assertEqual(downloader.failed_count, 0)
            self.assertEqual(downloader.archive_has_video('youtube', 'aaaaaaaaaaa'), mode == 'archive')
            self.assertEqual(bool(downloader.read_nonempty_lines(downloader.queue_file)), mode == 'later')
            self.assertIn(('youtube', 'aaaaaaaaaaa'), downloader.skipped_media)

    def test_later_keeps_queue_not_archive(self):
        self.run_skip('later')

    def test_archive_marks_without_fake_file(self):
        self.run_skip('archive')

    def test_playlist_continues_excluding_deferred_video(self):
        self.run_skip('later', playlist=True)

    def test_all_languages_have_choices(self):
        from xml.etree import ElementTree as ET
        root = Path(__file__).resolve().parents[1] / 'android/app/src/main/res'
        for lang, values in SKIP_TRANSLATIONS.items():
            suffix = '' if lang == 'en' else '-zh-rCN' if lang == 'zh' else '-' + lang
            strings = {n.attrib['name']: n.text for n in ET.parse(root / ('values' + suffix) / 'strings.xml').getroot()}
            self.assertEqual(len(values), 3)
            for key in ('skip_title', 'skip_later', 'skip_archive'):
                self.assertTrue(strings[key])


if __name__ == '__main__':
    unittest.main()
