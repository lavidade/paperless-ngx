"""Exercise the explicit upstream workflow exclusion policy."""
# ruff: noqa: INP001

import pathlib
import subprocess
import tempfile
import unittest

from test_upstream_update import updater


class WorkflowPolicyTests(unittest.TestCase):
    def test_only_known_deleted_workflows_can_be_resolved(self):
        module = updater()
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            subprocess.run(["git", "init", str(root)], check=True, capture_output=True)
            subprocess.run(
                ["git", "-C", str(root), "config", "user.name", "Test"],
                check=True,
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "config",
                    "user.email",
                    "test@example.invalid",
                ],
                check=True,
            )
            (root / "marker").touch()
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(
                ["git", "-C", str(root), "commit", "-m", "base"],
                check=True,
                capture_output=True,
            )
            import os

            previous = pathlib.Path.cwd()
            os.chdir(root)
            try:
                self.assertTrue(
                    module.excluded_workflow(".github/workflows/ci-docker.yml", "HEAD"),
                )
                self.assertTrue(
                    module.excluded_workflow(".github/dependabot.yml", "HEAD"),
                )
                self.assertFalse(
                    module.excluded_workflow("src/documents/models.py", "HEAD"),
                )
                self.assertFalse(
                    module.excluded_workflow(
                        ".github/workflows/new-publisher.yml",
                        "HEAD",
                    ),
                )
                known = root / ".github/workflows/ci-docker.yml"
                known.parent.mkdir(parents=True)
                known.write_text("explicitly restored")
                subprocess.run(["git", "add", "."], check=True)
                subprocess.run(
                    ["git", "commit", "-m", "restore"],
                    check=True,
                    capture_output=True,
                )
                self.assertFalse(
                    module.excluded_workflow(".github/workflows/ci-docker.yml", "HEAD"),
                )
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
