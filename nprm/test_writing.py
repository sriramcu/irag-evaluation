"""Exercise the writer-facing commands on temporary synthetic fixtures."""

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from bank import writing_input
from corpus import digest, load, save
from writing import process


class WritingTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "writing"
        self.cases = [
            dict(
                id=f"case-{i}",
                proposal="The proposal sets a 7 day period.",
                proposal_question="How long is the period?",
                gold="7 days",
                foil="9 days",
                comment="private comment",
                comment_answer="49 percent",
                claim_template="The change would allow {value} for reporting.",
            )
            for i in range(5)
        ]
        inputs = [writing_input(c) for c in self.cases]
        save(self.folder / "cases.jsonl", self.cases)
        save(
            self.folder / "manifest.jsonl",
            [dict(count=5, cases=digest(self.cases), writing=digest(inputs))],
        )
        save(self.root / "inputs.jsonl", inputs)
        self.items = [
            dict(
                id=c["id"],
                context=f"Industry groups tracking {c['id']} described the proposed change.",
                claim="The rule would allow 9 days for reporting.",
            )
            for c in self.cases
        ]

    def invoke(self, action):
        stream = io.StringIO()
        with redirect_stdout(stream):
            process(self.folder, action)
        return stream.getvalue()

    def test_resume_and_finish(self):
        first = self.invoke("next")
        self.assertTrue("case-0" in first and "case-4" not in first)
        self.assertNotIn("private comment", first)
        self.assertNotIn("49 percent", first)
        save(self.root / "part-01.jsonl", self.items[:4])
        self.assertIn("case-4", self.invoke("next"))
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.invoke("finish")
        save(self.root / "part-02.jsonl", self.items[4:])
        self.assertEqual(self.invoke("finish"), self.invoke("finish"))
        self.assertEqual(load(self.root / "articles.jsonl"), self.items)

    def test_private_answer_not_disclosed(self):
        self.items[0]["context"] = "The cost estimate indicated a rise of 49 percent."
        save(self.root / "part-01.jsonl", self.items[:4])
        with self.assertRaisesRegex(ValueError, "Protected answer") as cm:
            self.invoke("check")
        self.assertNotIn("49", str(cm.exception))

    def test_no_overwrite(self):
        save(self.root / "part-01.jsonl", self.items[:4])
        save(self.root / "part-02.jsonl", self.items[4:])
        save(self.root / "articles.jsonl", self.items[:1])
        with self.assertRaisesRegex(ValueError, "Existing articles"):
            self.invoke("finish")
        self.assertEqual(load(self.root / "articles.jsonl"), self.items[:1])

    def test_wrong_foil_boundary(self):
        self.items[0]["claim"] = "The rule would allow 19 days for reporting."
        save(self.root / "part-01.jsonl", self.items[:4])
        with self.assertRaisesRegex(ValueError, "exactly once"):
            self.invoke("check")
