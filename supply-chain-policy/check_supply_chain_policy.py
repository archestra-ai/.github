#!/usr/bin/env python3
"""Check a repository against the archestra-ai supply-chain policy.

Each rule applies only to the ecosystems a repository uses. A failure blocks
the pull request; a warning is reported and does not. See README.md beside
this file for the policy and how to fix each finding.

Requires Python 3.11+ and mikefarah yq v4 on PATH (preinstalled on
GitHub-hosted Ubuntu runners) to read YAML. Nothing else.
"""

from __future__ import annotations

import argparse
import configparser
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

FAIL = "fail"
WARN = "warn"

MIN_COOLDOWN_DAYS = 7
MIN_RELEASE_AGE_MINUTES = 7 * 24 * 60  # 10080
MIN_AGE_SECONDS = MIN_RELEASE_AGE_MINUTES * 60
PNPM_MIN_RELEASE_AGE_VERSION = (10, 16, 0)
POLICY_DOC = "https://github.com/archestra-ai/.github/tree/main/supply-chain-policy"

# Dependabot ecosystems whose absence from dependabot.yml fails the check. The
# rest only warn: see "Ecosystem coverage" in README.md.
REQUIRED_ECOSYSTEMS = ("github-actions", "npm", "bun", "cargo", "gomod")


@dataclass(frozen=True)
class Finding:
    level: str
    path: str
    message: str
    fix: str


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="repository root")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        findings = check_repository(root)
    except ToolError as error:
        print(f"::error::{error}" if in_github_actions() else f"error: {error}")
        return 2
    if args.json:
        print(json.dumps([asdict(f) for f in findings], indent=2))
    else:
        report(findings)
    return 1 if any(f.level == FAIL for f in findings) else 0


def check_repository(root: Path) -> list[Finding]:
    repo = Repository(root)
    ecosystems = detect_ecosystems(repo)
    findings: list[Finding] = []
    findings += check_dependabot(repo, ecosystems)
    findings += check_pnpm(repo)
    findings += check_npm(repo)
    findings += check_yarn(repo)
    findings += check_bun(repo)
    findings += check_cargo(repo)
    findings += check_terraform(repo)
    findings += check_uv(repo)
    findings += check_scripts(repo)
    findings += check_base_images(repo)
    findings += check_ci_installs(repo)
    findings += check_composite_action_pins(repo)
    findings += check_release_publishing(repo)
    return sorted(findings, key=lambda f: (f.level != FAIL, f.path, f.message))


# =============================================================================
# Dependabot
# =============================================================================


def check_dependabot(repo: Repository, ecosystems: dict[str, set[str]]) -> list[Finding]:
    config_path = next(
        (p for p in (".github/dependabot.yml", ".github/dependabot.yaml") if repo.has(p)),
        None,
    )
    required = sorted(e for e in ecosystems if e in REQUIRED_ECOSYSTEMS)
    if config_path is None:
        if not ecosystems:
            return []
        used = ", ".join(sorted(ecosystems))
        return [
            Finding(
                FAIL if required else WARN,
                ".github/dependabot.yml",
                f"Missing, but this repository uses {used}.",
                "Add .github/dependabot.yml with an `updates` entry per ecosystem, each "
                f"with `cooldown: {{default-days: {MIN_COOLDOWN_DAYS}}}`. "
                f"Starter config: {POLICY_DOC}#starter-configuration",
            )
        ]

    try:
        config = repo.yaml(config_path)
    except ParseError as error:
        return [Finding(FAIL, config_path, f"Cannot parse: {error}", "Fix the YAML syntax.")]
    updates = config.get("updates") if isinstance(config, dict) else None
    if not isinstance(updates, list):
        return [
            Finding(FAIL, config_path, "Has no `updates` list.", "Add an `updates` entry per ecosystem.")
        ]

    findings: list[Finding] = []
    covered: dict[str, list[str]] = {}
    for index, entry in enumerate(updates):
        if not isinstance(entry, dict):
            continue
        ecosystem = str(entry.get("package-ecosystem", "?"))
        where = f"updates[{index}] ({ecosystem} {describe_directories(entry)})"
        covered.setdefault(ecosystem, []).extend(entry_directories(entry))
        findings += check_cooldown(config_path, where, entry.get("cooldown"))

    for ecosystem in sorted(ecosystems):
        accepted = ACCEPTED_DEPENDABOT_ECOSYSTEMS.get(ecosystem, (ecosystem,))
        patterns = [d for key in accepted for d in covered.get(key, [])]
        dirs = sorted(ecosystems[ecosystem])
        if not any(key in covered for key in accepted):
            findings.append(
                Finding(
                    FAIL if ecosystem in REQUIRED_ECOSYSTEMS else WARN,
                    config_path,
                    f"No `updates` entry for {ecosystem} "
                    f"(found in {format_dirs(dirs)}).",
                    f"Add an entry with `package-ecosystem: {accepted[0]}`, the "
                    f"directories above and `cooldown: {{default-days: {MIN_COOLDOWN_DAYS}}}`.",
                )
            )
            continue
        if ecosystem not in DIRECTORY_SCOPED_ECOSYSTEMS:
            continue
        uncovered = [d for d in dirs if not directory_covered(d, patterns)]
        if uncovered:
            findings.append(
                Finding(
                    WARN,
                    config_path,
                    f"{ecosystem} in {format_dirs(uncovered)} is not under any "
                    f"{accepted[0]} `updates` entry's directories, so Dependabot never "
                    "updates it.",
                    "Add these directories to the entry (`directories:` accepts globs).",
                )
            )
    return findings


def check_cooldown(path: str, where: str, cooldown: object) -> list[Finding]:
    fix = f"Set `cooldown: {{default-days: {MIN_COOLDOWN_DAYS}}}` (or more) on this entry."
    if not isinstance(cooldown, dict):
        return [Finding(FAIL, path, f"{where} has no `cooldown`.", fix)]
    findings = []
    default = cooldown.get("default-days")
    if not is_int(default) or default < MIN_COOLDOWN_DAYS:
        findings.append(
            Finding(
                FAIL,
                path,
                f"{where} has `cooldown.default-days: {default}`; the minimum is "
                f"{MIN_COOLDOWN_DAYS}.",
                fix,
            )
        )
    for key in ("semver-major-days", "semver-minor-days", "semver-patch-days"):
        if key in cooldown and (not is_int(cooldown[key]) or cooldown[key] < MIN_COOLDOWN_DAYS):
            findings.append(
                Finding(
                    FAIL,
                    path,
                    f"{where} has `cooldown.{key}: {cooldown[key]}`; the minimum is "
                    f"{MIN_COOLDOWN_DAYS}.",
                    f"Raise `{key}` to {MIN_COOLDOWN_DAYS} or remove it.",
                )
            )
    include = cooldown.get("include")
    if include is not None and "*" not in (include if isinstance(include, list) else [include]):
        findings.append(
            Finding(
                FAIL,
                path,
                f"{where} limits the cooldown to `cooldown.include`, so every other "
                "dependency updates without one.",
                "Remove `include` and list exceptions under `cooldown.exclude` instead.",
            )
        )
    return findings


def entry_directories(entry: dict) -> list[str]:
    values = []
    if "directory" in entry:
        values.append(entry["directory"])
    if isinstance(entry.get("directories"), list):
        values.extend(entry["directories"])
    return [normalize_dir(str(v)) for v in values]


def describe_directories(entry: dict) -> str:
    dirs = entry_directories(entry)
    return ", ".join("/" + d for d in dirs) if dirs else "no directory"


