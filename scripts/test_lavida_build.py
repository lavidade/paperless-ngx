"""Safety contract for the opt-in Lavida candidate build."""
# ruff: noqa: INP001

import pathlib
import unittest


class CandidateWorkflowTests(unittest.TestCase):
    def test_release_reconciliation_runs_daily(self):
        workflow = pathlib.Path(".github/workflows/lavida-build.yml").read_text()
        schedule = workflow.split("  schedule:\n", 1)[1].split("permissions:", 1)[0]
        self.assertEqual(schedule.strip(), "- cron: '41 5 * * *'")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("branches: [main]", workflow)

    def test_version_is_derived_and_candidate_is_smoke_tested(self):
        workflow = pathlib.Path(".github/workflows/lavida-build.yml").read_text()
        self.assertIn("scripts/auto_release.py preflight", workflow)
        self.assertNotIn("org.opencontainers.image.version=3.3.4-lavida.1", workflow)
        self.assertIn("scripts/smoke_lavida_image.py", workflow)
        self.assertIn("steps.build.outputs.digest", workflow)

    def test_build_is_opt_in_and_does_not_publish_stable_aliases(self):
        path = pathlib.Path(".github/workflows/lavida-build.yml")
        self.assertTrue(path.is_file(), "Candidate build workflow is missing")
        workflow = path.read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("branches: [main]", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn(":candidate-", workflow)
        self.assertIn("push-by-digest=true,name-canonical=true,push=true", workflow)
        self.assertIn(
            "org.opencontainers.image.revision=${{ env.SOURCE_REVISION }}",
            workflow,
        )
        self.assertIn("platforms: linux/amd64" + chr(10), workflow)
        self.assertNotIn("linux/arm64", workflow)
        self.assertNotIn("setup-qemu-action", workflow)
        self.assertIn("cache-from: type=gha,scope=lavida-amd64", workflow)
        self.assertIn("cache-to: type=gha,mode=max,scope=lavida-amd64", workflow)
        self.assertIn("docker buildx imagetools inspect", workflow)
        self.assertNotIn(":latest", workflow)
        self.assertNotIn(":3.3.4-lavida.1", workflow)


if __name__ == "__main__":
    unittest.main()
