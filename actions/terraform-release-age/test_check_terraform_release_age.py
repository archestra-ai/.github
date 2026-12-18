import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

SPEC = importlib.util.spec_from_file_location(
    "check_terraform_release_age", Path(__file__).with_name("check-terraform-release-age.py")
)
policy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(policy)
NOW = datetime(2026, 12, 7, tzinfo=UTC)
GOOGLE = "registry.terraform.io/hashicorp/google"


def lockfile(*providers):
    return "".join(
        f'# comment\nprovider "{address}" {{\n  version     = "{version}"\n'
        f'  constraints = "~> 7.0"\n  hashes = [\n    "h1:abc=",\n  ]\n}}\n\n'
        for address, version in providers
    )


def terraform_registry(*versions, namespace="hashicorp", name="google"):
    return io.BytesIO(
        json.dumps(
            {
                "data": {"attributes": {"namespace": namespace, "name": name}},
                "included": [
                    {"type": "provider-versions", "attributes": {"version": v, "published-at": p}}
                    for v, p in versions
                ],
            }
        ).encode()
    )


class ReleaseAgeTests(unittest.TestCase):
    def setUp(self):
        policy.terraform_registry_versions.cache_clear()
        policy.opentofu_registry_versions.cache_clear()
        sleep = patch.object(policy, "sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def check(self, base, current, response):
        with patch.object(policy, "urlopen", return_value=response) as urlopen, redirect_stdout(io.StringIO()):
            return policy.check_versions(base, current, NOW), urlopen

    def test_transient_registry_errors_are_retried_then_fail(self):
        unavailable = HTTPError("https://registry.terraform.io", 502, "Bad Gateway", {}, None)
        response = terraform_registry(("7.46.2", "2026-10-23T19:49:04Z"))
        with patch.object(policy, "urlopen", side_effect=[TimeoutError("timed out"), response]) as fetch:
            self.assertEqual(policy.check_versions("", lockfile((GOOGLE, "7.46.2")), NOW), [])
        self.assertEqual(fetch.call_count, 2)
        policy.terraform_registry_versions.cache_clear()
        with patch.object(policy, "urlopen", side_effect=unavailable) as fetch, self.assertRaises(HTTPError):
            policy.check_versions("", lockfile((GOOGLE, "7.46.3")), NOW)
        self.assertEqual(fetch.call_count, len(policy.RETRY_DELAYS) + 1)

    def test_a_missing_provider_is_not_retried(self):
        missing = HTTPError("https://registry.terraform.io", 404, "Not Found", {}, None)
        with patch.object(policy, "urlopen", side_effect=missing) as fetch, self.assertRaises(HTTPError):
            policy.check_versions("", lockfile((GOOGLE, "7.46.2")), NOW)
        self.assertEqual(fetch.call_count, 1)
        self.sleep.assert_not_called()

    def test_new_version_younger_than_seven_days_fails(self):
        failures, _ = self.check(
            lockfile((GOOGLE, "7.46.2")),
            lockfile((GOOGLE, "7.47.0")),
            terraform_registry(("7.46.2", "2026-10-23T19:49:04Z"), ("7.47.0", "2026-12-05T18:00:00Z")),
        )
        self.assertEqual(len(failures), 1)
        self.assertIn(f"{GOOGLE} 7.47.0: published 2026-12-05", failures[0])

    def test_new_version_older_than_seven_days_passes(self):
        failures, _ = self.check(
            "",
            lockfile((GOOGLE, "7.46.2")),
            terraform_registry(("7.46.2", "2026-10-23T19:49:04Z")),
        )
        self.assertEqual(failures, [])

    def test_versions_already_in_the_base_are_not_looked_up(self):
        failures, urlopen = self.check(
            lockfile((GOOGLE, "7.47.0")), lockfile((GOOGLE, "7.47.0")), terraform_registry()
        )
        self.assertEqual(failures, [])
        urlopen.assert_not_called()

    def test_first_party_providers_are_not_looked_up(self):
        failures, urlopen = self.check(
            "", lockfile(("registry.terraform.io/archestra-ai/archestra", "3.19.0")), terraform_registry()
        )
        self.assertEqual(failures, [])
        urlopen.assert_not_called()

    def test_unsupported_registry_fails(self):
        failures, _ = self.check("", lockfile(("example.com/acme/thing", "1.0.0")), terraform_registry())
        self.assertIn("unsupported registry example.com", failures[0])

    def test_version_missing_from_registry_raises(self):
        with self.assertRaisesRegex(ValueError, "not listed"):
            self.check("", lockfile((GOOGLE, "9.9.9")), terraform_registry(("7.46.2", "2026-10-23T19:49:04Z")))

    def test_registry_answering_for_another_provider_raises(self):
        with self.assertRaisesRegex(ValueError, "Unexpected registry metadata"):
            self.check("", lockfile((GOOGLE, "7.46.2")), terraform_registry(name="aws"))

    def test_opentofu_registry(self):
        response = io.BytesIO(
            json.dumps(
                {
                    "addr": {"namespace": "hashicorp", "name": "google"},
                    "versions": [{"id": "v8.12.0", "published": "2026-12-03T19:21:13Z"}],
                }
            ).encode()
        )
        failures, _ = self.check("", lockfile(("registry.opentofu.org/hashicorp/google", "8.12.0")), response)
        self.assertIn("eligible 2026-12-10", failures[0])

    def test_security_exception_passes_until_it_expires(self):
        key = (GOOGLE, "7.47.0")
        response = lambda: terraform_registry(("7.47.0", "2026-12-05T18:00:00Z"))  # noqa: E731
        with patch.dict(policy.SECURITY_RELEASE_AGE_EXCEPTIONS, {key: datetime(2026, 12, 12, 18, tzinfo=UTC)}):
            failures, _ = self.check("", lockfile(key), response())
            self.assertEqual(failures, [])
        failures, _ = self.check("", lockfile(key), response())
        self.assertEqual(len(failures), 1)

    def test_lockfile_parsing(self):
        self.assertEqual(
            policy.locked_versions(lockfile((GOOGLE, "7.46.2"), ("registry.terraform.io/hashicorp/AWS", "5.100.0"))),
            {(GOOGLE, "7.46.2"), ("registry.terraform.io/hashicorp/aws", "5.100.0")},
        )
        with self.assertRaisesRegex(ValueError, "No version"):
            policy.locked_versions('provider "registry.terraform.io/hashicorp/google" {\n}\n')


class GitTests(unittest.TestCase):
    def test_tracked_lockfiles_skip_fixtures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in ("gcp/.terraform.lock.hcl", "testdata/x/.terraform.lock.hcl", "gcp/main.tf"):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text("")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            self.assertEqual(policy.tracked_lockfiles(root), ["gcp/.terraform.lock.hcl"])


if __name__ == "__main__":
    unittest.main()
