import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "tools")))

import run_logged  # noqa: E402


class RunLoggedTests(unittest.TestCase):
    def test_should_echo_line_filters_noise_and_keeps_milestones(self) -> None:
        self.assertTrue(run_logged.should_echo_line("Test Suite 'NeiroTests' started at 10:00:00.\n"))
        self.assertTrue(run_logged.should_echo_line("Test Case '-[NeiroTests.Foo testBar]' failed (0.123 seconds).\n"))
        self.assertTrue(run_logged.should_echo_line("/src/Foo.swift:42:10: error: cannot find 'x'\n"))
        self.assertTrue(run_logged.should_echo_line("** TEST FAILED **\n"))
        self.assertTrue(run_logged.should_echo_line("=== Running iOS XCTest suite ===\n"))

        self.assertFalse(run_logged.should_echo_line("2026-12-14 HALC_ProxyIOContext::IOWorkLoop: skipping cycle\n"))
        self.assertFalse(run_logged.should_echo_line("Test Case '-[NeiroTests.Foo testPass]' passed (0.001 seconds).\n"))
        self.assertFalse(run_logged.should_echo_line("\n"))

    def test_stream_command_captures_full_log_and_returns_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = os.path.join(tmp, "out", "tests.log")
            stdout_buf = io.StringIO()
            py_script = (
                "import sys; "
                "print('noisy debug line'); "
                "print(\"Test Suite 'DemoTests' started at now\"); "
                "print(\"Test Case '-[DemoTests testFail]' failed (0.1 seconds).\"); "
                "sys.exit(3)"
            )
            with redirect_stdout(stdout_buf):
                rc = run_logged.stream_command(
                    [sys.executable, "-c", py_script],
                    log_path=log_path,
                    heartbeat_seconds=0,
                )
            self.assertEqual(rc, 3)
            with open(log_path, "r", encoding="utf-8") as fh:
                full_log = fh.read()
            self.assertIn("noisy debug line", full_log)
            self.assertIn("DemoTests", full_log)
            streamed = stdout_buf.getvalue()
            self.assertNotIn("noisy debug line", streamed)
            self.assertIn("Test Suite 'DemoTests' started", streamed)
            self.assertIn("failed (0.1 seconds).", streamed)


if __name__ == "__main__":
    unittest.main()
