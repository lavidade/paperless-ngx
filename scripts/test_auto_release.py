"""Contracts for the GitHub-only release chain."""
# ruff: noqa: INP001

import pathlib
import unittest

import auto_release


class AutoReleaseTests(unittest.TestCase):
    def test_requires_latest_success_for_every_workflow_on_exact_revision(self):
        revision = "a" * 40
        runs = [
            {
                "id": index,
                "name": name,
                "head_sha": revision,
                "event": "push",
                "conclusion": "success",
            }
            for index, name in enumerate(sorted(auto_release.REQUIRED), 1)
        ]
        self.assertTrue(auto_release.ready(runs, revision))
        self.assertFalse(auto_release.ready(runs[:-1], revision))
        self.assertFalse(auto_release.ready(runs, "b" * 40))
        pending = dict(runs[0], id=100, conclusion=None)
        self.assertFalse(auto_release.ready([*runs, pending], revision))
        failed = dict(pending, conclusion="failure")
        self.assertFalse(auto_release.ready([*runs, failed], revision))
        pr = dict(pending, event="pull_request", conclusion="success")
        self.assertFalse(auto_release.ready([*runs[1:], pr], revision))

    def test_release_numbering_and_same_revision_skip(self):
        select = auto_release.select_version
        self.assertEqual(select("3.5.1", [], "a" * 40, rebuild=False), "3.5.1-lavida")
        releases = [
            {
                "tag_name": "v3.5.1-lavida",
                "body": "Source revision: `" + "a" * 40 + "`",
            },
        ]
        self.assertIsNone(select("3.5.1", releases, "a" * 40, rebuild=False))
        self.assertIsNone(select("3.5.1", releases, "b" * 40, rebuild=False))
        self.assertEqual(
            select("3.5.1", releases, "b" * 40, rebuild=True),
            "3.5.1-lavida.2",
        )
        releases[0]["tag_name"] = "v3.5.1-lavida.1"
        self.assertEqual(
            select("3.5.1", releases, "b" * 40, rebuild=True),
            "3.5.1-lavida.2",
        )

    def test_release_follows_ci_and_smoke(self):
        workflow = pathlib.Path(".github/workflows/lavida-build.yml").read_text()
        self.assertNotIn("workflow_run", workflow)
        self.assertIn("schedule:", workflow)
        self.assertIn("branches: [main]", workflow)
        self.assertIn("scripts/auto_release.py preflight", workflow)
        self.assertIn("scripts/auto_release.py publish", workflow)
        self.assertLess(
            workflow.index("Smoke test actual candidate image"),
            workflow.index("scripts/auto_release.py publish"),
        )
        self.assertIn("contents: write", workflow)
        self.assertIn("SOURCE_REVISION: ${{ github.sha }}", workflow)


if __name__ == "__main__":
    unittest.main()
