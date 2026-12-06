"""Regression: historical tests must unrecord applied merge descendants."""
# ruff: noqa: INP001

import importlib.util
import pathlib
import unittest
from unittest.mock import MagicMock
from unittest.mock import call


class HistoricalMigrationRestoreTests(unittest.TestCase):
    def test_unrecords_merge_before_irreversible_reconciliation(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location(
            "migration_helpers",
            root / "src/paperless_testing/migrations.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        reconciliation = ("documents", "0028_lavida_shared_asn")
        merge = ("documents", "0031_merge_lavida_asn")
        unrelated = ("documents", "0030_note_format")
        executor = MagicMock()
        executor.loader.graph.backwards_plan.return_value = [merge, reconciliation]
        executor.loader.applied_migrations = {merge, reconciliation, unrelated}
        recorder = MagicMock()
        module.unrecord_reconciliation(executor, recorder, reconciliation)
        self.assertEqual(
            recorder.record_unapplied.call_args_list,
            [call(*merge), call(*reconciliation)],
        )
        executor.loader.graph.backwards_plan.assert_called_once_with(reconciliation)


if __name__ == "__main__":
    unittest.main()
