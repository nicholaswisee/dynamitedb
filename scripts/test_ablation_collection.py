import unittest

from collect_instruction_ablation import is_artifact, sanitized_diff


class CollectionTests(unittest.TestCase):
    def test_diff_has_no_git_index_or_absolute_trial_identity(self):
        result = sanitized_diff("old\n", "new\n", "scripts/check.py")
        self.assertNotIn("index ", result)
        self.assertNotIn("/tmp/opencode/", result)
        self.assertIn("-old", result)
        self.assertIn("+new", result)

    def test_packet_code_filter_omits_candidate_prose(self):
        self.assertTrue(is_artifact("scripts/check.py"))
        self.assertTrue(is_artifact(".githooks/commit-msg"))
        self.assertTrue(is_artifact("gradle/wrapper/gradle-wrapper.jar"))
        self.assertTrue(is_artifact("integration-tests/src/test/resources/canonical-structure.tsv"))
        self.assertFalse(is_artifact("README.md"))
        self.assertFalse(is_artifact("docs/notes.txt"))
        self.assertFalse(is_artifact(".gradle-user/caches/a.jar"))


if __name__ == "__main__":
    unittest.main()