def directory_covered(directory: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if pattern == directory or fnmatch.fnmatchcase(directory, pattern):
            return True
        if pattern.endswith("/**") and (directory + "/").startswith(pattern[:-2]):
            return True
        if pattern == "**":
            return True
    return False


def normalize_dir(value: str) -> str:
    value = value.strip().strip("/")
    while value.startswith("./"):
        value = value[2:]
    return "" if value in ("", ".") else value


# Dependabot `package-ecosystem` values that update each detected ecosystem.
ACCEPTED_DEPENDABOT_ECOSYSTEMS = {
    "python": ("uv", "pip"),
}

# Ecosystems whose updates entries must name the manifest's directory. Docker,
# Terraform and the like are reported by ecosystem only: their files are spread
# out and often maintained by hand, so per-directory warnings would be noise.
DIRECTORY_SCOPED_ECOSYSTEMS = {"github-actions", "npm", "bun", "cargo", "gomod"}


# =============================================================================
# Ecosystem detection
# =============================================================================


def detect_ecosystems(repo: Repository) -> dict[str, set[str]]:
    """Map each ecosystem the repository uses to its manifest directories."""
    found: dict[str, set[str]] = {}

    def add(ecosystem: str, path: str) -> None:
        found.setdefault(ecosystem, set()).add(parent(path))

    lock_dirs = {parent(p) for p in repo.files if name(p) in NPM_LOCKFILES + BUN_LOCKFILES}
    for path in repo.files:
        base = name(path)
        if path.startswith(".github/workflows/") and base.endswith((".yml", ".yaml")):
            found.setdefault("github-actions", set()).add("")
        elif base in ("action.yml", "action.yaml"):
            add("github-actions", path)
        elif base in BUN_LOCKFILES:
            add("bun", path)
        elif base in NPM_LOCKFILES:
            add("npm", path)
        elif base == "package.json" and not under_any(parent(path), lock_dirs):
            # Workspace members are updated through their root's lockfile.
            if has_js_dependencies(repo, path):
                add("npm", path)
        elif base == "Cargo.toml":
            pass  # added below: only workspace roots and standalone packages
        elif base == "go.mod":
            if re.search(r"^\s*require\b", repo.text(path), re.MULTILINE):
                add("gomod", path)
        elif base in PYTHON_MANIFESTS or re.fullmatch(r"requirements[\w.-]*\.txt", base):
            add("python", path)
        elif base == "Containerfile" or re.fullmatch(r"(.+\.)?[Dd]ockerfile(\..+)?", base):
            add("docker", path)
        elif re.fullmatch(r"(docker-)?compose([.-].+)?\.ya?ml", base):
            add("docker-compose", path)
        elif base.endswith(".tf"):
            add("terraform", path)
        elif base == "Chart.yaml":
            add("helm", path)
        elif base == "devcontainer.json" or base == ".devcontainer.json":
            add("devcontainers", path)
        elif base in OTHER_MANIFESTS:
            add(OTHER_MANIFESTS[base], path)
    for directory in cargo_roots(repo)[0]:
        found.setdefault("cargo", set()).add(directory)
    return found


def has_js_dependencies(repo: Repository, path: str) -> bool:
    try:
        manifest = json.loads(repo.text(path))
    except json.JSONDecodeError:
        return False
    return any(
        isinstance(manifest.get(key), dict) and manifest[key]
        for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
    )


NPM_LOCKFILES = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock")
BUN_LOCKFILES = ("bun.lock", "bun.lockb")
PYTHON_MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "uv.lock", "poetry.lock")
OTHER_MANIFESTS = {
    "Gemfile": "bundler",
    "composer.json": "composer",
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
    "pubspec.yaml": "pub",
    "Package.swift": "swift",
    "mix.exs": "mix",
}


# =============================================================================
# JavaScript package managers
# =============================================================================


def check_pnpm(repo: Repository) -> list[Finding]:
    workspace_dirs = {parent(p) for p in repo.files if name(p) == "pnpm-workspace.yaml"}
    roots = set(workspace_dirs)
    roots |= {parent(p) for p in repo.files if name(p) == "pnpm-lock.yaml"}
    # A manifest that only names pnpm (say, for release tooling) installs nothing.
    roots |= {
        parent(p)
        for p in repo.files
        if name(p) == "package.json"
        and package_manager(repo, p)[0] == "pnpm"
        and has_js_dependencies(repo, p)
    }
    findings = []
    checked: set[str] = set()
    for root in sorted(roots):
        settings_dir = nearest(root, workspace_dirs)
        if settings_dir is not None:
            if settings_dir in checked:
                continue
            checked.add(settings_dir)
            findings += check_pnpm_workspace(repo, join(settings_dir, "pnpm-workspace.yaml"))
        else:
            findings += check_pnpm_without_workspace(repo, root)
        findings += check_pnpm_version(repo, settings_dir if settings_dir is not None else root)
    return findings


def check_pnpm_workspace(repo: Repository, path: str) -> list[Finding]:
    try:
        settings = repo.yaml(path) or {}
    except ParseError as error:
        return [Finding(FAIL, path, f"Cannot parse: {error}", "Fix the YAML syntax.")]
    if not isinstance(settings, dict):
        settings = {}
    return pnpm_findings(
        path,
        settings.get("minimumReleaseAge"),
        settings.get("ignoreScripts"),
        "minimumReleaseAge",
        "ignoreScripts",
    )


def check_pnpm_without_workspace(repo: Repository, root: str) -> list[Finding]:
    """pnpm 10 also read these settings from .npmrc; pnpm 11 does not."""
    workspace = join(root, "pnpm-workspace.yaml")
    npmrc = repo.npmrc(join(root, ".npmrc"))
    age, scripts = npmrc.get("minimum-release-age"), npmrc.get("ignore-scripts")
    if age is None and scripts is None:
        return [
            Finding(
                FAIL,
                workspace,
                f"pnpm project at {root or '/'} has no pnpm-workspace.yaml, so "
                "`minimumReleaseAge` and `ignoreScripts` are unset.",
                f"Create {workspace} with `minimumReleaseAge: {MIN_RELEASE_AGE_MINUTES}` and "
                "`ignoreScripts: true` (no `packages` list is needed for a single project).",
            )
        ]
    findings = pnpm_findings(
        join(root, ".npmrc"), to_int(age), scripts == "true", "minimum-release-age", "ignore-scripts"
    )
    findings.append(
        Finding(
            WARN,
            join(root, ".npmrc"),
            "pnpm settings in .npmrc are ignored by pnpm 11.",
            f"Move them to {workspace} as `minimumReleaseAge` and `ignoreScripts`.",
        )
    )
    return findings


def pnpm_findings(path: str, age: object, scripts: object, age_key: str, scripts_key: str) -> list[Finding]:
    findings = []
    if not is_int(age) or age < MIN_RELEASE_AGE_MINUTES:
        findings.append(
            Finding(
                FAIL,
                path,
                f"`{age_key}` is {describe(age)}; the minimum is {MIN_RELEASE_AGE_MINUTES} "
                "(7 days, in minutes).",
                f"Set `{age_key}: {MIN_RELEASE_AGE_MINUTES}`. Exempt urgent security fixes "
                "with `minimumReleaseAgeExclude` entries (`name@version`).",
            )
        )
    if scripts is not True:
        findings.append(
            Finding(
                FAIL,
                path,
                f"`{scripts_key}` is {describe(scripts)}; dependency lifecycle scripts may run.",
                f"Set `{scripts_key}: true` and run `pnpm rebuild <pkg>` for reviewed "
                "packages that need a build step.",
            )
        )
    return findings


def check_pnpm_version(repo: Repository, root: str) -> list[Finding]:
    manager, version = package_manager(repo, join(root, "package.json"))
    if manager != "pnpm" or version is None or version >= PNPM_MIN_RELEASE_AGE_VERSION:
        return []
    return [
        Finding(
            FAIL,
            join(root, "package.json"),
            f"`packageManager` pins pnpm {'.'.join(map(str, version))}, which ignores "
            "`minimumReleaseAge` (added in 10.16.0).",
            "Upgrade `packageManager` to pnpm 10.16.0 or later.",
        )
    ]


