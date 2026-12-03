import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tests import run_harvester_linux_formats as qa


class LinuxFormatHarnessTests(unittest.TestCase):
    def test_process_ownership_excludes_parent_and_unrelated_cmdline_matches(self):
        rows = {
            10: {"pid": 10, "ppid": 1, "args": ["test-parent"]},
            20: {"pid": 20, "ppid": 10, "args": ["strace"]},
            30: {"pid": 30, "ppid": 20, "args": ["harvester"]},
            40: {"pid": 40, "ppid": 30, "args": ["player"]},
            50: {"pid": 50, "ppid": 1, "args": ["/tmp/qa/case"]},
        }
        with patch.object(qa, "processes", return_value=rows):
            self.assertEqual({p["pid"] for p in qa.descendants(20)}, {20, 30, 40})

    def test_native_window_selection_ignores_video_children_and_prefers_main_window(
        self,
    ):
        desktop = object.__new__(qa.Desktop)
        desktop.command = Mock(
            side_effect=["1\n2\n3", "WIDTH=900\nHEIGHT=620", "WIDTH=200\nHEIGHT=150"]
        )
        replies = [
            Mock(stdout="Root window id: 0xff\nParent window id: 0xaa"),
            Mock(stdout="Root window id: 0xff\nParent window id: 0xff"),
            Mock(stdout="Root window id: 0xff\nParent window id: 0xff"),
        ]
        with patch.object(qa.subprocess, "run", side_effect=replies):
            self.assertEqual(desktop.windows(123), [2, 3])

    def test_reopen_click_does_not_wait_forever_for_an_already_positioned_pointer(self):
        desktop = object.__new__(qa.Desktop)
        desktop.command = Mock()
        with patch.object(qa.time, "sleep"):
            desktop.click(123, 158, 524)
        self.assertEqual(desktop.command.call_args_list[0].args,("windowraise",123))
        self.assertEqual(desktop.command.call_args_list[1].args,("windowfocus",123))
        self.assertEqual(
            desktop.command.call_args_list[2].args,
            ("mousemove", "--window", 123, 158, 524),
        )
        self.assertEqual(desktop.command.call_args_list[3].args, ("click", "1"))

    def test_unisolated_run_is_rejected_before_work_directory_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary) / "must-not-exist"
            with (
                patch.object(
                    qa.sys, "argv", ["qa", "--fixtures", temporary, "--work", str(work)]
                ),
                patch.dict(os.environ, {}, clear=True),
                self.assertRaises(AssertionError),
            ):
                qa.main()
            self.assertFalse(work.exists())


if __name__ == "__main__":
    unittest.main()
