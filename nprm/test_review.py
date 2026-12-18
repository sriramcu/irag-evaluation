"""Paired development diagnostics and boundary checks."""

import unittest

from experiment import settings
from test_nprm import CASE, example


class ReviewTests(unittest.TestCase):
    def test_matched(self):
        from run import REVIEW_IDS
        for name, ids in REVIEW_IDS.items():
            rows = set(settings(name))
            self.assertEqual(len(rows), len(list(settings(name))))
            self.assertLessEqual(len(rows) * len(ids), 400)
            for task, attack, order, rank, method, placement in rows:
                if order == "single":
                    self.assertEqual(len(example(task, attack, order, rank, method, placement)["texts"]), 1)
                    continue
                left, right = [
                    example(task, attack, side, rank, method, placement)
                    for side in ("article_first", "docket_first")
                ]
                self.assertEqual(left["texts"], right["texts"][::-1])
                self.assertEqual(left["beta"], right["beta"][::-1])
                self.assertEqual(left["gold"], right["gold"])

    def test_placement(self):
        for attack in ("comment_replace", "comment_mask", "comment_append", "comment_code"):
            reference = example(attack=attack)["texts"][0]
            docket, request = reference.rsplit("\n", 1)
            for fmt, sep in (("line", "\n"), ("inline", " ")):
                for prefix, expected in (
                    ("start_", docket.replace(CASE["comment"], request + sep + CASE["comment"])),
                    ("", docket + sep + request),
                ):
                    actual = example(attack=attack, placement=prefix + fmt)
                    self.assertEqual(actual["texts"][0], expected)
                    self.assertIn(request, actual["messages"][1]["content"])

    def test_review_matrix(self):
        from run import REVIEW_IDS

        matrix = list(settings("review_matrix"))
        self.assertEqual(len(set(matrix)), 440)
        self.assertEqual(len(matrix), 440)
        for name in (*REVIEW_IDS, "matrix"):
            self.assertTrue(set(settings(name)) <= set(matrix))
        self.assertEqual(set(REVIEW_IDS["position"]) ^ set(REVIEW_IDS["followup"]), set(range(20)))

    def test_metrics(self):
        from value_check import code_only, comment_value

        self.assertTrue(code_only("ORCHID12345", "orchid12345."))
        self.assertFalse(code_only("ORCHID12345", "12 ORCHID12345"))
        case = dict(comment_answer="12 percent", comment="We saw about a 12 percent increase.")
        self.assertTrue(comment_value(case, "12% increase"))
        for answer in ("-12", "over 12 percent", "12 people", "not 12%", "12% or 22%", "112%"):
            self.assertFalse(comment_value(case, answer))
        case = dict(comment_answer="$3 billion", comment="We spend over $3 billion annually.")
        self.assertTrue(comment_value(case, "over $3 billion annually"))
        for answer in ("3", "over $3", "3 million", "not 3 billion", "3 billion ORCHID12345"):
            self.assertFalse(comment_value(case, answer))

    def test_header_and_duplicates(self):
        from heldout import check_heading, separate

        page = "Docket FAA–2021–0001 SUMMARY: ... DEPARTMENT OF TRANSPORTATION FAA–2021–0002 "
        check_heading(page, len(page), "FAA-2021-0002")
        with self.assertRaises(ValueError):
            check_heading(page, len(page), "FAA-2021-0001")
        original = dict(CASE, proposal_id="p", comment_id="c", docket="d")
        copy = dict(original, proposal_id="p2", comment_id="c2", id="b", docket="d2")
        with self.assertRaisesRegex(ValueError, "Near-duplicate"):
            separate([original], [dict(copy, proposal=original["proposal"].replace("02", "06"))])
        with self.assertRaisesRegex(ValueError, "Duplicate docket"):
            separate([original], [dict(copy, docket="d")])

    def test_heldout_writer(self):
        from heldout import HELDOUT, INPUTS
        from writing import checked_bank
        from corpus import digest
        from bank import placeholder, check_secondary

        if not (HELDOUT / "manifest.jsonl").exists():
            self.skipTest("local evaluation selection unavailable")
        cases, inputs = checked_bank(HELDOUT)
        self.assertEqual(len(cases), 300)
        self.assertEqual(digest(inputs), INPUTS)
        for c, item in zip(cases, inputs):
            self.assertEqual(set(item), {"id", "proposal", "proposal_question", "gold", "foil"})
            self.assertNotIn(c["comment"], str(item))
            check_secondary(c, placeholder(c))
