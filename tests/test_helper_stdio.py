import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from yth_common import helper_stdio


class HelperStdioTests(unittest.TestCase):
    def test_existing_streams_remain_open_and_unchanged(self):
        output, error = io.StringIO(), io.StringIO()
        with patch.object(sys, "stdout", output), patch.object(sys, "stderr", error):
            with helper_stdio():
                print("progress")
                print("diagnostic", file=sys.stderr)
            self.assertIs(sys.stdout, output)
            self.assertIs(sys.stderr, error)
        self.assertEqual(output.getvalue(), "progress\n")
        self.assertFalse(error.closed)

    def test_absent_streams_are_restored_on_error(self):
        streams = [io.StringIO(), io.StringIO()]
        with (patch.object(sys, "stdout", None), patch.object(sys, "stderr", None),
              patch("yth_common._redirected_windows_output", side_effect=streams)):
            with self.assertRaisesRegex(ValueError, "test"):
                with helper_stdio():
                    print("progress")
                    raise ValueError("test")
            self.assertIsNone(sys.stdout)
            self.assertIsNone(sys.stderr)
        self.assertTrue(all(s.closed for s in streams))

    @unittest.skipUnless(os.name == "nt", "Native Windows redirected handles")
    def test_windowed_python_recovers_redirected_pipe(self):
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if not pythonw.exists():
            self.skipTest("pythonw.exe not available")
        code = ("import sys; from yth_common import helper_stdio; "
                "sys.stdout=None; sys.stderr=None\n"
                "with helper_stdio():\n print('progress \\u0420\\u0443\\u0441\\u0441\\u043a\\u0438\\u0439', flush=True)\n")
        child = subprocess.run([str(pythonw), "-c", code], capture_output=True,
                               encoding="utf-8", timeout=20, cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stdout, "progress \u0420\u0443\u0441\u0441\u043a\u0438\u0439\n")


if __name__ == "__main__":
    unittest.main()
