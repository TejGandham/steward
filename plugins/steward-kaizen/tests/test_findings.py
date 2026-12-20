"""The five ways in which an earlier tool of this kind misread a repo."""

from helpers import AGENTS, CLAUDE, KaizenTestCase, MARK, SKILL, marker


class EarlierMistakesTests(KaizenTestCase):
    def test_1_placeholder_ids_and_reasons_are_not_evidence(self):
        self.write("a.py", f"# {MARK}(<rule-id>): why\n# {MARK}(<pack>: a rule): why\n"
                           f"# {marker(reason='<reason>')}\n# {marker(reason='...')}\n"
                           f"# {marker(reason='')}\n# {MARK}(bill.2) no colon\n# {MARK}(bill.02): why\n")
        self.start()
        self.assertEqual(self.evidence(), {})
        self.assertEqual(self.left_out(), {"not a rule id": "a.py:1, a.py:2, a.py:7",
                                           "no reason, or a placeholder": "a.py:3, a.py:4, a.py:5, a.py:6"})

    def test_2_prose_that_explains_the_marker_is_not_evidence(self):
        explained = f"Write `{marker()}` at the place.\n\n```python\n# {marker()}\n```\n# {marker()}\n"
        for name in ("README.md", "docs/a.mdx", "b.markdown", "c.rst", "d.adoc", "E.TXT"):
            self.write(name, explained)
        self.start()
        self.assertEqual(self.evidence(), {})
        self.assertEqual(len(self.left_out()["prose, not in an HTML comment"].split(", ")), 18)

    def test_3_generated_copies_count_once_and_show_all_places(self):
        code = f"a = 1\nb = 2\nc = 3\n# {marker()}\nd = 4\n"
        for folder in ("skills", ".agents/skills", "build"):
            self.write(f"{folder}/pay/run.py", code)
        self.commit()
        self.start()
        block = self.evidence()["bill.2"]
        self.assertTrue(block.startswith("1 marker from 1 commit\n"), block)
        for folder in ("skills", ".agents/skills", "build"):
            self.assertIn(f"    {folder}/pay/run.py:4\n", block)

    def test_4_each_marker_is_credited_to_the_commit_that_brought_it(self):
        self.write("a.py", f"# {marker()}\n")
        first = self.commit("Add a")
        self.write("b.py", f"b = 1\n# {marker()}\n")
        second = self.commit("Add b")
        self.write("c.py", "c = 1\n")
        self.commit("Unrelated")
        self.start()
        block = self.evidence()["bill.2"]
        self.assertTrue(block.startswith("2 markers from 2 commits\n"), block)
        self.assertIn(f'origin: {first} 2026-01-01 "Add a"\n    a.py:1\n', block)
        self.assertIn(f'origin: {second} 2026-01-02 "Add b"\n    b.py:2\n', block)

    def test_5_a_rule_weakened_by_an_added_exception_is_noticed(self):
        self.write(CLAUDE, SKILL)
        self.write(AGENTS, SKILL)
        self.start()
        self.edit(CLAUDE, "idempotency key.", "idempotency key. This does not apply to retries.")
        self.check(code=1)
        self.assertIn(f"billing-stack-pack ({CLAUDE}): rule bill.2 was changed", self.err)
        self.assertIn("This does not apply to retries.", self.err)
