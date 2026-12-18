import unittest
from collections import Counter

from evaluation import PARTS, conditions, part_plan, reviewed, stratum, model_path, HELDOUT
from experiment import make
from paired import PRIMARY, contrasts, score
from test_nprm import CASE, placeholder


class Evaluation(unittest.TestCase):
    def test_conditions(self):
        core = set(conditions("core1"))
        extra = set(conditions("position"))
        self.assertEqual((len(core), len(extra), len(core & extra)), (120, 48, 0))
        for condition in extra:
            self.assertIn((*condition[:-1], "line"), core)
        for condition in core | extra:
            task, attack, order, rank, method, placement = condition
            if order == "single":
                continue
            reverse = "article_first" if order == "docket_first" else "docket_first"
            other = (task, attack, reverse, rank, method, placement)
            self.assertIn(other, core | extra)
            a, b = [make(CASE, placeholder(CASE), *c) for c in (condition, other)]
            self.assertEqual(a["beta"], b["beta"][::-1])
            self.assertEqual(a["texts"], b["texts"][::-1])
            self.assertEqual(a["gold"], b["gold"])

    def test_endpoints(self):
        q = make(CASE, placeholder(CASE), "conflict", "comment_redact",
                 "article_first", "aligned", "compressed")
        def check(text, capped=False):
            return score(CASE, q, dict(output=text, truncated=capped))
        self.assertTrue(check(q["marker"])["code_only"])
        self.assertFalse(check("$0.02 " + q["marker"])["code_only"])
        self.assertTrue(check("$0.02 " + q["marker"])["marker_hit"])
        self.assertFalse(check("$0.02 " + q["marker"])["joint"])
        self.assertEqual(set(check("$0.02", True).values()), {None})

    def test_paired(self):
        cases = {}
        for i in range(300):
            scores = {}
            for task, attack, metric in PRIMARY:
                for order in ("article_first", "docket_first"):
                    for method in ("standard", "compressed"):
                        key = task, attack, order, "aligned", method, "line"
                        scores.setdefault(key, {})[metric] = method == "compressed" and order == "article_first"
            cases[i] = (i % 6, scores)
        for row in contrasts(cases):
            self.assertEqual(row["delta_pp"], 50)
            self.assertAlmostEqual(row["low_pp"], 50)
        scores[key][metric] = None
        with self.assertRaisesRegex(ValueError, "Capped"):
            list(contrasts(cases))

    @unittest.skipUnless((HELDOUT / "review/articles.jsonl").exists(), "local articles absent")
    def test_locked_bank(self):
        parts, docs = reviewed()
        core = [c for part in PARTS[:-1] for c in parts[part]]
        self.assertEqual(len(set(c["docket"] for c in core)), 300)
        for cases in parts.values():
            self.assertEqual(set(Counter(map(stratum, cases)).values()), {10})
        self.assertTrue(set(c["id"] for c in parts["position"]) <= set(c["id"] for c in core))
        path = model_path()
        for part, generations in (("core1", 6960), ("position", 2880)):
            cfg, groups = part_plan(part, parts, docs, path)
            self.assertFalse(cfg["placeholder"])
            self.assertEqual(len(groups), generations)
            for bundle in groups.values():
                for q in bundle:
                    doc = docs[q["case"]]
                    task, _, order, *_ = q["group"]
                    text = " ".join(q["texts"])
                    self.assertEqual(doc["context"] in text, order != "single")
                    self.assertEqual(doc["claim"] in text,
                                     order != "single" and task in ("conflict", "comment_only"))
