#!/usr/bin/env python3
"""Start the Issue Triage agent on staging for one issue of the calling repository.

The start-issue-triage action runs this through start-staging-agent-run, which
puts archestra_agent_run on PYTHONPATH. The agent (archestra-ai/infra,
archestra/agents.tf, Issue Triage) reads the issue, posts its verdict to
#approvals, and hands a confirmed bug to Issue Fixer, which opens the pull
request. Neither merges.

Only the repository and the issue's number reach the agent: anyone can open an
issue, so its title and body are never written into the agent's message.

The job holds no Archestra API key. It does not wait: the agent reports in
#approvals.

Environment: GITHUB_REPOSITORY, ISSUE_NUMBER, BASE_URL (the API), PUBLIC_URL
(the token audience and the link to the run), SERVICE_ACCOUNT_ID, AGENT_ID,
and the runner's ACTIONS_ID_TOKEN_REQUEST_URL and
ACTIONS_ID_TOKEN_REQUEST_TOKEN (`id-token: write`).
"""

import os
import re
import sys

from archestra_agent_run import UUID, Failure, start_run

REPOSITORY = re.compile(r"archestra-ai/[A-Za-z0-9._-]+")
ISSUE_NUMBER = re.compile(r"[1-9][0-9]{0,8}")


def main(env, start=start_run):
    repository = env.get("GITHUB_REPOSITORY", "")
    if not REPOSITORY.fullmatch(repository):
        raise Failure(f"{repository!r} is not an archestra-ai repository.")
    number = env.get("ISSUE_NUMBER", "")
    if not ISSUE_NUMBER.fullmatch(number):
        raise Failure(f"{number!r} is not an issue number.")
    for name, variable in [("SERVICE_ACCOUNT_ID", "ISSUE_TRIAGE_SERVICE_ACCOUNT_ID"), ("AGENT_ID", "ISSUE_TRIAGE_AGENT_ID")]:
        if not UUID.fullmatch(env.get(name, "")):
            raise Failure(f"Set the {variable} repository variable (an output of archestra/automation in archestra-ai/infra).")
    issue = f"https://github.com/{repository}/issues/{number}"
    run_url = start(env, message=f"New issue: {repository}#{number} {issue}\n\nTriage this issue.\n")
    print(f"Started Issue Triage for {repository}#{number}: {run_url}")
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(f"Started the Issue Triage agent for [#{number}]({issue}): [agent run]({run_url}).\n\nIts verdict appears in #approvals.\n")
    if env.get("GITHUB_OUTPUT"):
        with open(env["GITHUB_OUTPUT"], "a") as output:
            output.write(f"run_url={run_url}\n")
    return run_url


if __name__ == "__main__":
    try:
        main(os.environ)
    except Failure as failure:
        print(f"::error::{failure}")
        sys.exit(1)
