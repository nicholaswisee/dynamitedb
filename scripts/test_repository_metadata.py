"""Tooling fixtures, not DBMS behavior scenarios."""

from pathlib import Path
import tempfile
import unittest

from check_repository_metadata import ROOT, hygiene_errors, ownership_errors


class MetadataTests(unittest.TestCase):
    def test_real_ownership_ledger_covers_current_types(self):
        self.assertEqual([], ownership_errors(ROOT))

    def test_rejects_missing_duplicate_unknown_and_malformed_ownership(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "contracts/src/main/java/dynamitedb/contracts/api/Example.java"
            source.parent.mkdir(parents=True)
            source.touch()
            ledger = root / "contracts/owners.tsv"
            for rows, expected in [
                ("", "Missing"),
                ("api/Example.java\tQP1\napi/Example.java\tQP2", "Duplicate"),
                ("api/Example.java\tQP9", "Invalid"),
                ("api/Unknown.java\tQP1", "Invalid"),
                ("no tab", "Invalid"),
            ]:
                ledger.write_text(rows)
                self.assertTrue(any(expected in error for error in ownership_errors(root)))
            ledger.write_text("api/Example.java\tUNASSIGNED\n")
            self.assertEqual([], ownership_errors(root))

    def test_rejects_known_local_and_sensitive_paths_but_allows_examples(self):
        bad = [".env", "a/.env.production", "id_rsa", "a/private.key", "data/db.bin",
               "app/data/file", "app/build/file", ".idea/config", "a/Test.class", "a/__pycache__/b.pyc"]
        self.assertEqual(len(bad), len(hygiene_errors(bad)))
        self.assertEqual([], hygiene_errors([".env.example", "gradle/wrapper/gradle-wrapper.jar", "README.md"]))


if __name__ == "__main__":
    unittest.main()
