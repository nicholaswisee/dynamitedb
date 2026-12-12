"""Tests for repository-level component boundary enforcement."""

from pathlib import Path
import tempfile
import unittest

from check_component_boundaries import translate_unicode_escapes, violations


class ComponentBoundaryTests(unittest.TestCase):
    def test_java_unicode_escape_eligibility_and_non_recursive_translation(self):
        for source, expected in [
            (r"\u0061", "a"), (r"\uuuu0061", "a"),
            (r"\\u0061", r"\\u0061"), (r"\\\u0061", "\\\\a"),
            (r"\u005c\u0061", "\\a"), (r"\u005cu0061", r"\u0061"),
        ]:
            self.assertEqual(expected, translate_unicode_escapes(source))

    def test_unicode_packages_and_comment_line_endings_cannot_hide_references(self):
        self.write("query-processor", "Escaped.java", r"import dynamitedb.\u0073m.Example;")
        self.write("contracts", "Comment.java", r"// comment\u000a import dynamitedb.frm.Example;")
        self.assertEqual(2, len(violations(self.root)))

    def test_raw_and_escaped_cr_end_line_comments_like_lf(self):
        for ending in ("\r", "\n", "\r\n", r"\u000d", r"\u000a"):
            self.write("query-processor", "Ending.java", "// comment" + ending + "import dynamitedb.sm.Example;")
            self.assertEqual(1, len(violations(self.root)), repr(ending))

    def test_ineligible_escaped_line_ending_does_not_end_a_comment(self):
        self.write("query-processor", "Comment.java", r"// \\u000a dynamitedb.sm.Example")
        self.assertEqual([], violations(self.root))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="repository-rules-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, module, name, content):
        source = self.root / module / "src/main/java" / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(content, encoding="utf-8")

    def test_allows_contracts_and_same_component_references(self):
        self.write(
            "query-processor",
            "Example.java",
            """package dynamitedb.qp;
import dynamitedb.contracts.SomeContract;
import dynamitedb.qp.internal.Helper;
class Example { String doc = \"dynamitedb.sm.NotAReference\"; }
// dynamitedb.frm.CommentOnly
""",
        )
        self.assertEqual([], violations(self.root))

    def test_rejects_imports_fully_qualified_types_and_app_references(self):
        self.write(
            "query-processor",
            "Imports.java",
            "import dynamitedb.sm.StorageThing; class Imports {}",
        )
        self.write(
            "query-optimizer",
            "Qualified.java",
            "class Qualified { dynamitedb.ccm.Manager manager; }",
        )
        self.write(
            "storage-manager",
            "Composition.java",
            "class Composition { dynamitedb.app.Runtime runtime; }",
        )
        errors = violations(self.root)
        self.assertEqual(3, len(errors))
        self.assertIn("dynamitedb.sm", errors[0])
        self.assertIn("dynamitedb.ccm", errors[1])
        self.assertIn("dynamitedb.app", errors[2])

    def test_rejects_whitespace_dotted_and_static_import_references(self):
        self.write(
            "query-processor",
            "Whitespace.java",
            "import static dynamitedb . sm . StorageThing.VALUE; class Example {}",
        )
        self.write(
            "storage-manager",
            "Qualified.java",
            "class Qualified { dynamitedb . ccm . Manager manager; }",
        )
        self.assertEqual(2, len(violations(self.root)))

    def test_allows_app_and_integration_composition(self):
        self.write("app", "Composition.java", "import dynamitedb.qp.Service;")
        self.write("integration-tests", "Graph.java", "class Graph { dynamitedb.frm.Service s; }")
        self.assertEqual([], violations(self.root))

    def test_rejects_static_import_and_whitespace_around_dots(self):
        self.write(
            "query-processor",
            "Whitespace.java",
            "import static dynamitedb . sm . StorageThing . VALUE; "
            "class Whitespace { dynamitedb . frm . Manager manager; }",
        )
        errors = violations(self.root)
        self.assertEqual(2, len(errors))
        self.assertIn("dynamitedb.sm", errors[0])
        self.assertIn("dynamitedb.frm", errors[1])

    def test_rejects_commented_names_and_contracts_back_edges(self):
        self.write(
            "contracts", "BackEdge.java",
            "class BackEdge { dynamitedb /* comment */ . sm . Example value; }",
        )
        self.assertEqual(1, len(violations(self.root)))

    def test_ignores_comments_and_text_blocks(self):
        self.write(
            "query-processor", "Documented.java",
            '/* dynamitedb.sm.Example */ class Documented { String text = """\n'
            'dynamitedb.frm.Example "quoted"\n"""; }',
        )
        self.assertEqual([], violations(self.root))

    def test_checks_only_implementation_production_sources(self):
        test_source = self.root / "query-processor/src/test/java/TestOnly.java"
        test_source.parent.mkdir(parents=True, exist_ok=True)
        test_source.write_text(
            "class TestOnly { dynamitedb.sm.TestOnly value; }", encoding="utf-8"
        )
        self.write(
            "integration-tests",
            "Composition.java",
            "class Composition { dynamitedb.qp.Service service; }",
        )
        self.write(
            "query-processor",
            "Nested.java",
            "class Nested { dynamitedb . contracts . Port port; "
            "dynamitedb . qp . Internal own; }",
        )
        self.assertEqual([], violations(self.root))


if __name__ == "__main__":
    unittest.main()
