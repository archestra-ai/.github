import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("select_backend", Path(__file__).with_name("select_backend.py"))
select_backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(select_backend)

REGISTRY = "us-docker.pkg.dev/example-project/ci-build-cache"
FALLBACK = "ghcr.io/example/ci"
BASE = {
    "INPUT_REGISTRY": REGISTRY,
    "INPUT_FALLBACK": FALLBACK,
    "INPUT_PROJECT": "example-project",
    "RUNNER_ENVIRONMENT": "self-hosted",
    "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.example/request",
}


def gce(project="example-project", zone="projects/1/zones/us-central1-f"):
    return lambda path: {"project/project-id": project, "instance/zone": zone}.get(path)


def nowhere(path):
    return None


class SelectBackend(unittest.TestCase):
    def test_gce_runner_in_us_uses_artifact_registry(self):
        result = select_backend.select(BASE, gce())
        self.assertEqual(result["backend"], "artifact-registry")
        self.assertEqual(result["prefix"], REGISTRY)
        self.assertIn("us-central1-f", result["reason"])

    def test_falls_back(self):
        cases = {
            "github hosted": ({**BASE, "RUNNER_ENVIRONMENT": "github-hosted"}, gce()),
            "disabled": ({**BASE, "INPUT_ENABLED": "false"}, gce()),
            "self-hosted outside GCE": (BASE, nowhere),
            "another project": (BASE, gce(project="someone-else")),
            "outside the US": (BASE, gce(zone="projects/1/zones/europe-west1-b")),
            "unknown zone": (BASE, lambda p: "example-project" if p == "project/project-id" else None),
            "no id-token permission": ({k: v for k, v in BASE.items() if k != "ACTIONS_ID_TOKEN_REQUEST_URL"}, gce()),
        }
        for name, (env, lookup) in cases.items():
            with self.subTest(name):
                result = select_backend.select(env, lookup)
                self.assertEqual(result["backend"], "fallback")
                self.assertEqual(result["prefix"], FALLBACK)

    def test_any_project_when_none_is_pinned(self):
        result = select_backend.select({**BASE, "INPUT_PROJECT": ""}, gce(project="other"))
        self.assertEqual(result["backend"], "artifact-registry")

    def test_trailing_slash_is_dropped(self):
        result = select_backend.select({**BASE, "INPUT_REGISTRY": REGISTRY + "/"}, gce())
        self.assertEqual(result["prefix"], REGISTRY)

    def test_rejects_malformed_prefixes(self):
        for name, value in (("registry", ""), ("registry", "us-docker.pkg.dev"), ("fallback", "ghcr.io/x y"),
                            ("fallback", "ghcr.io/x\nINJECTED=1"), ("registry", "https://us-docker.pkg.dev/p/r")):
            with self.subTest(name=name, value=value):
                with self.assertRaises(ValueError):
                    select_backend.select({**BASE, f"INPUT_{name.upper()}": value}, gce())


if __name__ == "__main__":
    unittest.main()
