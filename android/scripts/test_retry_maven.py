import contextlib
import io
import subprocess
import unittest
from unittest.mock import call, patch

from retry_maven import run_with_rate_limit_retries


class MavenRetryTest(unittest.TestCase):
    command = ["gradle", "--no-daemon", "--max-workers=2", ":app:assembleRelease"]
    limited = "Could not resolve example:dependency. Received status code 429 from server: Too Many Requests"

    def run_results(self, outputs):
        results = [subprocess.CompletedProcess(self.command, code, stdout=output) for code, output in outputs]
        with patch("retry_maven.subprocess.run", side_effect=results) as run, \
                patch("retry_maven.time.sleep") as sleep, contextlib.redirect_stdout(io.StringIO()):
            status = run_with_rate_limit_retries(self.command)
        return status, run, sleep

    def test_success_is_not_repeated(self):
        status, run, sleep = self.run_results([(0, "BUILD SUCCESSFUL")])
        self.assertEqual(0, status)
        self.assertEqual(1, run.call_count)
        sleep.assert_not_called()

    def test_rate_limit_has_bounded_backoff_and_preserves_command(self):
        status, run, sleep = self.run_results([(1, self.limited), (1, self.limited), (0, "BUILD SUCCESSFUL")])
        self.assertEqual(0, status)
        self.assertEqual([call(120), call(300)], sleep.call_args_list)
        self.assertEqual(3, run.call_count)
        for invocation in run.call_args_list:
            self.assertEqual(self.command, invocation.args[0])

    def test_persistent_rate_limit_stops_after_three_attempts(self):
        status, run, sleep = self.run_results([(7, self.limited)] * 3)
        self.assertEqual(7, status)
        self.assertEqual(3, run.call_count)
        self.assertEqual(2, sleep.call_count)

    def test_compiler_http404_and_other_failures_are_not_repeated(self):
        for output in ("Compilation failed: syntax error", "Could not resolve: HTTP 404",
                       "Received status code 429 from server: Too Many Requests\nCompilation failed"):
            with self.subTest(output=output):
                status, run, sleep = self.run_results([(17, output)])
                self.assertEqual(17, status)
                self.assertEqual(1, run.call_count)
                sleep.assert_not_called()
