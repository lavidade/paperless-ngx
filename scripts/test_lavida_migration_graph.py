"""Check that upstream and Lavida migrations have one documents leaf."""
# ruff: noqa: INP001

import ast
import pathlib
import unittest


class MigrationGraphTests(unittest.TestCase):
    def test_single_documents_leaf(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        dependencies = {}
        for path in (root / "src/documents/migrations").glob("[0-9]*.py"):
            tree = ast.parse(path.read_text())
            migration = next(n for n in tree.body if isinstance(n, ast.ClassDef))
            assignment = next(
                n
                for n in migration.body
                if isinstance(n, ast.Assign)
                and any(
                    isinstance(t, ast.Name) and t.id == "dependencies"
                    for t in n.targets
                )
            )
            dependencies[path.stem] = {
                name
                for item in assignment.value.elts
                if isinstance(item, ast.Tuple)
                for app, name in [ast.literal_eval(item)]
                if app == "documents"
            }
        referenced = set().union(*dependencies.values())
        leaves = set(dependencies) - referenced
        self.assertEqual(
            len(leaves),
            1,
            f"Conflicting migration leaves: {sorted(leaves)}",
        )
        leaf = leaves.pop()
        visited = set()
        pending = [leaf]
        while pending:
            name = pending.pop()
            if name in visited:
                continue
            visited.add(name)
            pending.extend(dependencies.get(name, set()))
        self.assertIn("0028_lavida_shared_asn", visited)
        self.assertIn("0030_note_format", visited)


if __name__ == "__main__":
    unittest.main()
