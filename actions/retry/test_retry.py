"""The retry command: attempts, waits, exit status, standard input."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

RETRY = Path(__file__).with_name("retry")


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.work)], check=True))
        # A sleep that only records how long it was asked to wait.
        bin_dir = self.work / "bin"
        bin_dir.mkdir()
        sleep = bin_dir / "sleep"
        sleep.write_text(f'#!/bin/sh\necho "$1" >> "{self.work}/slept"\n')
        sleep.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "GITHUB_ACTIONS": "true"}

    def flaky(self, failures, status=7):
        """A command that fails `failures` times with `status`, then succeeds."""
        script = self.work / "flaky"
        script.write_text(
            "#!/usr/bin/env bash\n"
            f'count=$(( $(cat "{self.work}/count" 2>/dev/null || echo 0) + 1 ))\n'
            f'echo "$count" > "{self.work}/count"\n'
            f'cat >> "{self.work}/stdin"\n'
            f"[ \"$count\" -gt {failures} ] || exit {status}\n"
        )
        script.chmod(0o755)
        return str(script)

    def run_retry(self, *args, stdin=""):
        return subprocess.run(["bash", str(RETRY), *args], input=stdin, capture_output=True, text=True,
                              env=self.env)

    def read(self, name):
        path = self.work / name
        return path.read_text() if path.exists() else ""

    def test_success_runs_once_without_waiting(self):
        result = self.run_retry(self.flaky(0), "arg")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.read("count"), "1\n")
        self.assertEqual(self.read("slept"), "")

    def test_retries_until_success_doubling_the_wait(self):
        result = self.run_retry(self.flaky(3))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.read("count"), "4\n")
        self.assertEqual(self.read("slept").split(), ["10", "20", "40"])
        self.assertIn("::warning::", result.stdout)
        self.assertIn("attempt 3 of 4", result.stdout)

    def test_gives_up_with_the_last_status(self):
        result = self.run_retry("--attempts", "2", "--delay", "1", self.flaky(5, status=42))
        self.assertEqual(result.returncode, 42)
        self.assertEqual(self.read("count"), "2\n")
        self.assertEqual(self.read("slept").split(), ["1"])
        self.assertIn("failed 2 times", result.stderr)

    def test_stdin_reaches_every_attempt(self):
        result = self.run_retry("--stdin", "--", self.flaky(1), stdin="token\n")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.read("stdin"), "token\ntoken\n")

    def test_outside_actions_messages_go_to_stderr(self):
        self.env.pop("GITHUB_ACTIONS")
        result = self.run_retry(self.flaky(1))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("retrying in 10s", result.stderr)

    def test_sourced_retry_runs_a_shell_function(self):
        script = (
            f'source "{RETRY}"\n'
            f'n=0; f() {{ n=$((n + 1)); [ "$n" -ge 2 ]; }}\n'
            'retry f && echo "calls=$n"\n'
        )
        result = subprocess.run(["bash", "-e", "-c", script], capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("calls=2", result.stdout)

    def test_bad_usage_fails_without_running(self):
        for args in [(), ("--attempts", "0", "true"), ("--delay", "x", "true"), ("--bogus", "true")]:
            with self.subTest(args=args):
                self.assertEqual(self.run_retry(*args).returncode, 2)


if __name__ == "__main__":
    unittest.main()