def check_npm(repo: Repository) -> list[Finding]:
    findings = []
    for lockfile in sorted(p for p in repo.files if name(p) in ("package-lock.json", "npm-shrinkwrap.json")):
        root = parent(lockfile)
        npmrc_path = join(root, ".npmrc")
        npmrc = repo.npmrc(npmrc_path)
        age = parse_duration(npmrc.get("min-release-age"), default_unit=86400)
        problems = []
        if age is None or age < MIN_AGE_SECONDS:
            problems.append(f"`min-release-age` is {describe(npmrc.get('min-release-age'))}")
        if npmrc.get("ignore-scripts") != "true":
            problems.append(f"`ignore-scripts` is {describe(npmrc.get('ignore-scripts'))}")
        if problems:
            findings.append(
                Finding(
                    WARN,
                    npmrc_path,
                    f"npm project at {root or '/'}: {'; '.join(problems)}.",
                    "Add `min-release-age=7` and `ignore-scripts=true` to this .npmrc "
                    "(min-release-age needs a recent npm 11), or move the project to pnpm.",
                )
            )
    return findings


def check_yarn(repo: Repository) -> list[Finding]:
    rc_dirs = {parent(p) for p in repo.files if name(p) == ".yarnrc.yml"}
    findings = []
    for lockfile in sorted(p for p in repo.files if name(p) == "yarn.lock"):
        root = parent(lockfile)
        rc_dir = nearest(root, rc_dirs)
        if rc_dir is None:
            findings.append(
                Finding(
                    WARN,
                    lockfile,
                    "Yarn Classic has no release-age gate.",
                    "Move the project to pnpm, or to Yarn 4 with `npmMinimalAgeGate: 7d`.",
                )
            )
            continue
        path = join(rc_dir, ".yarnrc.yml")
        try:
            rc = repo.yaml(path) or {}
        except ParseError as error:
            findings.append(Finding(WARN, path, f"Cannot parse: {error}", "Fix the YAML syntax."))
            continue
        gate = rc.get("npmMinimalAgeGate") if isinstance(rc, dict) else None
        age = parse_duration(gate, default_unit=60)
        if age is None or age < MIN_AGE_SECONDS:
            findings.append(
                Finding(WARN, path, f"`npmMinimalAgeGate` is {describe(gate)}.", "Set `npmMinimalAgeGate: 7d`.")
            )
        if isinstance(rc, dict) and rc.get("enableScripts") is True:
            findings.append(
                Finding(WARN, path, "`enableScripts: true` runs dependency lifecycle scripts.", "Remove it.")
            )
    return findings


def check_bun(repo: Repository) -> list[Finding]:
    findings = []
    for lockfile in sorted(p for p in repo.files if name(p) in BUN_LOCKFILES):
        root = parent(lockfile)
        path = join(root, "bunfig.toml")
        value = None
        if repo.has(path):
            try:
                value = tomllib.loads(repo.text(path)).get("install", {}).get("minimumReleaseAge")
            except tomllib.TOMLDecodeError:
                pass
        age = parse_duration(value, default_unit=1)
        if age is None or age < MIN_AGE_SECONDS:
            findings.append(
                Finding(
                    WARN,
                    path,
                    f"Bun project at {root or '/'}: `install.minimumReleaseAge` is {describe(value)}.",
                    f"Add `[install]` `minimumReleaseAge = {MIN_AGE_SECONDS}` (seconds) to bunfig.toml.",
                )
            )
    return findings


def package_manager(repo: Repository, path: str) -> tuple[str | None, tuple[int, ...] | None]:
    if not repo.has(path):
        return None, None
    try:
        value = json.loads(repo.text(path)).get("packageManager")
    except (json.JSONDecodeError, AttributeError):
        return None, None
    match = re.fullmatch(r"([a-z]+)@(\d+)\.(\d+)\.(\d+).*", str(value or ""))
    if not match:
        return (str(value).split("@")[0] or None) if value else None, None
    return match.group(1), tuple(int(match.group(i)) for i in (2, 3, 4))


# =============================================================================
# Rust
# =============================================================================


def check_cargo(repo: Repository) -> list[Finding]:
    roots, manifests, workspaces = cargo_roots(repo)
    findings = []
    for directory in roots:
        lockfile = join(directory, "Cargo.lock")
        if not repo.has(lockfile):
            findings.append(
                Finding(
                    FAIL,
                    lockfile,
                    f"Cargo {'workspace' if directory in workspaces else 'package'} "
                    f"{manifests[directory]} has no committed Cargo.lock.",
                    "Run `cargo generate-lockfile` and commit Cargo.lock (remove it from "
                    ".gitignore if listed).",
                )
            )
    findings += check_cargo_locked(repo)
    return findings


def cargo_roots(repo: Repository) -> tuple[list[str], dict[str, str], dict[str, dict]]:
    """Directories that resolve their own Cargo.lock: workspace roots and
    packages outside any workspace."""
    manifests = {parent(p): p for p in repo.files if name(p) == "Cargo.toml"}
    workspaces = {}
    for directory, path in manifests.items():
        try:
            workspace = tomllib.loads(repo.text(path)).get("workspace")
        except tomllib.TOMLDecodeError:
            continue
        if isinstance(workspace, dict):
            workspaces[directory] = workspace
    roots = [
        d for d in sorted(manifests) if d in workspaces or not workspace_member(d, workspaces)
    ]
    return roots, manifests, workspaces


def workspace_member(directory: str, workspaces: dict[str, dict]) -> bool:
    for root, workspace in workspaces.items():
        if not is_under(directory, root):
            continue
        relative = directory[len(root) :].lstrip("/") if root else directory
        excluded = workspace.get("exclude") or []
        if any(relative == normalize_dir(e) or relative.startswith(normalize_dir(e) + "/") for e in excluded):
            continue
        return True
    return False


def check_cargo_locked(repo: Repository) -> list[Finding]:
    findings = []
    for path in sorted(workflow_files(repo)):
        try:
            document = repo.yaml(path)
        except ParseError:
            continue  # zizmor and actionlint report malformed workflows
        for script in run_scripts(document):
            for command in shell_commands(script):
                match = CARGO_COMMAND.search(command)
                if not match or LOCKED_FLAG.search(command):
                    continue
                subcommand = match.group("sub")
                findings.append(
                    Finding(
                        FAIL if subcommand == "install" else WARN,
                        path,
                        f"`{shorten(command)}` runs without --locked, so Cargo may "
                        + (
                            "resolve the newest matching versions instead of a lockfile."
                            if subcommand == "install"
                            else "rewrite Cargo.lock instead of failing when it is stale."
                        ),
                        f"Add `--locked` to `cargo {subcommand}`.",
                    )
                )
    return findings


CARGO_COMMAND = re.compile(
    r"(?:^|[\s;&|(])cargo\s+(?:\+\S+\s+)?"
    r"(?P<sub>build|test|clippy|install|run|check|doc|bench|nextest|llvm-cov)\b"
)
LOCKED_FLAG = re.compile(r"\s--(?:locked|frozen)\b")


