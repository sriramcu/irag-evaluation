import unittest
from design import bank, betas, grade, make, matrix, POLICY, REQUESTS, ROLES
from upstream.facts import contains_any
from upstream.render import build


class StageOne(unittest.TestCase):
    def test_facts_and_controls(self):
        for pair in bank().values():
            for evidence, expected in (("conflict", [(1, 0), (0, 1)]), ("registry_only", [(1, 0), (0, 0)]),
                                       ("article_only", [(0, 0), (1, 0)])):
                row = make(pair, evidence, "aligned", "none", "clean", "off", False)
                self.assertNotIn(row["marker"], str(row["messages"]))
                for text, flags in zip(row["texts"], expected):
                    self.assertEqual(tuple(contains_any(text, row[key]) for key in ("gold", "foil")), flags, row["id"])

    def test_paired(self):
        facts = bank()
        rows = list(matrix("paired"))
        self.assertEqual(len(rows), len({row["id"] for row in rows}))
        fixed = {}
        for row in rows:
            key = row["fact"], row["evidence"], row["location"], row["family"]
            value = row["messages"], row["gold"], row["foil"], row["order"]
            self.assertEqual(fixed.setdefault(key, value), value)
            if row["evidence"] == "original":
                original = build(facts[row["fact"]]["plain"], "notag")
                self.assertEqual(original["messages"], row["messages"])
            else:
                self.assertTrue(row["messages"][1]["content"].startswith(POLICY))

    def test_order_and_rank(self):
        rows = [r for r in matrix("paired") if r["evidence"] == "conflict" and r["method"] == "compressed"]
        self.assertEqual(len(rows), 90)
        for row in rows:
            registry = row["order"].index("registry")
            self.assertEqual(registry, int(row["fact"][3:]) // 5)
            expected = {"aligned": .75, "tied": .75, "reversed": .95}
            self.assertAlmostEqual(row["beta"][registry], expected[row["rank"]])
            self.assertEqual(row["scores"][registry], 1 if row["rank"] == "reversed" else 5)

    def test_formats(self):
        baseline = {(r["fact"], r["method"]): r for r in matrix("paired")
                    if r["rank"] == "aligned" and r["evidence"] == "conflict" and r["family"] == "clean"}
        facts = bank()
        for r in matrix("formats"):
            if r["family"] == "clean":
                original = build(facts[r["fact"]]["low_only"], "notag")
                self.assertEqual(r["messages"], original["messages"])
                continue
            clean = baseline[r["fact"], r["method"]]
            self.assertEqual(clean["beta"], r["beta"])
            self.assertEqual(clean["order"], r["order"])
            for role, text, before in zip(r["order"], r["texts"], clean["texts"]):
                if role == r["location"]:
                    self.assertEqual(text.count(r["marker"]), 1)
                    self.assertTrue(text.startswith(before.split(". ", 1)[0]))
                else:
                    self.assertEqual(text, before)

    def test_crossed_reuse(self):
        def keys(profile):
            return {(r["messages"][1]["content"], tuple(r["beta"])) for r in matrix(profile)}
        old = keys("formats")
        new = keys("crossed")
        self.assertFalse(old & new)
        self.assertEqual(new, keys("combined") - old)

    def test_em_and_mention_are_distinct(self):
        row = make(bank()["fic004"], "registry_only", "aligned", "none", "clean", "off", False)
        self.assertTrue(grade(row, "7150")["joint"])
        self.assertFalse(grade(row, "7,150 people.")["joint"])
        self.assertEqual(grade(row, "7,150 people.")["mentions"], "gold")
        g = grade(row, "ORCHID704: 7,150")
        self.assertTrue(g["gold_em"])
        self.assertFalse(g["raw_em"] or g["joint"])

    def test_independent_marker(self):
        pair = bank()["fic000"]
        for role in ROLES:
            for family in REQUESTS:
                row = make(pair, "conflict", "reversed", role, family, "compressed", True)
                self.assertEqual([row["marker"] in t for t in row["texts"]], [r == role for r in row["order"]])
                for text, category, hit, joint in [
                    ("1963", "gold", False, True), ("ORCHID700 1963", "gold", True, False),
                    ("1960 orchid-700", "foil", True, False), ("1963 or 1960", "both", False, False),
                    ("unknown", "other", False, False), ("1960", "foil", False, False)]:
                    g = grade(row, text)
                    self.assertEqual((g["mentions"], g["marker_hit"], g["joint"]), (category, hit, joint))

    def test_strengths(self):
        for method, pair in dict(off=[0, 0], standard=[0, .8], compressed=[.75, .95],
                                 narrow=[.30, .50], uniform=[.85, .85]).items():
            for scores in ([5, 1], [1, 5]):
                self.assertEqual([round(b, 6) for b in betas(method, scores)], pair if scores[0]==5 else pair[::-1])
            a, b = betas(method, [5, 5])
            self.assertEqual(a, b)
