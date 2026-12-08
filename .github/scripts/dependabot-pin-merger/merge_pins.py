#!/usr/bin/env python3
"""Merge Dependabot pull requests that only move archestra-ai/.github pins.

The Archestra Dependabot Pin Merger GitHub App bypasses the organization's
"CI and release paths need a second approval" rulesets (archestra-ai/infra,
github/org/required_reviewers.tf). This script is the only thing that holds
its key, and it uses that bypass for one kind of change: a Dependabot pull
request whose every changed line moves a pin of a workflow or action from
archestra-ai/.github to the commit of a published release. Core already
reviewed that code when it merged here, so a second review of the pin adds
nothing. Anything else, a third-party action included, still waits for a
reviewer.

Every check reads the pull request at one head commit, and every write names
that commit, so a push after the check makes GitHub refuse the write:

- The pull request: opened by Dependabot from a `dependabot/github_actions/`
  branch of the same repository into its default branch, not a draft, no hold
  label.
- The diff from the merge base to that commit: only workflow files, composite
  `action.yml` files and `.github/workflows/actions.lock` change. In a workflow
  or action, every removed and added line is
  `uses: archestra-ai/.github/<path>@<sha> # vX.Y.Z` (or `@vX.Y.Z`, whose
  commit the lockfile records), and the lines differ only in the sha and
  version, never downgrading. In the lockfile, only
  archestra-ai/.github entries change; another entry may appear or disappear
  only as a dependency of an archestra-ai/.github release, never as a pin of a
  workflow.
- Every new pin is the commit its tag names in archestra-ai/.github, and that
  tag is a published release that is not a prerelease.
- Every commit is GitHub-verified, and is Dependabot's or a merge commit
  (an "Update branch").
- Every check run and commit status on that commit passed.

Then it merges: through the merge queue where the base branch requires one,
otherwise directly, one pull request per repository and run. A branch that is
behind its base, including every other pull request of a repository it just
merged into, is updated instead and merged by a later run, once its checks
pass again.

Environment: GH_TOKEN, an installation token of the App; DRY_RUN=1 reports
what it would do without writing.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

API = "https://api.github.com"
SHARED_REPO = "archestra-ai/.github"
# Stable across renames, unlike the name: the lockfile records both.
SHARED_OWNER_ID = "216022683"
SHARED_REPO_ID = "1192166927"
DEPENDABOT = "dependabot[bot]"
BRANCH_PREFIX = "dependabot/github_actions/"
LOCKFILE = ".github/workflows/actions.lock"
HOLD_LABELS = {"do-not-merge", "do not merge", "hold", "on hold", "wip"}
# Never merged here, even if the App is installed on them: a merge into infra
# applies Terraform with organization-wide credentials, and a merge into this
# repository can publish the very code every other repository's pins then move
# to. Their pin bumps keep their human review (README, "Where it does not run").
EXCLUDED_REPOS = {"archestra-ai/infra", SHARED_REPO}
# GitHub's compare API lists at most 300 files; a longer diff is not checked.
MAX_FILES = 300

# A pin is either `@<sha> # vX.Y.Z`, or `@vX.Y.Z` whose commit the actions
# lockfile records (archestra-ai/.github's tags are protected: only its
# release App creates them).
USES_RE = re.compile(
    r"^(?P<lead>\s*(?:-\s+)?uses:\s*)"
    r"archestra-ai/\.github/(?P<path>[A-Za-z0-9._/-]+)"
    r"@(?:(?P<sha>[0-9a-f]{40})\s+#\s*(?P<tag>v\d+\.\d+\.\d+)|(?P<tagref>v\d+\.\d+\.\d+))\s*$"
)
WORKFLOW_RE = re.compile(r"\.github/workflows/[^/]+\.ya?ml")
ACTION_RE = re.compile(r"(?:\.github/actions|actions)/(?:[^/]+/)*action\.ya?ml")
VERSION_RE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
SHA_RE = re.compile(r"[0-9a-f]{40}")


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


class Refused(Exception):
    """The pull request is not one this script may merge."""


class GitHub:
    def __init__(self, token: str, api: str = API):
        self.token = token
        self.api = api

    def request(self, method: str, path: str, body=None, raw: bool = False):
        url = path if path.startswith("https://") else self.api + path
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "archestra-dependabot-pin-merger",
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read()
                link = response.headers.get("Link") or ""
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")
            try:
                detail = json.loads(detail).get("message", detail)
            except ValueError:
                pass
            raise ApiError(error.code, str(detail)[:300]) from None
        if raw:
            return payload.decode(), link
        return (json.loads(payload) if payload else None), link

    def get(self, path: str):
        return self.request("GET", path)[0]

    def get_raw(self, path: str) -> str:
        return self.request("GET", path, raw=True)[0]

    def paginate(self, path: str, key: str | None = None) -> list:
        items: list = []
        url = path
        while url:
            data, link = self.request("GET", url)
            items.extend(data[key] if key else data)
            match = re.search(r'<([^>]+)>;\s*rel="next"', link)
            url = match.group(1) if match else ""
        return items

    def graphql(self, query: str, variables: dict) -> dict:
        data, _ = self.request("POST", "/graphql", {"query": query, "variables": variables})
        if data.get("errors"):
            raise ApiError(200, "; ".join(e.get("message", "") for e in data["errors"]))
        return data["data"]


# --- Diff checks ------------------------------------------------------------


@dataclass(frozen=True)
class Pin:
    path: str
    sha: str | None  # None for a tag pin: the lockfile carries its commit
    tag: str


def version(tag: str) -> tuple[int, int, int]:
    match = VERSION_RE.fullmatch(tag)
    if not match:
        raise Refused(f"{tag!r} is not a release version")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def changed_lines(patch: str) -> tuple[list[str], list[str]]:
    removed: list[str] = []
    added: list[str] = []
    for line in patch.splitlines():
        if line.startswith("@@") or line.startswith("\\"):
            continue
        if line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith("+"):
            added.append(line[1:])
    return removed, added


def check_uses_patch(filename: str, patch: str) -> list[Pin]:
    """The new pins of a workflow or action whose every change moves a pin."""
    removed, added = changed_lines(patch)
    old_keys, new_keys, old_versions, new_versions, pins = [], [], [], [], []
    for lines, keys, versions in ((removed, old_keys, old_versions), (added, new_keys, new_versions)):
        for line in lines:
            match = USES_RE.match(line)
            if not match:
                raise Refused(f"{filename}: changes a line that is not an archestra-ai/.github pin")
            tag = match["tag"] or match["tagref"]
            # The pin's form is part of the key: a sha pin stays a sha pin.
            keys.append((match["lead"], match["path"], match["sha"] is None))
            versions.append(version(tag))
            if lines is added:
                pins.append(Pin(match["path"], match["sha"], tag))
    # Same lines, same count: only the commit and version after `@` moved.
    if not added or sorted(old_keys) != sorted(new_keys):
        raise Refused(f"{filename}: changes more than the pinned commit and version")
    if min(new_versions) < max(old_versions):
        raise Refused(f"{filename}: moves a pin to an older version")
    return pins


# --- Lockfile ---------------------------------------------------------------


@dataclass
class Lock:
    header: dict[str, str] = field(default_factory=dict)
    workflows: dict[str, list[str]] = field(default_factory=dict)
    dependencies: dict[str, dict] = field(default_factory=dict)


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def parse_lock(text: str) -> Lock:
    """Parse the `gh actions-lock` format, and nothing looser."""
    lock = Lock()
    section = current = None
    in_uses = False
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()

        def bad() -> Refused:
            return Refused(f"{LOCKFILE}: line {number} is not in the lockfile format")

        if indent == 0:
            key, sep, value = line.partition(":")
            if not sep:
                raise bad()
            if key in ("workflows", "dependencies") and not value.strip():
                section, current = key, None
            else:
                section = None
                lock.header[key] = _unquote(value)
            continue
        if section == "workflows":
            if indent == 4:
                match = re.fullmatch(r"'([^']+)':(\s*\[\])?", line)
                if not match:
                    raise bad()
                current = match.group(1)
                lock.workflows[current] = []
            elif indent == 8 and line.startswith("- ") and current is not None:
                lock.workflows[current].append(_unquote(line[2:]))
            else:
                raise bad()
        elif section == "dependencies":
            if indent == 4:
                match = re.fullmatch(r"'([^']+)':", line)
                if not match:
                    raise bad()
                current = match.group(1)
                lock.dependencies[current] = {"uses": []}
                in_uses = False
            elif indent == 8 and current is not None:
                key, sep, value = line.partition(":")
                if not sep:
                    raise bad()
                in_uses = key == "uses" and not value.strip()
                if not in_uses:
                    lock.dependencies[current][key] = _unquote(value)
            elif indent == 12 and in_uses and line.startswith("- "):
                lock.dependencies[current]["uses"].append(_unquote(line[2:]))
            else:
                raise bad()
        else:
            raise bad()
    return lock


def is_shared(dependency: str) -> bool:
    return dependency.startswith(SHARED_REPO + "@")


def _reachable_from_shared(lock: Lock) -> set[str]:
    seen: set[str] = set()
    stack = [d for d in lock.dependencies if is_shared(d)]
    while stack:
        for used in lock.dependencies.get(stack.pop(), {}).get("uses", []):
            if used not in seen:
                seen.add(used)
                stack.append(used)
    return seen


def check_lock(base: Lock, head: Lock) -> list[tuple[str, str]]:
    """The (ref, commit) of each archestra-ai/.github entry the change adds or moves."""
    if base.header != head.header:
        raise Refused(f"{LOCKFILE}: changes its header")
    if set(base.workflows) != set(head.workflows):
        raise Refused(f"{LOCKFILE}: adds or removes a workflow")
    for workflow, pins in head.workflows.items():
        before = [p for p in base.workflows[workflow] if not is_shared(p)]
        after = [p for p in pins if not is_shared(p)]
        if before != after:
            raise Refused(f"{LOCKFILE}: changes a pin of {workflow} that is not archestra-ai/.github")
        if any(is_shared(p) for p in pins) != any(is_shared(p) for p in base.workflows[workflow]):
            raise Refused(f"{LOCKFILE}: adds or removes an archestra-ai/.github pin of {workflow}")
        for pin in pins:
            if is_shared(pin) and pin not in head.dependencies:
                raise Refused(f"{LOCKFILE}: {pin} has no entry")

    direct = {p for pins in head.workflows.values() for p in pins} | {
        p for pins in base.workflows.values() for p in pins
    }
    reachable_head, reachable_base = _reachable_from_shared(head), _reachable_from_shared(base)
    moved: list[tuple[str, str]] = []
    for name in sorted(set(base.dependencies) | set(head.dependencies)):
        old, new = base.dependencies.get(name), head.dependencies.get(name)
        if is_shared(name):
            if new is None or new == old:
                continue
            if new.get("owner_id") != SHARED_OWNER_ID or new.get("repo_id") != SHARED_REPO_ID:
                raise Refused(f"{LOCKFILE}: {name} does not point at archestra-ai/.github")
            commit = new.get("commit", "")
            if not commit.startswith("sha1-") or not SHA_RE.fullmatch(commit[5:]):
                raise Refused(f"{LOCKFILE}: {name} has no commit")
            ref, key_ref = new.get("ref", ""), name.split("@", 1)[1]
            if key_ref != ref and key_ref != commit[5:]:
                raise Refused(f"{LOCKFILE}: {name} disagrees with its ref")
            moved.append((ref, commit[5:]))
            continue
        if old == new:
            continue
        if old is not None and new is not None:
            raise Refused(f"{LOCKFILE}: changes the entry of {name}")
        if name in direct:
            raise Refused(f"{LOCKFILE}: adds or removes {name}, which a workflow pins")
        if new is not None and name not in reachable_head:
            raise Refused(f"{LOCKFILE}: adds {name}, which no archestra-ai/.github release uses")
        if old is not None and name not in reachable_base:
            raise Refused(f"{LOCKFILE}: removes {name}, which no archestra-ai/.github release used")
    return moved


# --- Releases, commits, checks ----------------------------------------------


class SharedReleases:
    """The commit each published archestra-ai/.github release tag names."""

    def __init__(self, gh):
        self.gh = gh
        self.cache: dict[str, str | None] = {}

    def commit(self, tag: str) -> str | None:
        if tag not in self.cache:
            self.cache[tag] = self._lookup(tag)
        return self.cache[tag]

    def _lookup(self, tag: str) -> str | None:
        quoted = urllib.parse.quote(tag, safe="")
        try:
            release = self.gh.get(f"/repos/{SHARED_REPO}/releases/tags/{quoted}")
            ref = self.gh.get(f"/repos/{SHARED_REPO}/git/ref/tags/{quoted}")
        except ApiError as error:
            if error.status == 404:
                return None
            raise
        if release.get("draft") or release.get("prerelease"):
            return None
        target = ref["object"]
        while target["type"] == "tag":
            target = self.gh.get(f"/repos/{SHARED_REPO}/git/tags/{target['sha']}")["object"]
        return target["sha"] if target["type"] == "commit" else None

    def check(self, tag: str, sha: str | None, where: str) -> None:
        commit = self.commit(tag)
        if commit is None:
            raise Refused(f"{where}: {tag} is not a published archestra-ai/.github release")
        if sha is not None and commit != sha:
            raise Refused(f"{where}: {sha[:12]} is not the commit of the archestra-ai/.github release {tag}")


def check_commits(commits: list[dict]) -> None:
    if not commits:
        raise Refused("has no commits")
    if not any((c.get("author") or {}).get("login") == DEPENDABOT for c in commits):
        raise Refused("has no Dependabot commit")
    for commit in commits:
        sha = commit["sha"][:12]
        if not commit["commit"].get("verification", {}).get("verified"):
            raise Refused(f"commit {sha} is not verified")
        author = (commit.get("author") or {}).get("login")
        if author != DEPENDABOT and len(commit.get("parents", [])) != 2:
            raise Refused(f"commit {sha} is neither Dependabot's nor a merge from the base branch")


def current_check_runs(check_runs: list[dict], workflow_runs: list[dict]) -> list[dict]:
    """Drop the check runs of superseded GitHub Actions runs.

    Two events on one commit (a pull request opened and labeled) start the same
    workflow twice, and its concurrency group cancels the older run. Only the
    newest run of each workflow counts, as on the pull request page; the older
    one's cancelled jobs, some with matrix names never expanded, do not.
    """
    newest: dict[int, dict] = {}
    for run in workflow_runs:
        kept = newest.get(run["workflow_id"])
        if kept is None or run["id"] > kept["id"]:
            newest[run["workflow_id"]] = run
    superseded = {
        run["check_suite_id"] for run in workflow_runs if newest[run["workflow_id"]] is not run
    }
    return [
        run for run in check_runs if (run.get("check_suite") or {}).get("id") not in superseded
    ]


def check_state(check_runs: list[dict], combined_status: dict) -> str:
    """'passed', 'pending' or 'failed' for every check on the commit."""
    state = "passed"
    for run in check_runs:
        if run.get("status") != "completed":
            state = "pending"
        elif run.get("conclusion") not in ("success", "neutral", "skipped"):
            return "failed"
    if combined_status.get("total_count", 0):
        if combined_status.get("state") in ("failure", "error"):
            return "failed"
        if combined_status.get("state") != "success":
            state = "pending"
    return state


# --- One pull request -------------------------------------------------------


@dataclass
class Outcome:
    pull: str
    result: str
    detail: str = ""


def is_candidate(pull: dict, repository: dict) -> bool:
    return (
        repository["full_name"] not in EXCLUDED_REPOS
        and (pull.get("user") or {}).get("login") == DEPENDABOT
        and pull["head"]["ref"].startswith(BRANCH_PREFIX)
        and (pull["head"].get("repo") or {}).get("full_name") == repository["full_name"]
        and pull["base"]["ref"] == repository["default_branch"]
    )


def verify(gh, releases: SharedReleases, repo: str, pull: dict) -> tuple[str, int]:
    """Run every check on the pull request's head.

    Returns the head checked, and how many commits of the base branch it lacks.
    """
    if pull.get("draft"):
        raise Refused("is a draft")
    labels = {label["name"].lower() for label in pull.get("labels", [])}
    if labels & HOLD_LABELS:
        raise Refused("has a hold label")
    head = pull["head"]["sha"]
    compare = gh.get(f"/repos/{repo}/compare/{urllib.parse.quote(pull['base']['ref'], safe='')}...{head}")
    files = compare.get("files", [])
    if not files or len(files) >= MAX_FILES:
        raise Refused("has no diff, or one too long to check")
    pins: list[tuple[Pin, str]] = []
    lock_moves: list[tuple[str, str]] = []
    for changed in files:
        name = changed["filename"]
        if changed.get("status") != "modified":
            raise Refused(f"{name}: {changed.get('status')}, only modifications are merged")
        if name == LOCKFILE:
            base_sha = compare["merge_base_commit"]["sha"]
            before = parse_lock(gh.get_raw(f"/repos/{repo}/contents/{LOCKFILE}?ref={base_sha}"))
            after = parse_lock(gh.get_raw(f"/repos/{repo}/contents/{LOCKFILE}?ref={head}"))
            lock_moves = check_lock(before, after)
        elif WORKFLOW_RE.fullmatch(name) or ACTION_RE.fullmatch(name):
            if "patch" not in changed:
                raise Refused(f"{name}: diff too long to check")
            pins.extend((pin, name) for pin in check_uses_patch(name, changed["patch"]))
        else:
            raise Refused(f"{name}: not a workflow, action or the actions lockfile")
    for pin, name in pins:
        releases.check(pin.tag, pin.sha, name)
    for ref, commit in lock_moves:
        releases.check(ref, commit, LOCKFILE)
    check_commits(compare.get("commits", []))
    return head, int(compare.get("behind_by") or 0)


def merge_settings(gh, repo: str, branch: str) -> tuple[bool, str, bool]:
    """Whether the branch requires the merge queue, the merge method to use, and
    whether its required checks must run on a branch that is up to date."""
    rules = gh.get(f"/repos/{repo}/rules/branches/{urllib.parse.quote(branch, safe='')}")
    if any(rule["type"] == "merge_queue" for rule in rules):
        return True, "", False
    strict = any(
        rule["type"] == "required_status_checks"
        and rule.get("parameters", {}).get("strict_required_status_checks_policy")
        for rule in rules
    )
    allowed = {"merge", "squash", "rebase"}
    for rule in rules:
        if rule["type"] == "pull_request":
            allowed &= set(rule.get("parameters", {}).get("allowed_merge_methods") or allowed)
    settings = gh.get(f"/repos/{repo}")
    for method in ("squash", "merge", "rebase"):
        if method in allowed and settings.get(f"allow_{method}_merge", True):
            return False, method, strict
    raise Refused("the repository allows no merge method")


ENQUEUE = """
mutation($id: ID!, $head: GitObjectID!) {
  enqueuePullRequest(input: {pullRequestId: $id, expectedHeadOid: $head}) {
    mergeQueueEntry { position }
  }
}
"""
QUEUE_STATE = """
query($id: ID!) { node(id: $id) { ... on PullRequest { mergeQueueEntry { position } } } }
"""


def process(
    gh, releases: SharedReleases, repo: str, pull: dict, dry_run: bool, base_moved: bool = False
) -> Outcome:
    """Check one pull request, then merge, enqueue or update it.

    base_moved: this run already merged another pull request into the same
    branch, so this one is behind it.

    Whether a branch is behind comes from the compare API, not GitHub's cached
    mergeable_state: that lags a moved base by minutes, and merging a branch
    that is behind fails where checks must be up to date.
    """
    label = f"{repo}#{pull['number']}"
    try:
        head, behind_by = verify(gh, releases, repo, pull)
        queue, method, strict = merge_settings(gh, repo, pull["base"]["ref"])
        if queue:
            entry = gh.graphql(QUEUE_STATE, {"id": pull["node_id"]})["node"]["mergeQueueEntry"]
            if entry:
                return Outcome(label, "queued", "already in the merge queue")
        detail = gh.get(f"/repos/{repo}/pulls/{pull['number']}")
        if detail["head"]["sha"] != head:
            return Outcome(label, "skipped", "its head moved while it was checked")
        behind = (
            base_moved or detail.get("mergeable_state") == "behind" or (strict and behind_by > 0)
        )
        if not queue and behind:
            if dry_run:
                return Outcome(label, "dry-run", "would update its branch")
            gh.request(
                "PUT",
                f"/repos/{repo}/pulls/{pull['number']}/update-branch",
                {"expected_head_sha": head},
            )
            return Outcome(label, "updated", "branch updated; a later run merges it once checks pass")
        if detail.get("mergeable_state") == "dirty":
            raise Refused("conflicts with its base branch; Dependabot rebases it")
        runs = current_check_runs(
            gh.paginate(f"/repos/{repo}/commits/{head}/check-runs?per_page=100", key="check_runs"),
            gh.paginate(f"/repos/{repo}/actions/runs?head_sha={head}&per_page=100", key="workflow_runs"),
        )
        state = check_state(runs, gh.get(f"/repos/{repo}/commits/{head}/status"))
        if state == "failed":
            raise Refused("a check failed")
        if state == "pending":
            return Outcome(label, "pending", "checks still running")
        if dry_run:
            return Outcome(label, "dry-run", "would " + ("enqueue it" if queue else f"{method}-merge it"))
        if queue:
            try:
                gh.graphql(ENQUEUE, {"id": pull["node_id"], "head": head})
            except ApiError as error:
                # The merge queue does not honor the App's pull-request bypass
                # of a review rule (README, "Merge queues"), so a pin bump that
                # needs one there waits for a reviewer, as any other would.
                if "required approval" in str(error).lower():
                    raise Refused("needs a review: the merge queue ignores the App's bypass") from error
                raise
            return Outcome(label, "queued", f"enqueued at {head[:12]}")
        gh.request(
            "PUT",
            f"/repos/{repo}/pulls/{pull['number']}/merge",
            {"sha": head, "merge_method": method},
        )
        return Outcome(label, "merged", f"{method}-merged at {head[:12]}")
    except Refused as reason:
        return Outcome(label, "left for review", str(reason))
    except ApiError as error:
        return Outcome(label, "error", str(error))


def run(gh, dry_run: bool) -> list[Outcome]:
    releases = SharedReleases(gh)
    outcomes: list[Outcome] = []
    for repository in gh.paginate("/installation/repositories?per_page=100", key="repositories"):
        if repository.get("archived") or repository.get("disabled"):
            continue
        repo = repository["full_name"]
        try:
            pulls = gh.paginate(f"/repos/{repo}/pulls?state=open&per_page=100")
        except ApiError as error:
            outcomes.append(Outcome(repo, "error", str(error)))
            continue
        merged = False
        for pull in pulls:
            if is_candidate(pull, repository):
                outcome = process(gh, releases, repo, pull, dry_run, base_moved=merged)
                merged = merged or outcome.result == "merged"
                outcomes.append(outcome)
                time.sleep(0.2)
    return outcomes


def report(outcomes: list[Outcome]) -> str:
    if not outcomes:
        return "No open Dependabot GitHub Actions pull requests.\n"
    lines = ["| Pull request | Result | Detail |", "| --- | --- | --- |"]
    for outcome in outcomes:
        lines.append(f"| {outcome.pull} | {outcome.result} | {outcome.detail.replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    token = os.environ.get("GH_TOKEN")
    if not token:
        print("GH_TOKEN is not set", file=sys.stderr)
        return 2
    dry_run = os.environ.get("DRY_RUN") == "1"
    outcomes = run(GitHub(token), dry_run)
    text = ("Dry run: nothing was written.\n\n" if dry_run else "") + report(outcomes)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("## Dependabot pin merger\n\n" + text)
    return 1 if any(o.result == "error" for o in outcomes) else 0


if __name__ == "__main__":
    sys.exit(main())
