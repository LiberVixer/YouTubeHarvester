import os
from pathlib import Path
import tempfile
import time
import unittest

from check_android_device_results import check_results


class DeviceReportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def report(self, tests=36, failures=0, errors=0, skipped=0, name='TEST-device.xml'):
        path = self.root / name
        path.write_text(f'<testsuites tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}"/>')
        return path

    def test_missing_xml_is_not_a_pass(self):
        with self.assertRaises(ValueError):
            check_results(self.root, 36)

    def test_zero_tests_is_not_a_pass(self):
        self.report(tests=0)
        with self.assertRaises(ValueError):
            check_results(self.root, 36)

    def test_skipped_tests_do_not_count_as_passed(self):
        self.report(skipped=1)
        with self.assertRaises(ValueError):
            check_results(self.root, 36)

    def test_failures_and_errors_are_rejected(self):
        for counts in ({'failures': 1}, {'errors': 1}):
            self.report(tests=40, **counts)
            with self.assertRaises(ValueError):
                check_results(self.root, 36)

    def test_insufficient_count_is_rejected(self):
        self.report(tests=35)
        with self.assertRaises(ValueError):
            check_results(self.root, 36)

    def test_stale_report_is_not_a_pass(self):
        path = self.report()
        os.utime(path, (1, 1))
        with self.assertRaises(ValueError):
            check_results(self.root, 36, time.time() - 10)

    def test_valid_reports_are_counted(self):
        self.report(tests=18)
        self.report(tests=18, name='TEST-second.xml')
        self.assertEqual(check_results(self.root, 36)['passed'], 36)

    def test_malformed_report_is_rejected(self):
        self.report().write_text('<testsuites')
        with self.assertRaises(ValueError):
            check_results(self.root, 36)


if __name__ == '__main__':
    unittest.main()
