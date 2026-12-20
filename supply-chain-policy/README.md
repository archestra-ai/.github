# Supply-chain policy

[`supply-chain-policy.yml`](../.github/workflows/supply-chain-policy.yml) checks
that a repository delays new dependency releases, does not run dependency
install scripts, and does not pull unpinned or unverified code into CI and
container images. An organization ruleset ("Require workflows to pass before
merging") runs it on every pull request and merge queue entry, as with zizmor.

Each rule applies only to the ecosystems a repository uses. A **failure** blocks
the merge. A **warning** shows as an annotation and in the job summary and does
not block.

| Rule | Level |
| --- | --- |
| `.github/dependabot.yml` exists when the repository has GitHub Actions workflows or npm, pnpm, Bun, Cargo or Go dependencies | fail |
| Every workflow is onboarded to `.github/workflows/actions.lock` and every locked commit still verifies upstream (see [Workflow lockfile](#workflow-lockfile)) | fail |
| Every `uses:` in a composite action outside `.github/` (one other repositories call) is pinned to a full commit SHA (see [Workflow lockfile](#workflow-lockfile)) | fail |
| Every `updates` entry sets `cooldown.default-days` of 7 or more; any `semver-*-days` is 7 or more; `cooldown.include` is not used to narrow it | fail |
| An `updates` entry exists for `github-actions`, `npm`, `bun`, `cargo` and `gomod` when used | fail |
| An `updates` entry exists for Python (`uv` or `pip`), Docker, Compose, Terraform, Helm, dev containers and the like when used | warn |
| Lockfile, Go module and composite action directories are under an entry's `directory`/`directories` | warn |
| Every pnpm workspace sets `minimumReleaseAge` of 10080 or more and `ignoreScripts: true` in `pnpm-workspace.yaml` | fail |
| `packageManager` does not pin a pnpm older than 10.16.0, which ignores `minimumReleaseAge` | fail |
| Every Cargo workspace (and package outside one) commits `Cargo.lock` | fail |
| `cargo install` in workflows and composite actions uses `--locked` | fail |
| Every Terraform root (a directory of `.tf` files no other configuration calls as a local module, outside `examples/`) commits `.terraform.lock.hcl` | fail |
| `terraform init` and `tofu init` in workflows, composite actions and Dockerfiles use `-lockfile=readonly` and never `-upgrade` | fail |
| `hashicorp/setup-terraform` and `opentofu/setup-opentofu` set `terraform_version`/`tofu_version` to an exact version (they install the newest release otherwise) | fail |
| `cargo build`, `test`, `clippy`, `run`, `check` and the like use `--locked` (or `--frozen`) | warn |
| npm projects set `min-release-age=7` and `ignore-scripts=true` in `.npmrc`; Yarn sets `npmMinimalAgeGate: 7d`; Bun sets `install.minimumReleaseAge` | warn |
| uv projects set a relative `exclude-newer` of 7 days or more | warn |
| `minimumReleaseAgeExclude` lists exact versions (`name@1.2.3`), not bare names or patterns | warn |
| Newly locked crates.io versions in any `Cargo.lock` are at least 7 days old (see [Cargo release age](#cargo-release-age)) | fail |
| Newly locked provider versions in any `.terraform.lock.hcl` are at least 7 days old (see [Terraform release age](#terraform-release-age)) | fail |
| No floating `:latest`/`@latest` reference (images, `npx`, `go install` and the like) without an allow marker | fail* |
| Remote downloads (`curl`, `wget`, `helm plugin install`) are followed by a checksum or signature check, or carry an allow marker | fail* |
| No remote script piped into a shell or interpreter (`curl ... \| sh`, `bash <(curl ...)`) | fail* |
| Dockerfile `FROM` names a tag; an untagged image pulls `latest` | fail |
| Dockerfile `FROM` pins a digest (`image:tag@sha256:...`) | warn |
| Every image a Dockerfile pulls (`FROM`, `COPY --from`) verifies with its publisher's signature, or is listed as unsigned (see [Base image signatures](#base-image-signatures)) | fail |
| CI installs do not turn off the frozen lockfile (`pnpm install --no-frozen-lockfile`, `yarn install --no-immutable`) | fail |
| CI and Dockerfiles install npm projects with `npm ci`, and Dockerfiles run `pnpm install --frozen-lockfile` | warn |
| JavaScript projects with dependencies commit a lockfile | warn |
| Nothing CI runs publishes directly: GitHub releases, npm, crates.io, PyPI and the like, Docker Hub or public `ghcr.io/archestra-ai` names, a Docker Hub login (see [Release publishing](#release-publishing)) | fail |

\* Fails in what CI and image builds run: files under `.github/`, composite
actions, Dockerfiles, and shell scripts that any of those name by path (for
example `run: ./scripts/setup.sh`, or `COPY entrypoint.sh` next to the
Dockerfile). In other shell scripts, mostly developer tooling, it warns.

Paths under `node_modules`, `vendor`, `third_party`, `testdata`, `fixtures` and
`test-fixtures` directories are ignored.

### Why some rules only warn

- **Python, Docker, Terraform, Helm coverage.** These are mostly tooling,
  benchmarks and base images across the organization, and many repositories
  update them by hand on purpose. A missing entry is a staleness gap, not a way
  for a fresh release to slip in.
- **npm, Yarn and Bun age gates.** The organization standardizes on pnpm.
  npm's `min-release-age` exists only in recent npm 11 releases, and the npm
  bundled with older Node versions ignores it silently, so failing on it would
  promise a protection CI may not have.
- **uv `exclude-newer`.** Relative durations are recent; an older uv in CI
  rejects the setting and breaks the build.
- **Digest pins.** A tag can be moved to different content, but most base
  images across the organization are official images pinned by version tag.
  Dependabot's `docker` ecosystem keeps tag and digest current once added.
- **Lockfiles and `npm install`.** These mostly affect examples and one-off
  tools, and `minimumReleaseAge` still applies when pnpm resolves.
- **Broad `minimumReleaseAgeExclude` entries.** A frozen lockfile still pins
  the versions in use; the exemption matters when someone next resolves.
- **`--locked` outside `cargo install`.** `Cargo.lock` is required and already
  pins every version; `--locked` only turns a stale lockfile into an error.
  `cargo install` ignores the lockfile without it and resolves the newest
  matching versions, so that one fails.

## Allow markers

A `latest` reference or an unverified download is sometimes the point: a step
that moves a release channel's `latest` tag, or an API call that runs no code.
Mark the line, or one of the eight non-blank lines above it, with a reason:

```yaml
# supply-chain-policy: allow-latest stable release channel
IMAGE: ghcr.io/example/tool:latest
# supply-chain-policy: allow-unverified-download API response; runs no code
run: curl -fsSL https://api.example.com/v1/status -o status.json
```

Release publishing has its own marker, `supply-chain-policy: allow-publish`
(see [Release publishing](#release-publishing)).

These are not findings and need no marker: publishing a `latest` tag
(`docker push`, `docker build --tag ...:latest`, `imagetools create`), requests
that send data or read only a status (`-X POST`/`PUT`/`PATCH`/`DELETE`,
`--head`, `-o /dev/null`), and `localhost` URLs. A remote script piped into a
shell can only be marked: a checksum nearby cannot cover it.

A download counts as verified when one of these appears in the 12 lines from
it: `sha256sum -c`, `sha512sum -c`, `shasum -a 256 -c`, `cosign verify`,
`gpg --verify`, `minisign -Vm`, `gh attestation verify`, `slsa-verifier verify`,
or `openssl dgst` with `-verify` or a `test "$A" = "$B"` comparison.

## Release publishing

Public artifacts leave the organization through one of two reviewed paths: the
release-publisher (`release-publish.yml`) for registry artifacts, or a
repository's Release Please flow with its own release App for GitHub releases
and Actions. The infra skill `releasing-public-artifacts` describes both. This
rule fails a workflow, composite action or CI script that publishes any other
way:

- `gh release create`, `upload` or `edit`, and release actions
  (`softprops/action-gh-release`, `ncipollo/release-action`,
  `goreleaser/goreleaser-action`, `goreleaser release`; a GoReleaser run with
  `--snapshot`, `--skip=publish` or `build` only builds and passes)
- `npm`, `pnpm`, `bun` and `yarn npm` `publish`, `cargo publish`,
  `twine upload`, `uv publish`, `poetry publish`, `gem push`, `vsce`/`ovsx`
  `publish`, `up xpkg push` (a `--dry-run` passes)
- a push (`docker push`, `docker/build-push-action` with `push: true`,
  `imagetools create`, `helm push`, `crane`, `skopeo`, `oras`, `regctl`) whose
  destination is on Docker Hub (`docker.io/...`, or a bare `archestra/...`) or
  a `ghcr.io/archestra-ai/...` name outside the `ci/` staging prefix
- `docker/login-action` to Docker Hub: only release-publisher holds Docker Hub
  push credentials. Other registries, `dhi.io` included, pass.

A GitHub release step whose token is an App token minted in the same job
(`GH_TOKEN: ${{ steps.<id>.outputs.token }}`, the repository's release App)
passes: only the release workflow on a release branch can mint that token.
Prefer it to `GITHUB_TOKEN`.

Any other step that is one of the reviewed paths carries an allow marker with the
reason, on the line, one of the eight non-blank lines above it, or anywhere in
the step:

```yaml
# supply-chain-policy: allow-publish Release Please flow; publishes the draft the release App tagged
- run: gh release edit "$TAG" --draft=false
```

The second-approval ruleset on CI and release paths reviews the marker with
the step. Developer scripts that CI does not run are not checked.

## Base image signatures

A digest pin stops a tag from moving, but not a new, malicious digest: with a
stolen publisher token, an attacker pushes a backdoored image and Dependabot
opens a pull request bumping our pin to it. The publisher's signature is what
tells the two apart: only the publisher's own build can sign as it.

[`verify_base_images.py`](verify_base_images.py) checks every image a
Dockerfile pulls (`FROM` and `COPY --from`) against
[`base-images.toml`](base-images.toml):

- **Signed** entries say how the publisher signs, and whose signature counts:
  a GitHub artifact attestation (`gh attestation verify`), a cosign
  signature, keyless or by a pinned public key (`cosign verify`, as Docker
  signs its Hardened Images), or a Notary Project signature from a pinned
  root certificate (`notation verify`, as Microsoft signs MCR images). Keys
  and roots live in [`trust/`](trust). The image must verify, or the check
  fails.
- **Registries that need a login:** `dhi.io` serves Docker Hardened Images
  only to a signed-in Docker account. The check signs in with the
  `DOCKERHUB_DHI_TOKEN` organization secret in the repositories that have
  access to it; give a repository access before it builds on `dhi.io`.
- **Unsigned** entries are the ignore list: publishers that sign nothing we
  can verify, each with its reason. Docker Official Images (`node`, `python`,
  `golang`, `rust`, `debian`, ...) are here: they ship provenance, but
  unsigned.
- Any image missing from the list **fails**, so each new source is a
  deliberate choice.

In pull requests and the merge queue, only references that are new since the
base commit are checked: a pull request verifies the images it introduces or
bumps. An image named by an `ARG` without a default is known only at build
time and warns.

To fix a finding:

- **Not in the list:** add its repository here, as `[[signed]]` with how to
  verify it, or `[[unsigned]]` with a reason. Prefer `[[signed]]`; check the
  publisher's docs, or run `cosign tree <image>` and look for an attestation
  with `gh attestation verify oci://<image> --owner <org>`.
- **Failed to verify:** first check the image really comes from its
  publisher. If the publisher stopped signing or changed its identity, update
  the entry.
- **One-off exception:** mark the line, or the `ARG` that names the image,
  with a reason. Unlike the other markers, this one must be on the line or in
  the comment block directly above it, so it allows exactly one image:

```dockerfile
# supply-chain-policy: allow-unverified-image vendor image, unsigned upstream (T-1234)
FROM registry.example.com/vendor/tool:1.2.3@sha256:...
```

Changes to `base-images.toml` reach repositories only when the organization
ruleset's pin moves to a new release of this repository, in a reviewed pull
request in `archestra-ai/infra`.

To check every reference in a repository, not only new ones:

```sh
python3 supply-chain-policy/verify_base_images.py /path/to/repository
```

## Cargo release age

Cargo has no stable release-age setting. The workflow compares every tracked
`Cargo.lock` with the pull request's or merge group's base commit and looks up
each newly locked crates.io version; one younger than seven days fails. A new
`Cargo.lock` is checked in full. It uses
[`actions/cargo-release-age`](../actions/cargo-release-age), whose README lists
the exact security releases exempted. Rerun the check once a blocked version
is seven days old.

A repository that wants this before building Rust in its own CI (say, on a
self-hosted runner) can still run that action as the first step of the build
job.

## Terraform release age

Terraform has no release-age setting, and Dependabot's `cooldown` covers only
the pull requests Dependabot opens: `terraform init -upgrade` on a laptop picks
up a provider released an hour ago, and the lock file it writes looks like any
other. In December 2026 attackers took HashiCorp's release-signing keys and
Terraform Registry token from its CI, so a backdoored provider could have been
signed and published as the real one. Seven days is the window in which such a
release is usually found and pulled.

The workflow compares every tracked `.terraform.lock.hcl` with the pull
request's or merge group's base commit and looks up when each newly locked
provider version was published, on the Terraform Registry or the OpenTofu
Registry; one younger than seven days fails. A new lock file is checked in
full. Providers from another registry fail closed. Our own providers
(`archestra-ai/*`) are exempt: we publish and sign them ourselves. It uses
[`actions/terraform-release-age`](../actions/terraform-release-age), whose
README lists how to exempt an urgent security release. Rerun the check once a
blocked version is seven days old.

The other Terraform rules keep that lock file authoritative: every root commits
one, CI runs `init -lockfile=readonly` so it installs exactly the locked
versions and hashes, and the Terraform binary itself is pinned to an exact
version.

## Workflow lockfile

`gh actions-lock --verify` checks that every workflow under
`.github/workflows/` is in `.github/workflows/actions.lock` and that each locked
commit still belongs to the tag or branch it was locked from. The
organization's **Require lockfile** Actions policy blocks a run of any workflow
that is not in the lockfile, so this check catches it in the pull request
instead. Reusable workflow calls (`jobs.<id>.uses`) are not locked: keep them
pinned to a full commit SHA.

To onboard a repository or fix a failure, from its root:

```sh
gh extension install github/gh-actions-lock
gh actions-lock --migrate-local-actions
```

Commit `.github/workflows/actions.lock` together with the workflow changes.
`--migrate-local-actions` rewrites same-repository `./` actions to `$/`, which
the lockfile can cover. The extension also replaces SHA pins in workflows with
the tag they point to; the commit moves to the lockfile, which satisfies the
organization's SHA-pinning policy and zizmor 1.32 or newer. It does the same
inside this repository's own composite actions (`$/` actions its workflows
call), because its lockfile covers them there. For an action under
`.github/actions/`, which only the repository itself calls, keep the tag. For
one other repositories call (outside `.github/`, such as this repository's
`actions/`), keep the SHA and commit only the rest: those callers get no lock
on it. The policy check fails a non-SHA `uses:` in such an action. Dependabot updates the
lockfile when it bumps an action in an onboarded workflow.

Reusable workflows (`on: workflow_call`) use tag refs like any other workflow,
so this repository's lockfile covers them at every commit a caller pins. A
caller must pin a release of this repository that has the lockfile (v1.32.1 or
later), or the organization's **Require lockfile** policy blocks the call.
Composite actions (`action.yml`) keep full commit SHA pins: a lockfile cannot
lock a composite action's own `uses:`.

A failure that names `unreachable-pin` or a moved tag means upstream history
changed. Read the
[troubleshooting guide](https://github.com/github/gh-actions-lock/blob/main/docs/troubleshooting.md)
before you accept the new commit.

## Cooldowns do not delay security fixes

Dependabot's `cooldown` applies only to version updates: "The `cooldown` option
is only available for *version* updates, not *security* updates"
([options reference](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference#cooldown-)).
Security update pull requests open as soon as an advisory is published.

pnpm's `minimumReleaseAge` does apply to every install, including a security
fix. When a fix cannot wait seven days, add the exact version to
`minimumReleaseAgeExclude` with a comment naming the advisory and the date to
remove it.

## Starter configuration

### `.github/dependabot.yml`

Keep the entries for the ecosystems the repository uses. `directories` accepts
globs.

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directories:
      - /
      - /.github/actions/*
    schedule:
      interval: weekly
    groups:
      github-actions-dependencies:
        patterns:
          - "*"
    labels:
      - dependencies
    commit-message:
      prefix: deps
    cooldown:
      default-days: 7

  - package-ecosystem: npm # pnpm and Yarn too; Bun uses `bun`
    directory: /
    schedule:
      interval: weekly
    groups:
      npm-dependencies:
        patterns:
          - "*"
        update-types:
          - minor
          - patch
    labels:
      - dependencies
    commit-message:
      prefix: deps
    cooldown:
      default-days: 7

  - package-ecosystem: cargo # or gomod, uv, docker, terraform, ...
    directory: /
    schedule:
      interval: weekly
    labels:
      - dependencies
    commit-message:
      prefix: deps
    cooldown:
      default-days: 7
```

### `pnpm-workspace.yaml`

A single-package repository needs the file too; it needs no `packages` list.

```yaml
# Do not run dependency lifecycle scripts. Run `pnpm rebuild <package>` after
# review when a package needs its build step.
ignoreScripts: true

# Install only versions published at least seven days ago (minutes).
minimumReleaseAge: 10080
# minimumReleaseAgeExclude:
#   # <advisory>: urgent fix published <date>; remove after <date + 7 days>.
#   - package@1.2.3
```

`ignoreScripts` also skips the project's own `preinstall`, `postinstall` and
`prepare` scripts. Run them explicitly where they are needed, for example
`pnpm run postinstall` after `pnpm install` in CI.

## New repositories

Start every new repository with the starter `dependabot.yml` above (keep the
`github-actions` entry even before the first workflow lands) and, for
JavaScript, the `pnpm-workspace.yaml` settings. Run `gh actions-lock` in the
pull request that adds the first workflow. The check then passes from the
first pull request.

## Running locally

Needs Python 3.11 or newer and [mikefarah yq](https://github.com/mikefarah/yq)
v4 on `PATH` (preinstalled on GitHub-hosted Ubuntu runners). From a checkout of
this repository:

```sh
python3 supply-chain-policy/check_supply_chain_policy.py /path/to/repository
python3 tests/run_python_tests.py supply-chain-policy
```

`--json` prints the findings as JSON. The exit status is 1 when any rule fails.
Only files tracked by Git are checked when the path is the root of a Git
checkout. The Cargo and Terraform release-age steps run separately; from the repository under
check, with its base branch fetched:

```sh
python3 /path/to/.github/actions/cargo-release-age/check-cargo-release-age.py \
  --base-ref origin/main --all-lockfiles
python3 /path/to/.github/actions/terraform-release-age/check-terraform-release-age.py \
  --base-ref origin/main --all-lockfiles
```
