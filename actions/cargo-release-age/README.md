# Cargo Release Age

Reject new crates.io versions younger than seven days, including transitive dependencies.
The action compares the checked-out lockfiles with a trusted base commit. It fetches
that commit from the consumer's `origin`, then runs the bundled Python checker.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    persist-credentials: false
- uses: archestra-ai/.github/actions/cargo-release-age@<full-reviewed-commit-sha>
  with:
    base-sha: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
    lockfiles: |
      ai-labs/Cargo.lock
```

Pin the action to a reviewed full commit SHA. Consumers own their workflow triggers,
base commit selection, and required-check dependencies. For `push`, use
`github.event.before`. An absent or invalid base SHA fails the check.

The consumer must be checked out at the workspace root. The runner needs Bash,
Git, Python 3.11 or newer, and network access to `origin` and crates.io. Private
repositories must configure authentication for fetching their base commit.
No Cargo toolchain or Python packages are required.

Registry failures, missing publication metadata, unsupported registries, and missing
base lockfiles fail closed. Existing base versions are grandfathered; local and git
dependencies are outside the registry-age check. Rerun CI once a blocked version
reaches seven days old. The action has no age-policy bypass input.

### Temporary security exceptions

The trusted checker permits only these exact crates.io security artifacts before
they reach seven days old. The lockfile checksum must match the bundled policy,
and registry publication metadata must remain available. Each exception expires
automatically at the timestamp below, and ordinary age checks then apply.
Remove expired entries from the checker and this table during policy maintenance.

| Crate | Version | RustSec advisory | Exception expires (UTC) |
| --- | --- | --- | --- |
| `url` | `2.5.9` | [RUSTSEC-2026-0592](https://rustsec.org/advisories/RUSTSEC-2026-0592.html) | 2026-11-27 23:03:07.148548 |
| `form_urlencoded` | `1.2.3` | Required dependency of `url 2.5.9` | 2026-11-27 23:02:49.484853 |
| `serde_json` | `1.0.157` | [RUSTSEC-2026-0649](https://rustsec.org/advisories/RUSTSEC-2026-0649.html), [RUSTSEC-2026-0650](https://rustsec.org/advisories/RUSTSEC-2026-0650.html), [RUSTSEC-2026-0659](https://rustsec.org/advisories/RUSTSEC-2026-0659.html) | 2026-12-14 03:08:15.108030 |
| `nitpicker-agent` | `0.8.0` | First-party: published by an Archestra engineer for archestra-ai/archestra#12467 | 2026-12-24 14:31:16.915965 |

Exceptions apply only to the listed versions, registry, and checksums.
Vulnerability checks still apply.
Adding an exception requires a reviewed change to this repository and a new
commit pin in the consumer; there is no consumer-controlled exception input.

Stable Cargo installs are not intercepted. Cargo's native
[minimum publish age](https://doc.rust-lang.org/cargo/reference/unstable.html#min-publish-age)
is currently nightly-only. This action keeps consumers on their existing toolchain.

## Local Use

Check out this repository at the same commit pinned in the consuming workflow.
From the consumer repository, run:

```sh
python3 /path/to/org-github/actions/cargo-release-age/check-cargo-release-age.py \
  --base-ref origin/main --lockfile ai-labs/Cargo.lock
```

Fetch the target branch first. Repeat `--lockfile` for each lockfile, or pass
`--all-lockfiles` to check every tracked `Cargo.lock` outside vendored and
fixture directories. With `--all-lockfiles`, a lockfile the base lacks is new
and every registry version in it is checked; the organization's supply-chain
policy workflow runs it this way. Run the policy
tests from this repository with:

```sh
python3 tests/run_python_tests.py actions/cargo-release-age
```
