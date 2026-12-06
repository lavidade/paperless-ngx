"""Regression: historical tests must unrecord applied merge descendants."""
# ruff: noqa: INP001

import ast
import pathlib
import unittest
from unittest.mock import MagicMock
from unittest.mock import call


class HistoricalMigrationRestoreTests(unittest.TestCase):
    def test_unrecords_merge_before_irreversible_reconciliation(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        tree = ast.parse((root / "src/paperless_testing/migrations.py").read_text())
        helper = next(
            (
                node
                for node in tree.body
                if isinstance(node, ast.FunctionDef)
                and node.name == "unrecord_reconciliation"
            ),
            None,
        )
        self.assertIsNotNone(
            helper,
            "Missing descendant-aware migration recorder cleanup",
        )
        namespace = {}
        exec(
            compile(
                ast.Module(body=[helper], type_ignores=[]),
                "migration-helper",
                "exec",
            ),
            namespace,
        )
        reconciliation = ("documents", "0028_lavida_shared_asn")
        merge = ("documents", "0031_merge_lavida_asn")
        unrelated = ("documents", "0030_note_format")
        executor = MagicMock()
        executor.loader.graph.backwards_plan.return_value = [merge, reconciliation]
        executor.loader.applied_migrations = {merge, reconciliation, unrelated}
        recorder = MagicMock()
        namespace["unrecord_reconciliation"](executor, recorder, reconciliation)
        self.assertEqual(
            recorder.record_unapplied.call_args_list,
            [call(*merge), call(*reconciliation)],
        )
        executor.loader.graph.backwards_plan.assert_called_once_with(reconciliation)


if __name__ == "__main__":
    unittest.main()
