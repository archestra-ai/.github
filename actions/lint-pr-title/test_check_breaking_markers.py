import os
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check-breaking-markers.sh")


def run(title, body=""):
    env = {**os.environ, "PR_TITLE": title, "PR_BODY": body}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)


class CheckBreakingMarkersTests(unittest.TestCase):
    def test_rejects_a_breaking_marker_in_the_title(self):
        for title in ("feat!: drop the old API", "refactor(guardrails)!: treat every battery alike"):
            result = run(title)
            self.assertEqual(result.returncode, 1, title)
            self.assertIn("PR title", result.stdout)

    def test_rejects_a_breaking_change_line_in_the_description(self):
        for footer in ("BREAKING CHANGE: the old API is gone", "BREAKING-CHANGE: the old API is gone"):
            result = run("feat: drop the old API", f"## Why\n\nCleanup.\n\n{footer}\n")
            self.assertEqual(result.returncode, 1, footer)
            self.assertIn("PR description", result.stdout)

    def test_rejects_a_marker_in_the_middle_of_a_description_line(self):
        for body in ("starts with `BREAKING CHANGE:` or\n`BREAKING-CHANGE:`. A squash merge", "> not a BREAKING CHANGE: really"):
            result = run("feat: describe the markers", body)
            self.assertEqual(result.returncode, 1, body)

    def test_accepts_titles_and_descriptions_without_a_marker(self):
        cases = (
            ("feat(api): add a ! operator", ""),
            ("chore(main): release platform 1.6.0-rc.11", "### ⚠ BREAKING CHANGES\n\n* something"),
            ("fix: keep the footer", "A BREAKING CHANGE without the colon, and breaking change: in lower case."),
            ("deps: bump a crate", "<li><strong>BREAKING</strong>: renamed a type</li>"),
        )
        for title, body in cases:
            result = run(title, body)
            self.assertEqual(result.returncode, 0, (title, result.stdout))


if __name__ == "__main__":
    unittest.main()
