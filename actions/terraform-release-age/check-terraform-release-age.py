#!/usr/bin/env python3
"""Reject newly locked Terraform/OpenTofu provider versions published less than seven days ago.

Requires Python 3.11+. Versions already in the base lock file are grandfathered.
This is a CI/manual check of .terraform.lock.hcl files, not a Terraform resolver.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from functools import cache
from http.client import HTTPException
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

# Waits before each further request after a transient failure (a connection
# refused or reset, a timeout, a 429 or a 5xx), so one blip does not fail the
# check. Any other answer fails at once, and so does the last failure.
RETRY_DELAYS = (3, 10)

LOCKFILE_NAME = ".terraform.lock.hcl"
MIN_AGE = timedelta(days=7)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True, help="Trusted base commit to compare against")
    parser.add_argument(
        "--lockfile", action="append", default=[], help="Repository-relative .terraform.lock.hcl path"
    )
    parser.add_argument(
        "--all-lockfiles",
        action="store_true",
        help=(
            f"Check every tracked {LOCKFILE_NAME} outside vendored and fixture directories. "
            "A lock file the base lacks is new: every provider version in it is checked."
        ),
    )
    args = parser.parse_args()
    if not args.lockfile and not args.all_lockfiles:
        parser.error("pass --lockfile at least once, or --all-lockfiles")
    try:
        root = Path(
            subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()
        )
        lockfiles = args.lockfile
        if args.all_lockfiles:
            # The base must exist even when no lock file is found in it.
            subprocess.run(
                ["git", "cat-file", "-e", f"{args.base_ref}^{{commit}}"],
                cwd=root,
                check=True,
                capture_output=True,
            )
            lockfiles = sorted(set(lockfiles) | set(tracked_lockfiles(root)))
            if not lockfiles:
                print(f"No tracked {LOCKFILE_NAME}; nothing to check.")
                return 0
        now = datetime.now(UTC)
        failures = []
        for lockfile in lockfiles:
            if args.all_lockfiles and not exists_at(root, args.base_ref, lockfile):
                base = ""
            else:
                base = subprocess.check_output(
                    ["git", "show", f"{args.base_ref}:{lockfile}"], cwd=root, text=True
                )
            current = (root / lockfile).read_text()
            failures.extend(f"{lockfile}: {failure}" for failure in check_versions(base, current, now))
        if failures:
            print("\n".join(failures), file=sys.stderr)
            return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"Cannot verify Terraform provider release ages: {error}", file=sys.stderr)
        return 1
    print(
        "Terraform provider release age check passed "
        "(new provider versions must be at least 7 days old)."
    )
    return 0


def check_versions(base: str, current: str, now: datetime) -> list[str]:
    failures = []
    for address, version in sorted(locked_versions(current) - locked_versions(base)):
        host, namespace, _ = address.split("/")
        if namespace in FIRST_PARTY_NAMESPACES:
            print(f"{address} {version}: first-party provider; release age not checked")
            continue
        if host not in REGISTRIES:
            failures.append(f"{address} {version}: cannot verify unsupported registry {host}")
            continue
        published = publication_time(address, version)
        eligible = published + MIN_AGE
        if now < eligible:
            exception_until = SECURITY_RELEASE_AGE_EXCEPTIONS.get((address, version))
            if exception_until is not None and published <= now < exception_until:
                print(
                    f"{address} {version}: approved security release-age exception "
                    f"until {exception_until.isoformat()}"
                )
                continue
            failures.append(
                f"{address} {version}: published {published.isoformat()}; "
                f"eligible {eligible.isoformat()}"
            )
    return failures


def locked_versions(lockfile: str) -> set[tuple[str, str]]:
    """(address, version) for every provider block in a .terraform.lock.hcl."""
    versions = set()
    for match in PROVIDER_BLOCK.finditer(lockfile):
        address = match.group("address").lower()
        if address.count("/") != 2:
            raise ValueError(f"Unexpected provider address {address!r}")
        version = VERSION_ATTRIBUTE.search(match.group("body"))
        if version is None:
            raise ValueError(f"No version for provider {address}")
        versions.add((address, version.group(1)))
    return versions


PROVIDER_BLOCK = re.compile(
    r'^provider\s+"(?P<address>[^"]+)"\s*\{(?P<body>.*?)^\}', re.MULTILINE | re.DOTALL
)
VERSION_ATTRIBUTE = re.compile(r'^\s*version\s*=\s*"([^"]+)"', re.MULTILINE)


def publication_time(address: str, version: str) -> datetime:
    host, namespace, kind = address.split("/")
    published = REGISTRIES[host](namespace, kind).get(version)
    if published is None:
        raise ValueError(f"{address} {version} is not listed by {host}")
    if published.utcoffset() is None:
        raise ValueError(f"Missing publication timezone for {address} {version}")
    return published


@cache
def terraform_registry_versions(namespace: str, kind: str) -> dict[str, datetime]:
    document = fetch_json(
        f"https://registry.terraform.io/v2/providers/{quote(namespace, safe='')}/"
        f"{quote(kind, safe='')}?include=provider-versions"
    )
    attributes = document["data"]["attributes"]
    if (attributes["namespace"].lower(), attributes["name"].lower()) != (namespace, kind):
        raise ValueError(f"Unexpected registry metadata for {namespace}/{kind}")
    return {
        item["attributes"]["version"]: datetime.fromisoformat(item["attributes"]["published-at"])
        for item in document.get("included", [])
        if item.get("type") == "provider-versions"
    }


@cache
def opentofu_registry_versions(namespace: str, kind: str) -> dict[str, datetime]:
    document = fetch_json(
        f"https://api.opentofu.org/registry/docs/providers/{quote(namespace, safe='')}/"
        f"{quote(kind, safe='')}/index.json"
    )
    if document["addr"]["namespace"].lower() != namespace or document["addr"]["name"].lower() != kind:
        raise ValueError(f"Unexpected registry metadata for {namespace}/{kind}")
    return {
        item["id"].removeprefix("v"): datetime.fromisoformat(item["published"])
        for item in document["versions"]
    }


def fetch_json(url: str) -> dict:
    request = Request(
        url,
        headers={
            "User-Agent": "terraform-release-age-check (https://github.com/archestra-ai)",
            "Accept": "application/json",
        },
    )
    for delay in (*RETRY_DELAYS, None):
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except (OSError, HTTPException) as error:
            permanent = isinstance(error, HTTPError) and error.code != 429 and error.code < 500
            if delay is None or permanent:
                raise
            print(f"::warning::{request.full_url}: {error}; retrying in {delay}s", file=sys.stderr)
            sleep(delay)
    raise AssertionError("unreachable")


def tracked_lockfiles(root: Path) -> list[str]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return [
        path
        for path in output.decode().split("\0")
        if path.split("/")[-1] == LOCKFILE_NAME
        and not IGNORED_DIRECTORIES.intersection(path.split("/")[:-1])
    ]


def exists_at(root: Path, ref: str, path: str) -> bool:
    result = subprocess.run(["git", "cat-file", "-e", f"{ref}:{path}"], cwd=root, capture_output=True)
    return result.returncode == 0


REGISTRIES = {
    "registry.terraform.io": terraform_registry_versions,
    "registry.opentofu.org": opentofu_registry_versions,
}
# Providers this organization publishes and signs itself. A new release of our
# own provider is adopted the day it ships.
FIRST_PARTY_NAMESPACES = {"archestra-ai"}
# Vendored code and test fixtures, as in the supply-chain policy checker.
IGNORED_DIRECTORIES = {
    "node_modules",
    "vendor",
    "third_party",
    "third-party",
    "testdata",
    "fixtures",
    "test-fixtures",
    "__fixtures__",
}

# Temporary exceptions for exact provider releases needed for security updates.
# Each entry pins a provider address and version until the release is seven
# days old, for example:
#   ("registry.terraform.io/hashicorp/google", "7.47.1"):
#       datetime.fromisoformat("2026-12-20T00:00:00+00:00"),
SECURITY_RELEASE_AGE_EXCEPTIONS: dict[tuple[str, str], datetime] = {}


if __name__ == "__main__":
    raise SystemExit(main())