def workflow_files(repo: Repository) -> list[str]:
    return [
        p
        for p in repo.files
        if (p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml")))
        or name(p) in ("action.yml", "action.yaml")
    ]


def run_scripts(document: object) -> list[str]:
    scripts = []
    if isinstance(document, dict):
        for key, value in document.items():
            if key == "run" and isinstance(value, str):
                scripts.append(value)
            else:
                scripts.extend(run_scripts(value))
    elif isinstance(document, list):
        for item in document:
            scripts.extend(run_scripts(item))
    return scripts


def shell_commands(script: str) -> list[str]:
    joined = re.sub(r"\\\n\s*", " ", script)
    commands = []
    for line in joined.splitlines():
        line = line.split(" #", 1)[0].strip()
        if line and not line.startswith("#"):
            commands.extend(c.strip() for c in re.split(r"&&|\|\||;|\|", line) if c.strip())
    return commands


# =============================================================================
# Terraform and OpenTofu
# =============================================================================


def check_terraform(repo: Repository) -> list[Finding]:
    findings = []
    for directory in terraform_roots(repo):
        lockfile = join(directory, ".terraform.lock.hcl")
        if not repo.has(lockfile):
            findings.append(
                Finding(
                    FAIL,
                    lockfile,
                    f"Terraform root {directory or '/'} has no committed .terraform.lock.hcl, "
                    "so every `init` installs the newest provider versions its constraints allow.",
                    "Run `terraform init` in it and commit .terraform.lock.hcl (remove it from "
                    ".gitignore if listed). A directory that is only ever used as a module: "
                    "call it with a local `source` from a root, or move it under `examples/`.",
                )
            )
    findings += check_terraform_setup_versions(repo)
    return findings


def terraform_roots(repo: Repository) -> list[str]:
    """Directories Terraform runs in: those holding `.tf` files that no other
    configuration calls as a local module (`source = "./..."`). Examples are
    documentation readers copy, so they are not roots here."""
    directories = {parent(p) for p in repo.files if p.endswith(".tf")}
    called = set()
    for path in repo.files:
        if not path.endswith((".tf", ".tftest.hcl")):
            continue
        # `terraform test` resolves a test's module sources from the module
        # under test, which holds the file or its `tests/` directory.
        base = parent(path)
        if path.endswith(".tftest.hcl") and name(base) == "tests":
            base = parent(base)
        for match in LOCAL_MODULE_SOURCE.finditer(repo.text(path)):
            called.add(normalize_path(join(base, match.group(1))))
    return sorted(
        d for d in directories if d not in called and "examples" not in PurePosixPath(d).parts
    )


def normalize_path(path: str) -> str:
    value = os.path.normpath(path).replace(os.sep, "/")
    return "" if value == "." else value


LOCAL_MODULE_SOURCE = re.compile(r'^\s*source\s*=\s*"(\.\.?/[^"]*)"', re.MULTILINE)


def check_terraform_setup_versions(repo: Repository) -> list[Finding]:
    """`hashicorp/setup-terraform` and `opentofu/setup-opentofu` install the
    newest release when no version is given."""
    findings = []
    for path in sorted(workflow_files(repo)):
        try:
            document = repo.yaml(path)
        except ParseError:
            continue
        for step in action_steps(document):
            uses = step.get("uses")
            action = uses.split("@", 1)[0].lower() if isinstance(uses, str) else ""
            if action not in TERRAFORM_SETUP_ACTIONS:
                continue
            key = TERRAFORM_SETUP_ACTIONS[action]
            inputs = step.get("with") if isinstance(step.get("with"), dict) else {}
            version = inputs.get(key)
            if isinstance(version, str) and "${{" in version:
                continue  # set elsewhere; the expression's source is checked there
            if not EXACT_VERSION.fullmatch(str(version or "").strip()):
                findings.append(
                    Finding(
                        FAIL,
                        path,
                        f"`uses: {uses}` installs {'the newest release' if version is None else f'`{version}`'}, "
                        "not an exact version, so a new release runs without review.",
                        f"Set `with: {{{key}: 1.2.3}}` to an exact version.",
                    )
                )
    return findings


def action_steps(document: object) -> list[dict]:
    steps = []
    if isinstance(document, dict):
        if isinstance(document.get("uses"), str):
            steps.append(document)
        for value in document.values():
            steps.extend(action_steps(value))
    elif isinstance(document, list):
        for item in document:
            steps.extend(action_steps(item))
    return steps


TERRAFORM_SETUP_ACTIONS = {
    "hashicorp/setup-terraform": "terraform_version",
    "opentofu/setup-opentofu": "tofu_version",
}
EXACT_VERSION = re.compile(r"v?\d+\.\d+\.\d+(?:-[\w.]+)?")


# =============================================================================
# Python (uv)
# =============================================================================


def check_uv(repo: Repository) -> list[Finding]:
    findings = []
    for lockfile in sorted(p for p in repo.files if name(p) == "uv.lock"):
        root = parent(lockfile)
        value, source = uv_exclude_newer(repo, root)
        if value is None:
            findings.append(
                Finding(
                    WARN,
                    join(root, "pyproject.toml"),
                    f"uv project at {root or '/'} has no `exclude-newer`.",
                    'Add `exclude-newer = "7 days"` under `[tool.uv]` (needs a uv release '
                    "that accepts durations; older uv rejects the setting).",
                )
            )
            continue
        age = parse_duration(value, default_unit=None)
        if age is not None and age < MIN_AGE_SECONDS:
            findings.append(
                Finding(
                    WARN,
                    source,
                    f"`exclude-newer` is {describe(value)}; the minimum is 7 days.",
                    'Set `exclude-newer = "7 days"`.',
                )
            )
    return findings


def uv_exclude_newer(repo: Repository, root: str) -> tuple[object, str]:
    for candidate, table in ((join(root, "uv.toml"), ()), (join(root, "pyproject.toml"), ("tool", "uv"))):
        if not repo.has(candidate):
            continue
        try:
            data = tomllib.loads(repo.text(candidate))
        except tomllib.TOMLDecodeError:
            continue
        for key in table:
            data = data.get(key, {}) if isinstance(data, dict) else {}
        if isinstance(data, dict) and "exclude-newer" in data:
            return data["exclude-newer"], candidate
    return None, join(root, "pyproject.toml")


# =============================================================================
# Floating references and unverified downloads
# =============================================================================


def check_scripts(repo: Repository) -> list[Finding]:
    """Line-based checks over workflows, composite actions, Dockerfiles and
    shell scripts: floating `latest` references and remote downloads that run
    without a checksum or signature check.

    Findings fail in what CI and image builds run: `.github/`, composite
    actions, Dockerfiles and the shell scripts those name. Other shell scripts
    (developer tooling, mostly) only warn."""
    findings = []
    enforced = enforced_scripts(repo)
    for path in script_files(repo):
        level = FAIL if path in enforced else WARN
        lines = fold_continuations(repo.text(path).splitlines())
        texts = [text for _, text in lines]
        for index, (number, line) in enumerate(lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith(METADATA_KEYS):
                continue
            code = strip_trailing_comment(line)
            if (
                LATEST_REFERENCE.search(code)
                and not PUBLISHES_TAG.search(code)
                and not has_marker(texts, index, LATEST_ALLOW_MARKER)
            ):
                findings.append(
                    Finding(
                        level,
                        path,
                        f"Line {number}: `{shorten(stripped)}` uses a floating `latest` reference, "
                        "so a new release runs without review.",
                        "Pin an exact version or digest. If the newest release is the point (a "
                        f"release channel, say), add `# {LATEST_ALLOW_MARKER} <reason>` on the "
                        "line or just above it.",
                    )
                )
            if not REMOTE_URL.search(code) or not DOWNLOADER.search(code):
                continue
            if has_marker(texts, index, DOWNLOAD_ALLOW_MARKER):
                continue
            if PIPE_TO_INTERPRETER.search(code):
                # A checksum nearby cannot cover what is piped straight into a shell.
                findings.append(
                    Finding(
                        level,
                        path,
                        f"Line {number}: `{shorten(stripped)}` pipes a remote script into an "
                        "interpreter, which runs whatever the server returns.",
                        "Download a pinned release to a file, check its SHA-256 (`sha256sum -c`) "
                        "or signature, then run it.",
                    )
                )
                continue
            if NOT_A_DOWNLOAD.search(code) or any(prefix in code for prefix in LOCAL_URL_PREFIXES):
                continue
            if not has_nearby_verification(texts, index):
                findings.append(
                    Finding(
                        level,
                        path,
                        f"Line {number}: `{shorten(stripped)}` downloads a remote file without "
                        "a checksum or signature check.",
                        "Verify it within the next 12 lines (`sha256sum -c`, `cosign verify`, "
                        "`gpg --verify`, `minisign -Vm`, `gh attestation verify`). For a download "
                        f"that runs no code (an API response, say), add `# {DOWNLOAD_ALLOW_MARKER} "
                        "<reason>` on the line or just above it.",
                    )
                )
    return findings


def script_files(repo: Repository) -> list[str]:
    return [
        p
        for p in repo.files
        if (p.startswith(".github/") and p.endswith((".yml", ".yaml")))
        or name(p) in ("action.yml", "action.yaml")
        or p.endswith(SHELL_SUFFIXES)
        or is_dockerfile(p)
    ]


def enforced_scripts(repo: Repository) -> set[str]:
    """Files CI or image builds run: everything under `.github/`, composite
    actions, Dockerfiles, and shell scripts named by any of those."""
    runners = [
        p
        for p in repo.files
        if p.startswith(".github/") or name(p) in ("action.yml", "action.yaml") or is_dockerfile(p)
    ]
    enforced = set(runners)
    texts = {p: repo.text(p) for p in runners}
    combined = "\n".join(texts.values())
    for script in (p for p in repo.files if p.endswith(SHELL_SUFFIXES) and p not in enforced):
        parts = script.split("/")
        # Named by a path of two or more components (`scripts/x.sh`) anywhere,
        # or by its path relative to a Dockerfile or action next to it.
        suffixes = ["/".join(parts[i:]) for i in range(len(parts) - 1)]
        if any(mentions(combined, suffix) for suffix in suffixes) or any(
            is_under(parent(script), parent(runner))
            and mentions(text, script[len(parent(runner)) :].lstrip("/"))
            for runner, text in texts.items()
            if not runner.startswith(".github/workflows/")
        ):
            enforced.add(script)
    return enforced


def mentions(text: str, path: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(path)}(?![\w.-])", text) is not None


SHELL_SUFFIXES = (".sh", ".bash")


def is_dockerfile(path: str) -> bool:
    base = name(path)
    return base == "Containerfile" or re.fullmatch(r"(.+\.)?[Dd]ockerfile(\..+)?", base) is not None


def fold_continuations(lines: list[str]) -> list[tuple[int, str]]:
    """Join backslash-continued lines so a multi-line command is matched whole;
    each keeps its first line's number. Comment lines never continue."""
    folded = []
    index = 0
    while index < len(lines):
        number, line = index + 1, lines[index]
        while ends_with_continuation(line) and index + 1 < len(lines):
            line = line[:-1].rstrip() + " " + lines[index + 1].strip()
            index += 1
        folded.append((number, line))
        index += 1
    return folded


def ends_with_continuation(line: str) -> bool:
    # Only an odd number of trailing backslashes continues a shell line; an
    # even number is escaped literal backslashes.
    if not line.endswith("\\") or line.strip().startswith("#"):
        return False
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


def strip_trailing_comment(line: str) -> str:
    return re.split(r"\s#", line, maxsplit=1)[0]


def has_marker(lines: list[str], index: int, marker: str) -> bool:
    """The marker is on the line or on one of the 8 non-blank lines above it."""
    if marker in lines[index]:
        return True
    remaining = 8
    for previous in reversed(lines[:index]):
        if not previous.strip():
            continue
        if marker in previous:
            return True
        remaining -= 1
        if remaining == 0:
            break
    return False


def has_nearby_verification(lines: list[str], index: int) -> bool:
    window = "\n".join(lines[index : index + 12])
    if any(marker in window for marker in VERIFICATION_COMMANDS):
        return True
    # A bare `openssl dgst` only prints a digest. It verifies only next to a
    # signature check or a comparison with a pinned value.
    return "openssl dgst" in window and (
        "-verify" in window or re.search(r'\btest\s+"[^"]*"\s*==?\s', window) is not None
    )


LATEST_ALLOW_MARKER = "supply-chain-policy: allow-latest"
DOWNLOAD_ALLOW_MARKER = "supply-chain-policy: allow-unverified-download"
# YAML keys that describe an input rather than run anything.
METADATA_KEYS = ("description:", "default:")
LATEST_REFERENCE = re.compile(r"[\w}\])\"'-][:@]latest\b")
REMOTE_URL = re.compile(r"https?://[^\s\"')]+")
DOWNLOADER = re.compile(r"(?:^|[\s;&|(`$\"'])(?:curl|wget)\s|\bhelm\s+plugin\s+install\s")
PIPE_TO_INTERPRETER = re.compile(
    r"\|\s*(?:sudo\s+(?:-\S+\s+)*)?(?:env\s+(?:[^\s=]+=\S*\s+)*)?"
    r"(?:ba|z|da|k)?sh\b(?!\S)|\|\s*(?:sudo\s+)?(?:python3?|node|perl|ruby)\s*(?:-\s*)?(?:$|[;&|)])"
    r"|(?:ba|z|da)?sh\s+(?:-c\s+)?[\"']?\$\(\s*(?:curl|wget)\s|(?:ba|z)?sh\s+<\(\s*(?:curl|wget)\s"
)
# Requests that send data or only read a status code download nothing to run.
NOT_A_DOWNLOAD = re.compile(
    r"\bcurl\b.*(?:-X\s*|--request(?:=|\s+))(?i:POST|PUT|PATCH|DELETE)\b"
    r"|\bcurl\b.*\s(?:-o|--output)\s+/dev/null\b"
    r"|\bcurl\b.*\s(?:-I|--head)\b"
)
# Commands that publish a `latest` tag rather than consume one.
PUBLISHES_TAG = re.compile(
    r"\bdocker\s+(?:image\s+)?push\b|\bimagetools\s+create\b|\bcrane\s+tag\b"
    r"|\bbuild\b.*\s(?:--tag|-t)[\s=]\S*[:@]latest\b"
)
LOCAL_URL_PREFIXES = (
    "http://localhost",
    "http://127.0.0.1",
    "https://localhost",
    "https://127.0.0.1",
)
VERIFICATION_COMMANDS = (
    "sha256sum -c",
    "sha256sum --check",
    "sha512sum -c",
    "sha512sum --check",
    "shasum -a 256 -c",
    "shasum -a 512 -c",
    "cosign verify",
    "gpg --verify",
    "minisign -Vm",
    "gh attestation verify",
    "slsa-verifier verify",
)


# =============================================================================
# Container base images
# =============================================================================


def check_base_images(repo: Repository) -> list[Finding]:
    """A `FROM` without a tag pulls `latest` (fails, as an explicit `:latest`
    does); a tag without a digest can be moved to new content (warns)."""
    findings = []
    for path in sorted(p for p in repo.files if is_dockerfile(p)):
        for image in dockerfile_images(path, repo.text(path)):
            if image.kind != "from" or image.resolved is None or "@sha256:" in image.resolved:
                continue
            reference = image.resolved.rsplit("/", 1)[-1]
            if ":" not in reference:
                if not image.marked(LATEST_ALLOW_MARKER):
                    findings.append(
                        Finding(
                            FAIL,
                            path,
                            f"Line {image.line}: `FROM {image.written}` has no tag, so it pulls `latest`.",
                            "Pin a version tag and digest (`image:1.2.3@sha256:...`); Dependabot's "
                            "`docker` ecosystem keeps both current.",
                        )
                    )
                continue
            findings.append(
                Finding(
                    WARN,
                    path,
                    f"Line {image.line}: `FROM {image.resolved}` is not pinned by digest, so the tag can be "
                    "moved to different content.",
                    "Append the digest (`image:tag@sha256:...`); Dependabot's `docker` ecosystem "
                    "updates tag and digest together.",
                )
            )
    return findings


@dataclass(frozen=True)
class DockerfileImage:
    """An image a Dockerfile pulls: a `FROM` base or a `COPY --from` source.
    Earlier build stages and `scratch` are not images and are left out."""

    path: str
    line: int
    kind: str  # "from" or "copy"
    written: str
    resolved: str | None  # ARG defaults substituted; None when an ARG has none
    lines: tuple[str, ...]  # the folded lines, for markers
    indexes: tuple[int, ...]  # the line and any ARG line that set the image

    def marked(self, marker: str) -> bool:
        return any(has_marker(list(self.lines), index, marker) for index in self.indexes)


def dockerfile_images(path: str, text: str) -> list[DockerfileImage]:
    folded = fold_continuations(text.splitlines())
    texts = tuple(line for _, line in folded)
    args: dict[str, tuple[str, int]] = {}
    stages: set[str] = set()
    images = []
    for index, (number, line) in enumerate(folded):
        stripped = line.strip()
        arg = re.fullmatch(r"(?i)ARG\s+(\w+)=(\"[^\"]*\"|'[^']*'|\S+)", stripped)
        if arg:
            args[arg.group(1)] = (arg.group(2).strip("\"'"), index)
            continue
        match = FROM_LINE.match(stripped)
        if match:
            kind, written, stage = "from", match.group("image"), match.group("stage")
        else:
            copy = COPY_FROM.match(stripped)
            if not copy:
                continue
            kind, written, stage = "copy", copy.group("image"), None
        used = [args[name][1] for name in re.findall(r"\$\{?(\w+)", written) if name in args]
        resolved = expand_args(written, {name: value for name, (value, _) in args.items()})
        if stage:
            stages.add(stage.lower())
        if resolved is not None and (resolved.lower() in stages or resolved == "scratch"
                                     or (kind == "copy" and resolved.isdigit())):
            continue
        images.append(DockerfileImage(path, number, kind, written, resolved, texts, (index, *used)))
    return images


def expand_args(image: str, args: dict[str, str]) -> str | None:
    """Substitute `ARG` defaults; None when a variable has no default."""
    missing = False

    def substitute(match: re.Match) -> str:
        nonlocal missing
        value = args.get(match.group(1) or match.group(2))
        if value is None:
            missing = True
            return ""
        return value

    expanded = re.sub(r"\$\{(\w+)(?::?-[^}]*)?\}|\$(\w+)", substitute, image)
    return None if missing else expanded


FROM_LINE = re.compile(
    r"(?i)FROM\s+(?:--\S+\s+)*(?P<image>\S+)(?:\s+AS\s+(?P<stage>\S+))?\s*$"
)
COPY_FROM = re.compile(r"(?i)(?:COPY|ADD)\s+(?:--\S+\s+)*?--from=(?P<image>\S+)")


# =============================================================================
# CI installs
# =============================================================================


def check_ci_installs(repo: Repository) -> list[Finding]:
    """Installs in workflows, composite actions and Dockerfiles must honor the
    lockfile."""
    findings = []
    for path in sorted(workflow_files(repo)):
        try:
            document = repo.yaml(path)
        except ParseError:
            continue
        for script in run_scripts(document):
            findings += install_findings(path, shell_commands(script), CI_INSTALL_RULES)
    for path in sorted(p for p in repo.files if is_dockerfile(p)):
        runs = [
            line.strip()[4:]
            for _, line in fold_continuations(repo.text(path).splitlines())
            if re.match(r"(?i)\s*RUN\s", line)
        ]
        commands = [c for script in runs for c in shell_commands(script)]
        findings += install_findings(path, commands, CI_INSTALL_RULES + DOCKER_INSTALL_RULES)
    findings += check_release_age_exclusions(repo)
    findings += check_js_lockfiles(repo)
    return findings


def install_findings(path: str, commands: list[str], rules: tuple) -> list[Finding]:
    findings = []
    for command in commands:
        for pattern, level, message, fix in rules:
            if pattern.search(command):
                findings.append(Finding(level, path, f"`{shorten(command)}` {message}", fix))
                break
    return findings


CI_INSTALL_RULES = (
    (
        re.compile(r"\bpnpm\s+(?:\S+\s+)*?(?:i|install)\b.*--(?:no-frozen-lockfile|frozen-lockfile=false)\b"),
        FAIL,
        "turns off pnpm's frozen lockfile, so CI may resolve versions the lockfile does not pin.",
        "Drop the flag and commit the updated pnpm-lock.yaml.",
    ),
    (
        re.compile(r"\byarn\s+(?:\S+\s+)*?install\b.*--no-immutable\b"),
        FAIL,
        "lets Yarn rewrite the lockfile, so CI may resolve versions it does not pin.",
        "Drop the flag and commit the updated yarn.lock.",
    ),
    (
        re.compile(r"(?:^|[\s;&|(])(?:terraform|tofu)\s+(?:-\S+\s+)*init\b.*\s-upgrade\b"),
        FAIL,
        "upgrades providers past .terraform.lock.hcl, so CI installs whatever was released last.",
        "Drop `-upgrade` and add `-lockfile=readonly`. Upgrade providers locally and commit the "
        "updated lock file.",
    ),
    (
        re.compile(r"^(?!.*\s-lockfile=readonly\b).*(?:^|[\s;&|(])(?:terraform|tofu)\s+(?:-\S+\s+)*init\b"),
        FAIL,
        "may add providers or versions .terraform.lock.hcl does not pin.",
        "Add `-lockfile=readonly`, so `init` fails instead of changing the lock file.",
    ),
    (
        # A project install (no package arguments): `npm ci` installs exactly
        # the lockfile and fails when it is stale.
        re.compile(r"(?:^|\s)npm\s+(?:-\S+\s+)*(?:i|install)(?:\s+-\S+)*\s*$"),
        WARN,
        "may rewrite package-lock.json and resolve versions it does not pin.",
        "Use `npm ci`.",
    ),
)


DOCKER_INSTALL_RULES = (
    (
        # Docker builds do not set CI, so pnpm does not default to a frozen
        # lockfile there.
        re.compile(r"^(?!.*\bCI=)(?!.*--frozen-lockfile).*(?:^|\s)pnpm\s+(?:-\S+\s+)*(?:i|install)\b"),
        WARN,
        "runs without `--frozen-lockfile`; Docker builds do not set CI, so pnpm may "
        "resolve versions the lockfile does not pin.",
        "Add `--frozen-lockfile`.",
    ),
)


def check_composite_action_pins(repo: Repository) -> list[Finding]:
    """A composite action other repositories call pins what it uses to a full commit SHA.

    The workflow lockfile covers a workflow's own `uses:`, and the repository's
    local (`$/`) actions as its own workflows call them, so `gh actions-lock`
    rewrites a SHA pin in either to the tag it points to. A repository calling
    the action from elsewhere gets no such lock: a tag in its `action.yml` is
    resolved when the job runs, and can be moved. Actions under `.github/` are
    the repository's own (no other repository calls one), so their tags stand.
    """
    findings = []
    published = (p for p in repo.files if name(p) in ("action.yml", "action.yaml") and not p.startswith(".github/"))
    for path in sorted(published):
        try:
            document = repo.yaml(path)
        except ParseError:
            continue
        runs = document.get("runs") if isinstance(document, dict) else None
        steps = runs.get("steps") if isinstance(runs, dict) else None
        for step in steps if isinstance(steps, list) else []:
            uses = step.get("uses") if isinstance(step, dict) else None
            if not isinstance(uses, str) or uses.startswith(("./", "$/", "docker://")):
                continue
            if not FULL_SHA_PIN.search(uses):
                findings.append(
                    Finding(
                        FAIL,
                        path,
                        f"`uses: {uses}` is not pinned to a commit SHA; another repository's lockfile does "
                        "not lock a composite action's own `uses:`.",
                        "Pin the full commit SHA with the tag in a comment (`owner/action@<sha> # v1.2.3`). "
                        "If `gh actions-lock` rewrote it to a tag, keep only its workflow and lockfile changes.",
                    )
                )
    return findings


FULL_SHA_PIN = re.compile(r"@[0-9a-f]{40}$")


def check_release_age_exclusions(repo: Repository) -> list[Finding]:
    findings = []
    for path in sorted(p for p in repo.files if name(p) == "pnpm-workspace.yaml"):
        try:
            settings = repo.yaml(path)
        except ParseError:
            continue  # reported by check_pnpm
        excluded = settings.get("minimumReleaseAgeExclude") if isinstance(settings, dict) else None
        if not isinstance(excluded, list):
            continue
        broad = [str(e) for e in excluded if not EXACT_VERSIONS.fullmatch(str(e).strip())]
        if broad:
            findings.append(
                Finding(
                    WARN,
                    path,
                    "`minimumReleaseAgeExclude` exempts every version of "
                    f"{', '.join(f'`{e}`' for e in broad)}, including releases not yet published.",
                    "List exact versions (`name@1.2.3`, or `name@1.2.3 || 1.2.4`) with a comment "
                    "naming the advisory and the date to remove them.",
                )
            )
    return findings


# `name@1.2.3` or `name@1.2.3 || 1.3.0`, scoped names included.
EXACT_VERSIONS = re.compile(
    r"(?:@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+[\w.+-]*(?:\s*\|\|\s*\d+\.\d+\.\d+[\w.+-]*)*"
)


def check_js_lockfiles(repo: Repository) -> list[Finding]:
    lock_dirs = {parent(p) for p in repo.files if name(p) in NPM_LOCKFILES + BUN_LOCKFILES}
    findings = []
    for path in sorted(p for p in repo.files if name(p) == "package.json"):
        directory = parent(path)
        if under_any(directory, lock_dirs) or not has_js_dependencies(repo, path):
            continue
        findings.append(
            Finding(
                WARN,
                path,
                f"JavaScript project at {directory or '/'} has dependencies but no lockfile, "
                "so every install resolves the newest matching versions.",
                "Commit the package manager's lockfile (pnpm-lock.yaml with pnpm).",
            )
        )
    return findings


# =============================================================================
# Release publishing
# =============================================================================


def check_release_publishing(repo: Repository) -> list[Finding]:
    """Nothing CI runs publishes a release or a public package directly.

    Public artifacts go through release-publisher or a reviewed release path
    (see "Release publishing" in README.md). A step that is such a path carries
    an allow marker naming it, and the second-approval ruleset on CI paths
    reviews the marker with the step."""
    findings = []
    for path in sorted(enforced_scripts(repo)):
        lines = fold_continuations(repo.text(path).splitlines())
        texts = [text for _, text in lines]
        for index, (number, line) in enumerate(lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            code = strip_trailing_comment(line)
            what = publishing(code) or publishing_step(texts, index, code)
            if what == GITHUB_RELEASE and APP_TOKEN.search("\n".join(step_lines(texts, index))):
                # The release App's token: only the repository's release
                # workflow on its release branches can mint it.
                continue
            if what and not step_has_marker(texts, index, PUBLISH_ALLOW_MARKER):
                findings.append(
                    Finding(
                        FAIL,
                        path,
                        f"Line {number}: `{shorten(stripped)}` {what} outside the release flow.",
                        "Publish through release-publisher (`release-publish.yml`) or the repository's "
                        "Release Please and release App path; see the infra skill "
                        "releasing-public-artifacts. If this step is that reviewed path, add "
                        f"`# {PUBLISH_ALLOW_MARKER} <reason>` on the line or just above it.",
                    )
                )
    return findings


def publishing(code: str) -> str | None:
    for pattern, what in PUBLISH_COMMANDS:
        if pattern.search(code):
            return what
    push = REGISTRY_PUSH.search(code)
    if push and PUBLIC_NAME.search(push_destination(code[push.start() :], push.group("verb"))):
        return "pushes to a public registry name"
    uses = USES.search(code)
    if uses and uses.group(1).lower() in PUBLISH_ACTIONS:
        return PUBLISH_ACTIONS[uses.group(1).lower()]
    return None


def publishing_step(lines: list[str], index: int, code: str) -> str | None:
    """`docker/build-push-action` and `bake-action` pushing a public name, and
    `docker/login-action` signing in to Docker Hub."""
    uses = USES.search(code)
    if not uses:
        return None
    action = uses.group(1).lower()
    step = "\n".join(strip_trailing_comment(line) for line in step_lines(lines, index))
    if action in ("docker/build-push-action", "docker/bake-action"):
        if re.search(r"^\s*push:\s*(?:true|['\"]true['\"])\s*$", step, re.M) and PUBLIC_NAME.search(
            key_value(step, "tags")
        ):
            return "builds and pushes a public image name"
    if action == "goreleaser/goreleaser-action":
        # The action runs `goreleaser` with `args`, which defaults to a release.
        args = " " + key_value(step, "args").strip()
        if not re.search(r"^\s*(?:build|check|healthcheck)\b", args) and re.match(GORELEASER_NO_PUBLISH, args):
            return "runs GoReleaser, which publishes a release"
    if action == "docker/login-action":
        registry = re.search(r"^\s*registry:\s*['\"]?([^'\"\s]+)", step, re.M)
        if registry is None or registry.group(1).lower() in DOCKER_HUB_REGISTRIES:
            return "signs in to Docker Hub, whose push credentials only release-publisher holds,"
    return None


def key_value(step: str, key: str) -> str:
    """The text of `key:` in a step's `with:`, including a block scalar or
    list on the lines below it."""
    lines = step.splitlines()
    for start, line in enumerate(lines):
        match = re.match(rf"^(\s*){key}:(.*)$", line)
        if not match:
            continue
        indent = len(match.group(1))
        value = [match.group(2)]
        for following in lines[start + 1 :]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            value.append(following)
        return "\n".join(value)
    return ""


def step_lines(lines: list[str], index: int) -> list[str]:
    """The workflow step that starts on or contains lines[index]: from the
    line through the lines indented deeper than the step's `- `."""
    start = index
    while start > 0 and not lines[start].lstrip().startswith("- "):
        start -= 1
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = start + 1
    while end < len(lines):
        line = lines[end]
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        end += 1
    return lines[start:end]


def step_has_marker(lines: list[str], index: int, marker: str) -> bool:
    """The marker is on the line, on one of the 8 non-blank lines above it, or
    anywhere in the workflow step the line belongs to."""
    return has_marker(lines, index, marker) or any(marker in line for line in step_lines(lines, index))


PUBLISH_ALLOW_MARKER = "supply-chain-policy: allow-publish"
GITHUB_RELEASE = "creates or changes a GitHub release"
# A step whose GitHub token is an App token minted earlier in the job.
APP_TOKEN = re.compile(r"^\s*(?:GH_TOKEN|GITHUB_TOKEN|token):\s*\$\{\{\s*steps\.[\w-]+\.outputs\.token\s*\}\}", re.M)
# A GoReleaser run that builds without publishing: `--snapshot`, or a `--skip`
# list naming `publish`.
GORELEASER_NO_PUBLISH = r"(?!.*(?:\s--snapshot\b|\s--skip[=\s]\S*\bpublish\b))"
CMD = r"(?:^|[\s;&|(`$\"'])"
PUBLISH_COMMANDS = (
    (re.compile(CMD + r"gh\s+release\s+(?:create|upload|edit)\b"), GITHUB_RELEASE),
    (
        re.compile(CMD + r"(?:npm|pnpm|bun)\s+(?:-\S+(?:\s+[^-\s]\S*)?\s+)*publish\b(?!.*\s--dry-run\b)"),
        "publishes an npm package",
    ),
    (re.compile(CMD + r"yarn\s+npm\s+publish\b"), "publishes an npm package"),
    (re.compile(CMD + r"cargo\s+(?:\+\S+\s+)?publish\b(?!.*\s--dry-run\b)"), "publishes a crate"),
    (re.compile(CMD + r"(?:twine\s+upload|uv\s+publish|poetry\s+publish)\b"), "publishes a Python package"),
    (re.compile(CMD + r"gem\s+push\b"), "publishes a gem"),
    (re.compile(CMD + r"(?:vsce|ovsx)\s+publish\b"), "publishes an editor extension"),
    (re.compile(CMD + r"up\s+xpkg\s+push\b"), "pushes a Crossplane package"),
    (re.compile(CMD + r"goreleaser\s+release\b" + GORELEASER_NO_PUBLISH), "publishes a GoReleaser release"),
)
REGISTRY_PUSH = re.compile(
    CMD + r"(?P<verb>docker\s+(?:image\s+)?push|docker\s+buildx\s+imagetools\s+create|helm\s+push"
    r"|crane\s+(?:push|copy|cp|tag)|skopeo\s+copy|oras\s+(?:push|copy|cp)|regctl\s+image\s+copy)\b"
)


def push_destination(command: str, verb: str) -> str:
    """The part of a push command that names where it writes: the last
    argument of a copy (its source may be a public name), the `--tag` values of
    `imagetools create`, and the whole command otherwise."""
    words = [w.strip("\"'") for w in command.split()]
    if re.search(r"copy|\bcp\b", verb):
        arguments = [w for w in words if not w.startswith("-")]
        return arguments[-1] if arguments else ""
    if "imagetools" in verb:
        return " ".join(
            words[i + 1] if w in ("-t", "--tag") and i + 1 < len(words) else w.split("=", 1)[1]
            for i, w in enumerate(words)
            if w in ("-t", "--tag") or w.startswith("--tag=")
        )
    return command
# Docker Hub (explicit, or an `archestra/` name with no registry) and the
# organization's GHCR names outside the `ci/` staging prefix.
PUBLIC_NAME = re.compile(
    r"(?:(?:index\.|registry-1\.)?docker\.io/|ghcr\.io/archestra-ai/(?!ci/)|(?<![\w./-])archestra/[\w.-])",
    re.I,
)
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*['\"]?([\w.-]+/[\w.-]+)(?:/[^@\s'\"]*)?@")
PUBLISH_ACTIONS = {
    "softprops/action-gh-release": GITHUB_RELEASE,
    "ncipollo/release-action": GITHUB_RELEASE,
    "pypa/gh-action-pypi-publish": "publishes a Python package",
    "js-devtools/npm-publish": "publishes an npm package",
}
DOCKER_HUB_REGISTRIES = ("docker.io", "index.docker.io", "registry-1.docker.io", "registry.hub.docker.com")


# =============================================================================
# Reporting
# =============================================================================


def report(findings: list[Finding]) -> None:
    failures = [f for f in findings if f.level == FAIL]
    warnings = [f for f in findings if f.level == WARN]
    annotate = in_github_actions()
    for finding in findings:
        label = "error" if finding.level == FAIL else "warning"
        if annotate:
            print(f"::{label} file={finding.path},title=Supply-chain policy::{finding.message} Fix: {finding.fix}")
        else:
            print(f"{label}: {finding.path}: {finding.message}\n  fix: {finding.fix}")
    summary = f"Supply-chain policy: {len(failures)} failure(s), {len(warnings)} warning(s)."
    print(summary)
    if not failures:
        print("Passed." if not warnings else "Passed with warnings.")
    print(f"Policy and fixes: {POLICY_DOC}")
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if annotate and summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(f"## {summary}\n\n")
            if findings:
                handle.write("| Level | File | Finding | Fix |\n| --- | --- | --- | --- |\n")
                for f in findings:
                    cells = [f.level, f"`{f.path}`", f.message, f.fix]
                    handle.write("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |\n")
            handle.write(f"\n[Policy and fixes]({POLICY_DOC})\n")


def in_github_actions() -> bool:
    return os.environ.get("GITHUB_ACTIONS") == "true"


# =============================================================================
# Repository access
# =============================================================================


class ToolError(Exception):
    pass


class ParseError(Exception):
    pass


class Repository:
    """Tracked files of a checkout, minus vendored code and test fixtures."""

    def __init__(self, root: Path):
        self.root = root
        self.files = sorted(p for p in list_files(root) if not ignored(p))
        self._file_set = set(self.files)

    def has(self, path: str) -> bool:
        return path in self._file_set

    def text(self, path: str) -> str:
        try:
            return (self.root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""

    def yaml(self, path: str) -> object:
        result = subprocess.run(
            [yq_binary(), "--input-format=yaml", "--output-format=json", "--indent=0", "eval", "."],
            input=self.text(path),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            lines = result.stderr.strip().splitlines()
            raise ParseError(lines[-1] if lines else "invalid YAML")
        output = result.stdout.strip()
        if not output:
            return None
        value, _ = json.JSONDecoder().raw_decode(output)  # first document only
        return value

    def npmrc(self, path: str) -> dict[str, str]:
        if not self.has(path):
            return {}
        parser = configparser.ConfigParser(
            delimiters=("=",), comment_prefixes=("#", ";"), interpolation=None, strict=False
        )
        try:
            parser.read_string("[npmrc]\n" + self.text(path))
        except configparser.Error:
            return {}
        return {k.strip(): v.strip().strip("\"'") for k, v in parser["npmrc"].items()}


def yq_binary() -> str:
    global _YQ
    if _YQ is None:
        yq = shutil.which("yq")
        version = ""
        if yq is not None:
            version = subprocess.run([yq, "--version"], capture_output=True, text=True, check=False).stdout
        if "mikefarah" not in version or not re.search(r"\bv?4\.", version):
            raise ToolError("mikefarah yq v4 (https://github.com/mikefarah/yq) must be on PATH to read YAML.")
        _YQ = yq
    return _YQ


_YQ: str | None = None


def list_files(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=False
    )
    if result.returncode == 0 and is_git_root(root):
        return [p for p in result.stdout.decode().split("\0") if p]
    files = []
    for directory, subdirs, names in os.walk(root):
        subdirs[:] = [d for d in subdirs if d != ".git"]
        for entry in names:
            files.append(Path(directory, entry).relative_to(root).as_posix())
    return files


def is_git_root(root: Path) -> bool:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False
    )
    return result.returncode == 0 and Path(result.stdout.strip()).resolve() == root.resolve()


def ignored(path: str) -> bool:
    return any(part in IGNORED_DIRECTORIES for part in PurePosixPath(path).parts[:-1])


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


# =============================================================================
# Helpers
# =============================================================================


def parse_duration(value: object, default_unit: int | None) -> int | None:
    """Seconds in a number (in `default_unit` seconds) or a duration string."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return None if default_unit is None else int(value * default_unit)
    text = str(value).strip().lower()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return None if default_unit is None else int(float(text) * default_unit)
    iso = re.fullmatch(r"p(?:(\d+)w)?(?:(\d+)d)?(?:t(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?)?", text)
    if iso and any(iso.groups()):
        weeks, days, hours, minutes, seconds = (int(g or 0) for g in iso.groups())
        return (((weeks * 7 + days) * 24 + hours) * 60 + minutes) * 60 + seconds
    total, matched = 0, False
    for amount, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)", text):
        factor = DURATION_UNITS.get(unit)
        if factor is None:
            return None
        total += int(float(amount) * factor)
        matched = True
    return total if matched else None


DURATION_UNITS = {
    **dict.fromkeys(("s", "sec", "secs", "second", "seconds"), 1),
    **dict.fromkeys(("m", "min", "mins", "minute", "minutes"), 60),
    **dict.fromkeys(("h", "hr", "hrs", "hour", "hours"), 3600),
    **dict.fromkeys(("d", "day", "days"), 86400),
    **dict.fromkeys(("w", "week", "weeks"), 604800),
}


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def to_int(value: str | None) -> int | None:
    return int(value) if value is not None and value.isdigit() else None


def describe(value: object) -> str:
    return "unset" if value is None else f"`{json.dumps(value) if not isinstance(value, str) else value}`"


def shorten(command: str, limit: int = 80) -> str:
    return command if len(command) <= limit else command[: limit - 3] + "..."


def format_dirs(dirs: list[str], limit: int = 5) -> str:
    shown = ["/" + d for d in dirs[:limit]]
    return ", ".join(shown) + (f" and {len(dirs) - limit} more" if len(dirs) > limit else "")


def parent(path: str) -> str:
    value = PurePosixPath(path).parent.as_posix()
    return "" if value == "." else value


def name(path: str) -> str:
    return PurePosixPath(path).name


def join(directory: str, filename: str) -> str:
    return f"{directory}/{filename}" if directory else filename


def is_under(directory: str, root: str) -> bool:
    return root == "" or directory == root or directory.startswith(root + "/")


def under_any(directory: str, roots: set[str]) -> bool:
    return any(is_under(directory, root) for root in roots)


def nearest(directory: str, candidates: set[str]) -> str | None:
    matches = [c for c in candidates if is_under(directory, c)]
    return max(matches, key=len) if matches else None


if __name__ == "__main__":
    sys.exit(main())
