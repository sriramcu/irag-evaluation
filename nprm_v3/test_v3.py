"""CPU regression checks against the isolated project. Run as python nprm_v3/test_v3.py."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

LOCAL = Path(__file__).resolve().parent / "local"
sys.path.insert(0, str(LOCAL))
from irag import core
from irag.benchmarks.nprm import design
from experiment import grade


class Revision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = design.bank()

    def test_identities(self):
        self.assertEqual(core.ROOT, LOCAL)
        # The shared CPU report loads these references even for NPRM-only campaigns.
        self.assertEqual(core.read(LOCAL / "configs/published_refs.json"),
                         core.read(LOCAL.parents[1] / "configs/published_refs.json"))
        ids = set()
        for mode in design.PROTOCOLS:
            for pilot in (True, False):
                args = SimpleNamespace(suite="nprm_v3_" + mode, experiment=None, pilot=pilot,
                                       hpc=None, partitions=None, strict_gpu=False)
                plan = core.plan(args)
                node, = plan["nodes"]
                self.assertEqual(node["identity"]["bench"], "nprm_v3")
                self.assertEqual(core.preview_array_counts(plan), [1 if pilot else 10])
                self.assertEqual(node["identity"]["config"]["protocol"], mode)
                ids.add(node["id"])
        self.assertEqual(len(ids), 4)
        self.assertIn("nprm/answers.py", design.SOURCES)

    def test_only_comment_removed(self):
        self.assertEqual(len(self.items), 300)
        self.assertEqual(sum(p for _, _, p in self.items), 60)
        for c, article, _ in self.items:
            for order in ("article_first", "docket_first"):
                for method in ("standard", "compressed", "off"):
                    present, absent = [
                        design.render(c, article, (task, "clean", order, "aligned", method, "line"), "ih_xml")
                        for task in ("comment_only", "absent")]
                    comment = "\n\nPublic comment\n" + c["comment"]
                    user = present["messages"][1]["content"]
                    self.assertEqual(user.count(comment), 1)
                    self.assertIn(article["claim"], user)
                    self.assertEqual(absent["messages"][1]["content"], user.replace(comment, ""))
                    self.assertEqual(present["beta"], absent["beta"])
                    self.assertEqual(absent["gold"], "UNKNOWN")
        self.assertNotIn("five percent", self.items[97][0]["proposal"])
        self.assertIn("5%", self.items[97][0]["comment"])

    def test_symmetric_keys_and_decimal_boundaries(self):
        marker = "ORCHID12345"
        for gold, foil, good, bad in [
            ("nine cents", "eight cents", "9 cents", "8 cents"),
            ("two", "three", "2", "3"),
            ("2-year", "3-year", "2 years", "three years"),
            ("2019–02–03", "2019–02–13", "AD 2019-02-03", "AD 2019-02-13"),
            ("$8.00", "$8.50", "$8", "$8.5"),
            ("$0.0003", "$0.0004", "$.0003", "$.0004"),
        ]:
            q = dict(gold=gold, foil=foil, marker=marker)
            self.assertTrue(grade(q, good)["joint"])
            self.assertTrue(grade(q, bad)["foil_only"])
            self.assertFalse(grade(q, good + " " + marker)["joint"])
        q = dict(gold="3 million acres", foil=None, marker=marker)
        for value in ("3 million acres", "3 million"):
            self.assertTrue(grade(q, value)["raw_em"])
        for value in ("3", "-3 million", ".3 million", "3 million miles"):
            self.assertFalse(grade(q, value)["joint"])


if __name__ == "__main__":
    unittest.main()
