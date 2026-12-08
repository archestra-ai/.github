# Dependabot Pin Merger

Merges Dependabot pull requests that only move pins of this repository's
workflows and actions to a published release. Core reviewed that code when it
merged here, so a second review of the pin adds nothing. Any other change,
third-party actions included, still waits for a reviewer.

## How it runs

- [`dependabot-pin-merger.yml`](../../workflows/dependabot-pin-merger.yml)
  runs every 15 minutes (and on dispatch, with a dry-run option) from `main`.
- It signs in as the **Archestra Dependabot Pin Merger** GitHub App (ID
  `6114760`), whose ID and key live only in this repository's
  `dependabot-pin-merger` environment. Only `main` can deploy to it, with no
  admin bypass (archestra-ai/infra, `github/org/environments.tf`).
- The App is installed only on archestra, OpenAPPA,
  terraform-provider-archestra, release-publisher, logs-analyser and website.
  It has contents, pull requests, workflows and merge queues write, and checks
  and statuses read. The workflow scopes its token to the same list: to cover
  a new repository, add it to both.
- Its bypass of "CI and release paths need a second approval" (and OpenAPPA's
  ruleset of the same name) is set in archestra-ai/infra,
  `github/org/required_reviewers.tf`. Nothing else holds its key.

## Merge queues

GitHub's merge queue does not honor the App's pull-request bypass of a review
rule: enqueueing a pull request that needs an approval fails with "Waiting on
required approvals". So in a repository whose default branch requires the
merge queue (archestra), a pin bump still needs a Core approval; the run lists
it as left for review, and once someone approves it, a later run enqueues it.
The App never merges around the queue.

## Where it does not run

The App skips a review, so its key is worth as much as an unreviewed merge
into every repository it covers. It is kept out of two:

- **archestra-ai/infra**: a merge there applies Terraform with
  organization-wide credentials.
- **archestra-ai/.github** (this repository): a merge here can publish the
  shared code that the other repositories' pins then move to, and this tool
  would move them.

Their pin bumps keep their human review. `merge_pins.py` refuses both
(`EXCLUDED_REPOS`) whatever the installation says, the App is not installed
on either, and infra's own review rule does not list it as a bypass. Do not add
them back.

## What it merges

[`merge_pins.py`](merge_pins.py) reads each open Dependabot pull request at one
head commit, and every write names that commit, so a push after the check
makes GitHub refuse the write. It merges only when all of these hold:

- Dependabot opened it from a `dependabot/github_actions/` branch of the same
  repository, into the default branch. It is not a draft and has no hold label
  (`do-not-merge`, `hold`, `on hold`, `wip`).
- Only workflow files, composite `action.yml` files and
  `.github/workflows/actions.lock` change, and only as modifications.
- In a workflow or action, every changed line is a pin of this repository,
  `uses: archestra-ai/.github/<path>@<sha> # vX.Y.Z` or `@vX.Y.Z`, and only its
  commit and version change: same lines, same form, no downgrade.
- In the lockfile, only this repository's entries change. Another entry may
  appear or disappear only as a dependency of one of this repository's
  releases, never as a workflow's own pin.
- Every new pin is the commit its tag names here, and that tag is a published
  release, not a prerelease.
- Every commit is GitHub-verified, and is Dependabot's or a merge commit (an
  "Update branch").
- Every check run and commit status on the commit passed. Of a workflow that
  ran more than once on the commit, only the newest run counts: concurrency
  cancels the older ones.

Then it enqueues the pull request where the base branch requires the merge
queue (archestra), and merges it directly elsewhere (squash when allowed), at
most one per repository and run. A branch that is behind its base, including
every other pull request of a repository it just merged into, is updated
instead, and merged by a later run once its checks pass again. A conflicting
branch is left for Dependabot to rebase.

The run's summary lists every pull request it looked at, with what it did or
why it left the pull request for review.

## Changing it

This directory and the workflow are CI paths, so a change needs a Core
approval. Run the tests with
`python3 tests/run_python_tests.py .github/scripts/dependabot-pin-merger`.
