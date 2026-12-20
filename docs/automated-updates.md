# Automated upstream update checks

`Daily upstream update` checks the latest stable release of
`paperless-ngx/paperless-ngx` daily at **02:17 Europe/Berlin (German local time)**. GitHub may delay scheduled
runs. It can also be started manually; `check_only` detects without writing.

When a release is not already an ancestor of `main`, the workflow merges its
exact tag into `automation/upstream-vX.Y.Z` and opens a reviewable PR. It does
not rebase, force-push, auto-merge, publish an image or access production.
Existing PRs, including rejected ones, are not recreated or overwritten.

Conflicts abort the merge, create a deduplicated issue and fail the run. No
partial merge is pushed. Resolve conflicts manually, preserving the shared-ASN
customization and upstream application behavior.

The updater explicitly dispatches full backend, frontend and documentation CI,
plus the isolated Lavida regression suite. This avoids GitHub's suppression of
ordinary push/PR triggers for changes made with `GITHUB_TOKEN`. Existing dispatch
runs are not duplicated on each daily check. After a manual branch repair,
regular push CI runs; the Lavida tests can also be dispatched manually.

The updater requires the Actions repository secret `PAPERLESS_UPSTREAM_TOKEN`:
a fine-grained PAT restricted to this repository with Contents, Workflows,
Pull requests and Actions set to Read and write. Workflow-file changes cannot
be pushed with the built-in token. Store and rotate the PAT securely before
expiry; never commit it. The built-in token handles conflict issues separately.
PAT pushes/PRs also trigger ordinary CI; explicit dispatches retain full coverage. The updater does not execute merged application code in
its write-permission job; dispatched test jobs have read-only permissions.

After reviewing the PR and its tests, merge with a **merge commit**, not squash
or rebase, to preserve upstream ancestry. After all seven push CI workflows pass for the exact current `main` commit,
`Build Lavida candidate` checks on main pushes and once daily at **05:41 UTC**
(06:41 CET / 07:41 CEST). Manual dispatch remains available. If source CI is
still running on the initial push, publication may wait until the next daily
check; GitHub may delay scheduled runs.
Once all CI is successful, it automatically builds linux/amd64 only (x86-64), exercises the
amd64 image against an ephemeral PostgreSQL database and publishes the GitHub
release plus the exact tested manifest as `X.Y.Z-lavida` (first edition), then `X.Y.Z-lavida.2`, `.3`, etc. and `latest`.
The upstream version comes from `pyproject.toml`. A manual dispatch with
`rebuild=true` requests the next edition; failed build attempts do not consume
an edition. Historical `.1` tags remain valid and count as first editions. Already published versions are skipped;
immutable tags are never overwritten. The manual promotion workflow remains
available for explicitly reviewed recovery. A partial failed publication must
be investigated, not overwritten. Production deployment is never triggered.
Image build and publication use only the built-in token; the updater PAT is not
passed to these jobs. No production access is involved.
BuildKit uses a GitHub Actions layer cache scoped to `lavida-amd64`; the first
build fills it and later builds reuse unchanged layers. No QEMU or ARM build
is used. Existing historical multiarch image tags remain untouched.

GitHub automatically disables scheduled workflows in public repositories after
60 days without repository activity. Check the Actions page if updates stop;
re-enable the workflow there if necessary.

Local regression commands:

```sh
python scripts/test_upstream_update.py
python scripts/test_lavida_asn.py
python scripts/test_lavida_build.py
python scripts/test_publish_lavida.py
```

## Untagged build intermediates

The build pushes its intermediate OCI index by digest only, without creating
`candidate-...` tags. The actual image is pulled, smoke-tested and promoted by
that exact digest. Only successful publication adds the immutable version tag
and `latest`. No package version is deleted, and historical candidate/release
tags are untouched. Failed builds may leave untagged intermediates; never
bulk-delete untagged manifests because release indexes may reference them.
