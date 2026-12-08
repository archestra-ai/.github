# Terraform Release Age

Reject Terraform and OpenTofu provider versions locked less than seven days
after they were published. The action compares the checked-out
`.terraform.lock.hcl` files with a trusted base commit, fetching that commit from
the consumer's `origin`, then runs the bundled Python checker. The organization's
supply-chain policy workflow already runs it for every repository; use the
action directly only to run it earlier in your own CI.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    persist-credentials: false
- uses: archestra-ai/.github/actions/terraform-release-age@<full-reviewed-commit-sha>
  with:
    base-sha: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
    lockfiles: |
      gcp/.terraform.lock.hcl
```

Pin the action to a reviewed full commit SHA. An absent or invalid base SHA
fails the check. The runner needs Bash, Git, Python 3.11 or newer, and network
access to `origin`, `registry.terraform.io` and `api.opentofu.org`. No Terraform
binary or Python packages are required.

- Versions already in the base lock file pass without a lookup.
- Publication dates come from the Terraform Registry
  (`/v2/providers/<namespace>/<name>?include=provider-versions`) or the OpenTofu
  Registry. Providers from any other registry, registry errors and missing
  metadata fail closed.
- Providers in the `archestra-ai` namespace are ours: we build, sign and
  publish them, so they are not age-checked.
- Rerun CI once a blocked version is seven days old. There is no bypass input.

### Temporary security exceptions

When a provider security fix cannot wait seven days, add its exact address and
version to `SECURITY_RELEASE_AGE_EXCEPTIONS` in the checker, with a comment
naming the advisory and an expiry seven days after publication. That needs a
reviewed change here and a new pin in the organization ruleset, so no consumer
can grant itself one. There are no exceptions at present.

## Local Use

From the consumer repository, with its target branch fetched:

```sh
python3 /path/to/org-github/actions/terraform-release-age/check-terraform-release-age.py \
  --base-ref origin/main --all-lockfiles
```

Run the tests from this repository with:

```sh
python3 tests/run_python_tests.py actions/terraform-release-age
```
