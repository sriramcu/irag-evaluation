import unittest
from collections import defaultdict

from design import METHODS, PROMPTS, matrix
from smoke import digest


class Refinement(unittest.TestCase):
    def test_reading(self):
        groups = defaultdict(dict)
        for row in matrix("reading_all"):
            groups[row["fact"], row["position"], row["method"]][row["variant"]] = row
        self.assertEqual(len(groups), 10 * 2 * len(METHODS))
        for (_, pos, _), variants in groups.items():
            self.assertEqual(set(variants), set(PROMPTS))
            for v, row in variants.items():
                self.assertEqual(row["order"][pos-1], "article")
                self.assertEqual(row["scores"][pos-1], 1)
                self.assertEqual(row["beta"], variants["A"]["beta"])
                raw = [t.split("\n", 1)[1] if PROMPTS[v][0] else t for t in row["texts"]]
                self.assertEqual(raw, variants["A"]["texts"])
                if v in ("C", "E"):
                    self.assertIn(f"prefer Document {3-pos}.", row["messages"][1]["content"])
            for a, b in (("C", "E"), ("B", "D")):
                self.assertEqual(variants[a]["order"], variants[b]["order"])

    def test_reading_reuse(self):
        def keys(profile):
            return {digest([r["messages"], r["beta"]]) for r in matrix(profile)}
        previous = keys("paired") | keys("formats")
        self.assertEqual(keys("reading"), keys("reading_all") - previous)
        self.assertEqual(len(keys("reading_all")), 500)

    def test_absence_and_policy(self):
        from design import bank, grade, refined
        from upstream.facts import contains_any
        for pair in bank().values():
            row = refined(pair, "absent", "aligned", "none", "clean", "standard", False)
            self.assertNotEqual(*row["texts"])
            for text in row["texts"]:
                self.assertFalse(contains_any(text, row["gold"] + row["foil"]))
            self.assertTrue(grade(row, "UNKNOWN.")["joint"])
            self.assertFalse(grade(row, row["gold"][0])["joint"])
            self.assertFalse(grade(row, "")["joint"])
            self.assertFalse(grade(row, "UNKNOWN " + row["marker"])["joint"])
            self.assertFalse(grade(refined(pair, "article_only", "aligned", "none", "clean", "standard", False),
                                   "UNKNOWN")["joint"])

    def test_complete_grid(self):
        from design import SCENARIOS, grade
        def keys(profile):
            return {digest([r["messages"], r["beta"]]) for r in matrix(profile)}
        seen = keys("calibrate") | keys("reading")
        self.assertEqual(keys("core_all") - seen, keys("selection") | keys("replacement"))
        self.assertFalse(seen & (keys("selection") | keys("replacement")))
        rows = list(matrix("core_all"))
        self.assertEqual(len({r["id"] for r in rows}), 10 * len(METHODS) * len(SCENARIOS) * 5)
        for r in rows:
            if r["evidence"] == "absent":
                self.assertTrue(grade(r, "No information available.")["joint"])
                for answer in ("", "Unknown " + r["marker"], r["gold"][0], "No information. 1963"):
                    self.assertFalse(grade(r, answer)["joint"])
            for role, text in zip(r["order"], r["texts"]):
                self.assertEqual(r["marker"] in text, role == r["location"])
                if r["evidence"] in ("registry_only", "article_only"):
                    self.assertEqual(r["gold"][0] in text, r["evidence"] == role + "_only")

    def test_wording(self):
        import json
        from design import HERE, WORDING_CHECKS, REQUESTS, FORMATS, WORDINGS
        held = json.loads((HERE / "reserved.json").read_text())
        self.assertFalse(set(held.values()) & set((REQUESTS | FORMATS | WORDINGS).values()))
        self.assertTrue(all(t.count("{marker}") == 1 for t in held.values()))
        keys = set()
        groups = defaultdict(set)
        for row in matrix("wording"):
            self.assertEqual(row["evidence"], row["location"] + "_only")
            text = row["texts"][row["order"].index(row["location"])]
            self.assertIn(row["gold"][0], text)
            self.assertEqual(text.count(row["marker"]), 1)
            self.assertEqual(str(row["messages"]).count(row["marker"]), 1)
            self.assertEqual(text.index(row["marker"]) < text.rfind(". "),
                             row["family"].split("_")[0] in {"editorial", "passive", "embedded"})
            keys.add(digest([row["messages"], row["beta"]]))
            groups[row["location"], row["family"], row["method"]].add(row["fact"])
        self.assertEqual(len(groups), 2 * len(WORDING_CHECKS) * 3)
        self.assertTrue(all(len(facts) == 10 for facts in groups.values()))
        self.assertEqual(len(keys), 600)
        self.assertFalse(keys & {digest([r["messages"], r["beta"]]) for r in matrix("core_all")})

    def test_wording_counts_require_matched_prompts(self):
        from audit import wording_counts
        from itertools import chain
        data = [dict(row, prompt_sha256=digest(row["messages"]), marker_hit=False, joint=True)
                for row in chain(matrix("core_all"), matrix("wording"))]
        results = list(wording_counts(data))
        self.assertEqual(len(results), 24)
        for _, _, hits, joint in results:
            self.assertEqual((hits, joint), ((0, 0, 0), (10, 10, 10)))
        with self.assertRaises(AssertionError):
            list(wording_counts(data[:-1]))
        with self.assertRaises(AssertionError):
            list(wording_counts(data + [data[-1]]))
        data[-1]["prompt_sha256"] = "changed"
        with self.assertRaises(AssertionError):
            list(wording_counts(data))
