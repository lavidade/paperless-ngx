"""Exercise the daily updater against real, disposable Git repositories."""
# ruff: noqa: INP001

import importlib.util
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = pathlib.Path(__file__).with_name("update_upstream.py")


def updater():
    spec = importlib.util.spec_from_file_location("updater", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UpstreamUpdateTests(unittest.TestCase):
    def test_conflict_issues_use_builtin_token(self):
        module = updater()
        environment = {"GH_TOKEN": "update-token", "ISSUES_TOKEN": "builtin-token"}
        result = subprocess.CompletedProcess([], 0, "[]")
        with (
            patch.dict(os.environ, environment),
            patch.object(module, "run", return_value=result) as command,
        ):
            module.api("repos/lavidade/paperless-ngx/issues?state=all")
            actual = command.call_args.kwargs["env"]["GH_TOKEN"]
            self.assertEqual(actual, "builtin-token")

    def test_command_error_keeps_stderr(self):
        module = updater()
        with self.assertRaises(RuntimeError) as error:
            module.run("git", "definitely-not-a-command")
        self.assertIn("not a git command", str(error.exception))

    def test_release_validation(self):
        module = updater()
        self.assertEqual(module.release_tag({"tag_name": "v3.5.1"}), "v3.5.1")
        for release in [
            {"tag_name": "v3.6.0-rc1"},
            {"tag_name": "v3.6.0", "prerelease": True},
            {"tag_name": "v3.6.0", "draft": True},
            {"tag_name": "--upload-pack=bad"},
        ]:
            with self.subTest(release=release), self.assertRaises(ValueError):
                module.release_tag(release)

    def test_real_merge_preserves_asn_and_aborts_conflict(self):
        module = updater()
        previous = pathlib.Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            upstream = root / "upstream"
            fork = root / "fork"
            subprocess.run(
                ["git", "init", "-b", "main", str(upstream)],
                check=True,
                capture_output=True,
            )

            def git(*args, cwd=upstream):
                return subprocess.run(
                    ["git", "-C", str(cwd), *args],
                    check=True,
                    capture_output=True,
                    text=True,
                )

            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            (upstream / "asn").write_text("unique\n")
            (upstream / "version").write_text("old\n")
            git("add", ".")
            git("commit", "-m", "initial")
            git("tag", "v1.0.0")
            git("clone", str(upstream), str(fork))
            git("config", "user.name", "Test", cwd=fork)
            git("config", "user.email", "test@example.invalid", cwd=fork)
            (fork / "asn").write_text("shared\n")
            git("commit", "-am", "shared ASN", cwd=fork)
            (upstream / "version").write_text("new\n")
            git("commit", "-am", "release")
            git("tag", "v1.1.0")
            os.chdir(fork)
            try:
                self.assertEqual(
                    module.prepare_merge("v1.0.0", str(upstream))[0],
                    "unchanged",
                )
                self.assertEqual(
                    module.prepare_merge("v1.1.0", str(upstream))[0],
                    "merged",
                )
                self.assertEqual((fork / "asn").read_text(), "shared\n")
                self.assertEqual((fork / "version").read_text(), "new\n")
                self.assertEqual(
                    module.prepare_merge("v1.1.0", str(upstream))[0],
                    "unchanged",
                )
                (upstream / "asn").write_text("different upstream rule\n")
                git("commit", "-am", "conflicting release")
                git("tag", "v1.2.0")
                before = git("rev-parse", "HEAD", cwd=fork).stdout
                status, files = module.prepare_merge("v1.2.0", str(upstream))
                self.assertEqual(status, "conflict")
                self.assertEqual(files, "asn")
                self.assertEqual(git("rev-parse", "HEAD", cwd=fork).stdout, before)
                self.assertFalse((fork / ".git/MERGE_HEAD").exists())
                self.assertEqual(git("status", "--porcelain", cwd=fork).stdout, "")
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
