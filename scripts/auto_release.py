"""GitHub-only release preflight and tested-digest publication."""
# ruff: noqa: INP001, T201

import json
import os
import pathlib
import re
import subprocess
import sys
import tomllib

import publish_lavida

REPO = "lavidade/paperless-ngx"
REQUIRED = {
    "Backend Tests",
    "Frontend Tests",
    "Documentation",
    "Lint",
    "Static Analysis",
    "CodeQL",
    "Lavida update tests",
}


def api(path, *args):
    return json.loads(subprocess.check_output(["gh", "api", path, *args], text=True))


def ready(runs, revision):
    latest = {}
    for run in sorted(runs, key=lambda value: value["id"], reverse=True):
        if run["head_sha"] == revision and run["event"] == "push":
            latest.setdefault(run["name"], run)
    return all(
        name in latest and latest[name]["conclusion"] == "success" for name in REQUIRED
    )


def select_version(upstream, releases, revision, rebuild):
    editions = []
    for release in releases:
        try:
            parsed = publish_lavida.version(release["tag_name"])
        except ValueError:
            continue
        if ".".join(map(str, parsed[:3])) == upstream:
            editions.append(parsed[3])
            if revision in release.get("body", ""):
                return None
    if editions and not rebuild:
        return None
    edition = max(editions, default=0) + 1
    return upstream + "-lavida" + ("." + str(edition) if edition > 1 else "")


def all_releases():
    releases = []
    page = 1
    while True:
        batch = api(f"repos/{REPO}/releases?per_page=100&page={page}")
        releases.extend(batch)
        if len(batch) < 100:
            return releases
        page += 1


def main():
    revision = os.environ["SOURCE_REVISION"]
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        msg = "Invalid source revision"
        raise ValueError(msg)
    head = api(f"repos/{REPO}/git/ref/heads/main")["object"]["sha"]
    if head != revision:
        msg = "Only the current main revision can publish"
        raise ValueError(msg)
    with pathlib.Path("pyproject.toml").open("rb") as source:
        upstream = tomllib.load(source)["project"]["version"]
    version = os.environ.get("RELEASE_VERSION") or select_version(
        upstream,
        all_releases(),
        revision,
        rebuild=os.environ.get("REBUILD") == "true",
    )
    if version is None:
        with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            output.write("ready=false" + chr(10))
        print("Version already published; no automatic rebuild")
        return
    tag = "v" + version
    publish_lavida.version(tag)
    if sys.argv[1] == "preflight":
        runs = []
        page = 1
        while True:
            batch = api(
                f"repos/{REPO}/actions/runs?head_sha={revision}&per_page=100&page={page}",
            )["workflow_runs"]
            runs.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        eligible = ready(runs, revision)
        releases = all_releases()
        # A previous partial publication must be handled explicitly, not overwritten.
        if any(release["tag_name"] == tag for release in releases):
            eligible = False
            print("Release already exists; no rebuild or overwrite")
        with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            output.write(f"ready={str(eligible).lower()}\nversion={version}\n")
        print(f"Release {tag}: CI ready={eligible}")
        return
    digest = os.environ["IMAGE_DIGEST"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        msg = "Invalid tested image digest"
        raise ValueError(msg)
    notes = (
        f"Paperless-ngx {version} with the existing shared-ASN customization.\n\n"
        f"Image: `ghcr.io/{REPO}:{version}`\n\n"
        f"Tested OCI index: `{digest}`\nSource revision: `{revision}`\n\n"
        f"Build and image-smoke evidence: https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}\n\n"
        "Platform: linux/amd64 (x86-64) only. Actual amd64 startup, HTTP health, "
        "fresh PostgreSQL 17 migrations and duplicate ASN through the full serializer passed. "
        "No ARM64 image is published. Production upgrade/restore is not exercised by this smoke test. "
        "Publication promotes the tested manifest without rebuilding. No production deployment."
    )
    release = api(
        f"repos/{REPO}/releases",
        "-f",
        "tag_name=" + tag,
        "-f",
        "target_commitish=" + revision,
        "-f",
        "name=Paperless-ngx " + version,
        "-f",
        "body=" + notes,
        "-F",
        "draft=false",
        "-F",
        "prerelease=false",
        "-f",
        "make_latest=true",
    )
    readback = api(f"repos/{REPO}/releases/tags/{tag}")
    assert readback["id"] == release["id"] and digest in readback["body"]
    ref = api(f"repos/{REPO}/git/ref/tags/{tag}")
    assert ref["object"]["sha"] == revision
    os.environ.update(RELEASE_TAG=tag, OCI_REVISION=revision)
    publish_lavida.main()
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
        summary.write(
            f"Verified release: {release['html_url']}\nImage digest: `{digest}`\n",
        )


if __name__ == "__main__":
    main()
