"""Prepare a reviewable upstream merge; never publish or deploy an image."""
# ruff: noqa: INP001, T201

import argparse
import json
import os
import pathlib
import re
import subprocess

UPSTREAM = "paperless-ngx/paperless-ngx"
WORKFLOWS = (
    "ci-backend.yml",
    "ci-frontend.yml",
    "ci-docs.yml",
    "lavida-update-tests.yml",
)


def release_tag(release):
    tag = release.get("tag_name", "")
    if (
        release.get("draft")
        or release.get("prerelease")
        or not re.fullmatch(
            r"v[0-9]+\.[0-9]+\.[0-9]+",
            tag,
        )
    ):
        msg = "Expected a stable vX.Y.Z upstream release"
        raise ValueError(msg)
    return tag


def run(*args, check=True, env=None):
    result = subprocess.run(args, check=False, text=True, capture_output=True, env=env)
    if check and result.returncode:
        msg = f"Command {args[0]} failed ({result.returncode}): {result.stderr}"
        raise RuntimeError(msg)
    return result


def api(endpoint, *args):
    env = os.environ.copy()
    if "/issues" in endpoint:
        env["GH_TOKEN"] = os.environ["ISSUES_TOKEN"]
    return json.loads(run("gh", "api", endpoint, *args, env=env).stdout)


EXCLUDED_WORKFLOWS = {
    ".github/workflows/" + name
    for name in (
        "ci-docker.yml",
        "ci-release.yml",
        "cleanup-tags.yml",
        "crowdin.yml",
        "project-actions.yml",
        "translate-strings.yml",
        "issue-bot.yml",
        "pr-bot.yml",
        "repo-maintenance.yml",
    )
}
EXCLUDED_WORKFLOWS.update(
    {
        ".github/dependabot.yml",
        ".github/labeler.yml",
        ".github/release-drafter.yml",
        "crowdin.yml",
    },
)


def excluded_workflow(path, base):
    return (
        path in EXCLUDED_WORKFLOWS
        and run(
            "git",
            "cat-file",
            "-e",
            f"{base}:{path}",
            check=False,
        ).returncode
        != 0
    )


def prepare_merge(tag, upstream_url, base="HEAD"):
    """Return unchanged/merged/conflict without pushing or executing merged code."""
    run("git", "fetch", "--no-tags", upstream_url, f"refs/tags/{tag}")
    commit = run("git", "rev-parse", "FETCH_HEAD^{commit}").stdout.strip()
    if (
        run("git", "merge-base", "--is-ancestor", commit, base, check=False).returncode
        == 0
    ):
        return "unchanged", commit
    run("git", "switch", "-c", f"automation/upstream-{tag}", base)
    result = run("git", "merge", "--no-ff", "--no-edit", commit, check=False)
    if result.returncode:
        conflicts = run("git", "diff", "--name-only", "--diff-filter=U").stdout
        if conflicts and all(
            excluded_workflow(path, base) for path in conflicts.splitlines()
        ):
            run("git", "rm", "--", *conflicts.splitlines())
            run("git", "commit", "--no-edit")
            return "merged", commit
        if not conflicts:
            raise RuntimeError(result.stderr)
        run("git", "merge", "--abort")
        return "conflict", conflicts.strip()
    return "merged", commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    repo = os.environ.get("GITHUB_REPOSITORY", "lavidade/paperless-ngx")
    if repo != "lavidade/paperless-ngx":
        msg = "Updater is restricted to lavidade/paperless-ngx"
        raise ValueError(msg)
    tag = release_tag(api(f"repos/{UPSTREAM}/releases/latest"))
    branch = f"automation/upstream-{tag}"
    base = api(f"repos/{repo}")["default_branch"]
    run("git", "fetch", "origin", base)
    base_ref = f"origin/{base}"
    # Detect already integrated versions using ancestry, not a mutable marker file.
    run(
        "git",
        "fetch",
        "--no-tags",
        f"https://github.com/{UPSTREAM}.git",
        f"refs/tags/{tag}",
    )
    commit = run("git", "rev-parse", "FETCH_HEAD^{commit}").stdout.strip()
    if (
        run(
            "git",
            "merge-base",
            "--is-ancestor",
            commit,
            base_ref,
            check=False,
        ).returncode
        == 0
    ):
        print(f"Up to date: {tag} is already integrated.")
        return
    print(f"New upstream release: {tag} ({commit})")
    if args.check_only:
        return
    pulls = api(
        f"repos/{repo}/pulls?state=all&head=lavidade:{branch}&base={base}&per_page=100",
    )
    if pulls:
        # Do not recreate rejected PRs or overwrite branches being repaired by a human.
        print(f"Existing update PR: {pulls[0]['html_url']}")
        if pulls[0]["state"] == "open":
            dispatch_checks(repo, branch)
        return
    run("git", "config", "user.name", "github-actions[bot]")
    run(
        "git",
        "config",
        "user.email",
        "41898282+github-actions[bot]@users.noreply.github.com",
    )
    status, detail = prepare_merge(tag, f"https://github.com/{UPSTREAM}.git", base_ref)
    if status == "conflict":
        title = f"Upstream {tag}: merge conflict"
        issues = api(
            f"repos/{repo}/issues?state=all&creator=github-actions%5Bbot%5D&per_page=100",
        )
        if not any(issue["title"] == title for issue in issues):
            api(
                f"repos/{repo}/issues",
                "-f",
                f"title={title}",
                "-f",
                f"body=Automatic merge stopped. No code was pushed.\n\nConflicting files:\n```\n{detail}\n```\n\nhttps://github.com/{UPSTREAM}/releases/tag/{tag}",
            )
        msg = f"Merge conflict for {tag}: {detail}"
        raise RuntimeError(msg)
    run("git", "push", "origin", f"HEAD:refs/heads/{branch}")
    body = (
        f"Merges official release [{tag}](https://github.com/{UPSTREAM}/releases/tag/{tag}) "
        f"at `{detail}` while retaining Lavida changes.\n\n"
        "Review shared-ASN behavior, migrations and CI before merging. "
        "No auto-merge, stable publication or production deployment.\n\n"
        "Full CI is explicitly dispatched to ensure release coverage; built-in tokens "
        "do not trigger ordinary push/pull_request workflows."
    )
    pull = api(
        f"repos/{repo}/pulls",
        "-f",
        f"title=chore: update Paperless-ngx to {tag}",
        "-f",
        f"head={branch}",
        "-f",
        f"base={base}",
        "-f",
        f"body={body}",
        "-F",
        "draft=false",
        "-F",
        "maintainer_can_modify=true",
    )
    print(f"Update PR: {pull['html_url']}")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            summary.write(f"Update PR: {pull['html_url']}\n")
    dispatch_checks(repo, branch)


def dispatch_checks(repo, branch):
    for workflow in WORKFLOWS:
        existing = api(
            f"repos/{repo}/actions/workflows/{workflow}/runs?branch={branch}&event=workflow_dispatch&per_page=1",
        )
        if existing["total_count"]:
            continue
        run("gh", "workflow", "run", workflow, "--repo", repo, "--ref", branch)
        print(f"Dispatched {workflow} on {branch}")


if __name__ == "__main__":
    main()
