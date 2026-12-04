#!/usr/bin/env python3
"""Pick where a job's BuildKit caches live, and say why.

Artifact Registry when the job runs on one of our GCE runners in a US zone
(transfers between the runner and a `us` multi-region repository are not
charged) and can mint an OIDC token; the GHCR fallback everywhere else, since
a GitHub-hosted or other self-hosted runner pulling from Artifact Registry
pays internet egress instead of saving it.

Reads the decision inputs from the environment and prints `key=value` lines
for $GITHUB_OUTPUT. The metadata lookup is injectable for tests.
"""

from __future__ import annotations

import os
import re
import sys
import urllib.request

METADATA = "http://metadata.google.internal/computeMetadata/v1/"
REF = re.compile(r"^[a-z0-9][a-z0-9.-]*(:[0-9]+)?(/[a-z0-9][a-z0-9._-]*)+$")


def metadata(path: str) -> str | None:
    request = urllib.request.Request(METADATA + path, headers={"Metadata-Flavor": "Google"})
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            return response.read().decode().strip()
    except OSError:
        return None


def select(env: dict[str, str], lookup=metadata) -> dict[str, str]:
    registry = env.get("INPUT_REGISTRY", "").strip().rstrip("/")
    fallback = env.get("INPUT_FALLBACK", "").strip().rstrip("/")
    project = env.get("INPUT_PROJECT", "").strip()
    for name, value in (("registry", registry), ("fallback", fallback)):
        if not REF.fullmatch(value):
            raise ValueError(f"{name} must be a registry host and repository path, got {value!r}")

    def ghcr(reason: str) -> dict[str, str]:
        return {"backend": "fallback", "prefix": fallback, "reason": reason}

    if env.get("INPUT_ENABLED", "true") != "true":
        return ghcr("disabled by the caller")
    if env.get("RUNNER_ENVIRONMENT") != "self-hosted":
        return ghcr("not a self-hosted runner")
    found = lookup("project/project-id")
    if found is None:
        return ghcr("not a Google Compute Engine VM")
    if project and found != project:
        return ghcr(f"a VM in project {found}, not {project}")
    zone = (lookup("instance/zone") or "").rsplit("/", 1)[-1]
    if not zone.startswith("us-"):
        return ghcr(f"zone {zone or 'unknown'} is outside the US multi-region")
    if not env.get("ACTIONS_ID_TOKEN_REQUEST_URL"):
        return ghcr("the job has no id-token: write permission")
    return {"backend": "artifact-registry", "prefix": registry, "reason": f"GCE runner in {zone}"}


def main() -> int:
    try:
        result = select(dict(os.environ))
    except ValueError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    for key, value in result.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
