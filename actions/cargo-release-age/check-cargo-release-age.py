#!/usr/bin/env python3
"""Reject newly locked registry crates published less than seven days ago.

Requires Python 3.11+. Existing base-lockfile versions are grandfathered.
This is a CI/manual check, not a Cargo resolver or a check of git dependencies.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tomllib
from datetime import UTC, datetime, timedelta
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-ref", required=True, help="Trusted base commit to compare against"
    )
    parser.add_argument(
        "--lockfile",
        action="append",
        default=[],
        help="Repository-relative Cargo.lock path",
    )
    parser.add_argument(
        "--all-lockfiles",
        action="store_true",
        help=(
            "Check every tracked Cargo.lock outside vendored and fixture directories. "
            "A lockfile the base lacks is new: every registry version in it is checked."
        ),
    )
    args = parser.parse_args()
    if not args.lockfile and not args.all_lockfiles:
        parser.error("pass --lockfile at least once, or --all-lockfiles")
    try:
        root = Path(
            subprocess.check_output(
                ["git", "rev-parse", "--show-toplevel"], text=True
            ).strip()
        )
        lockfiles = args.lockfile
        if args.all_lockfiles:
            # The base must exist even when no lockfile is found in it.
            subprocess.run(
                ["git", "cat-file", "-e", f"{args.base_ref}^{{commit}}"],
                cwd=root,
                check=True,
                capture_output=True,
            )
            lockfiles = sorted(set(lockfiles) | set(tracked_lockfiles(root)))
            if not lockfiles:
                print("No tracked Cargo.lock; nothing to check.")
                return 0
        now = datetime.now(UTC)
        failures = []
        for lockfile in lockfiles:
            if args.all_lockfiles and not exists_at(root, args.base_ref, lockfile):
                base = EMPTY_LOCKFILE
            else:
                base = subprocess.check_output(
                    ["git", "show", f"{args.base_ref}:{lockfile}"], cwd=root, text=True
                )
            current = (root / lockfile).read_text()
            failures.extend(
                f"{lockfile}: {failure}"
                for failure in check_versions(base, current, now)
            )
        if failures:
            print("\n".join(failures), file=sys.stderr)
            return 1
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.CalledProcessError,
    ) as error:
        print(f"Cannot verify Cargo release ages: {error}", file=sys.stderr)
        return 1
    print(
        "Cargo release age check passed (new registry versions must be at least 7 days old)."
    )
    return 0


def check_versions(base: str, current: str, now: datetime) -> list[str]:
    failures = []
    checksums = {
        (package["name"], package["version"], package.get("source")): package.get(
            "checksum"
        )
        for package in tomllib.loads(current)["package"]
    }
    for name, version, source in sorted(
        registry_versions(current) - registry_versions(base)
    ):
        if source != CRATES_IO:
            failures.append(
                f"{name}@{version}: cannot verify unsupported registry {source}"
            )
            continue
        published = publication_time(name, version)
        eligible = published + timedelta(days=7)
        if now < eligible:
            exception_until = SECURITY_RELEASE_AGE_EXCEPTIONS.get(
                (name, version, checksums[(name, version, source)])
            )
            if exception_until is not None and published <= now < exception_until:
                print(
                    f"{name}@{version}: approved security release-age exception "
                    f"until {exception_until.isoformat()} (exact crates.io checksum)"
                )
                continue
            failures.append(
                f"{name}@{version}: published {published.isoformat()}; eligible {eligible.isoformat()}"
            )
    return failures


def tracked_lockfiles(root: Path) -> list[str]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return [
        path
        for path in output.decode().split("\0")
        if path.split("/")[-1] == "Cargo.lock"
        and not IGNORED_DIRECTORIES.intersection(path.split("/")[:-1])
    ]


def exists_at(root: Path, ref: str, path: str) -> bool:
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{ref}:{path}"], cwd=root, capture_output=True
    )
    return result.returncode == 0


def registry_versions(lockfile: str) -> set[tuple[str, str, str]]:
    # Cargo records every resolved version, including transitive dependencies.
    return {
        (package["name"], package["version"], package["source"])
        for package in tomllib.loads(lockfile)["package"]
        if package.get("source", "").startswith(("registry+", "sparse+"))
    }


def publication_time(name: str, version: str) -> datetime:
    request = Request(
        f"https://crates.io/api/v1/crates/{quote(name, safe='')}/{quote(version, safe='')}",
        headers={
            "User-Agent": "cargo-release-age-check (https://github.com/archestra-ai)",
            "Accept": "application/json",
        },
    )
    metadata = fetch_json(request)["version"]
    if metadata["num"] != version or metadata["crate"] != name:
        raise ValueError(f"Unexpected registry metadata for {name}@{version}")
    published = datetime.fromisoformat(metadata["created_at"])
    if published.utcoffset() is None:
        raise ValueError(f"Missing publication timezone for {name}@{version}")
    return published


def fetch_json(request: Request) -> dict:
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


CRATES_IO = "registry+https://github.com/rust-lang/crates.io-index"
EMPTY_LOCKFILE = "version = 4\npackage = []\n"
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

# Temporary exceptions for exact crates.io artifacts needed for security updates.
# Each entry pins a crate, version, and checksum until the release is seven days old.
SECURITY_RELEASE_AGE_EXCEPTIONS = {
    # First release that fixes RUSTSEC-2026-0649, -0650, and -0659 together.
    (
        "serde_json",
        "1.0.157",
        "debc07d7854b58dfc9e9b75c1ed833dbc8fa7e5a1458fc0c7e33d217567eb9cc",
    ): datetime.fromisoformat("2026-12-14T03:08:15.108030+00:00"),
    # First patched release for RUSTSEC-2026-0592.
    (
        "url",
        "2.5.9",
        "f00cd2407bb42c0ef17be88d4cf020f5cceffd121665bac9b8b9493a369b3b1a",
    ): datetime.fromisoformat("2026-11-27T23:03:07.148548+00:00"),
    # Required dependency of url 2.5.9.
    (
        "form_urlencoded",
        "1.2.3",
        "afa489199eaffb1211795df1c6236ce1ad0d41a6fa45250add73e3b02420f06e",
    ): datetime.fromisoformat("2026-11-27T23:02:49.484853+00:00"),
    # Published by an Archestra engineer; adds the prompt-cache breakpoints the
    # Dreamer's local runner needs (archestra-ai/archestra#12467).
    (
        "nitpicker-agent",
        "0.8.0",
        "b591fc04e1b1990a1e6c8c617a7e504030ce571e85ceee9ef65e1d23be695d1d",
    ): datetime.fromisoformat("2026-12-24T14:31:16.915965+00:00"),
}


if __name__ == "__main__":
    raise SystemExit(main())
