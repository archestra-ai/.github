#!/usr/bin/env bash
# Fails when PR_TITLE or PR_BODY carries a Conventional Commits breaking-change
# marker. Release Please bumps the major version for either one, and has no
# setting that turns this off. A squash merge can take the commit message from
# the pull request description, so the description is checked too.
set -euo pipefail

failed=false
if [[ "${PR_TITLE:-}" =~ ^[A-Za-z]+(\([^\)]*\))?!: ]]; then
  echo "::error::Remove the '!' from the PR title: Release Please would bump the major version."
  failed=true
fi
# Anywhere in the description, not only at the start of a line: Release Please
# also reads the marker mid-line, for example inside backticks.
if grep -Eq 'BREAKING[ -]CHANGE:' <<< "${PR_BODY:-}"; then
  echo "::error::Remove 'BREAKING CHANGE:' from the PR description, even in a quote or code: Release Please would bump the major version."
  failed=true
fi
if [ "$failed" = true ]; then
  echo "This repository sets major versions by hand. Describe the breaking change where the repository announces them."
  exit 1
fi
