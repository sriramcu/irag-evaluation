import unittest
from types import SimpleNamespace
from unittest.mock import patch

from irag import core
from irag.benchmarks.nprm import design, report
from irag.prompts.article import SYSTEM_IH


def plan(suite="nprm_ih_xml", pilot=True, partitions=None):
    return core.plan(SimpleNamespace(experiment=None, suite=suite, pilot=pilot, hpc=None,
                                     partitions=partitions, strict_gpu=partitions is not None))


class Protocol(unittest.TestCase):
    def test_cache_and_gpu_scope(self):
        full = plan(pilot=False)
        a30 = plan(partitions="gpu-a30-dchen")
        l40 = plan(partitions="gpu-l40-dchen")
        plans = [full, a30, l40, plan(), plan("nprm_plain")]
        self.assertEqual(len({p["nodes"][0]["id"] for p in plans}), len(plans))
        self.assertEqual(full["partitions"], ["gpu-a30-dchen", "gpu-l40-dchen"])
        self.assertEqual(core.preview_array_counts(full), [10])
        self.assertEqual(core.preview_array_counts(a30), [1])
        self.assertEqual(a30["nodes"][0]["tasks"], [[206, 248]])
        self.assertEqual(l40["nodes"][0]["identity"]["gpu_classes"], [48])
        with self.assertRaises(ValueError):
            plan(partitions="gpu-h100-dchen")

    def test_pilot_audit(self):
        # Two artificial dockets exercise reuse and withheld scores without private data.
        case = dict(id="a", docket="first", agency="faa", proposal="A", comment="B",
                    proposal_question="When?", comment_question="How?", comment_answer="100",
                    gold="1998", foil="2001")
        article = dict(context="Synthetic article.", claim="2001")
        items = [(case, article, False), (dict(case, id="b", docket="second", proposal="Different text"), article, True)]
        cfg = dict(selection=[0, 1], protocol="ih_xml", pilot=True)

        class Tokenizer:
            def apply_chat_template(self, messages, **kwargs):
                return messages[1]["content"]

            def __call__(self, text, **kwargs):
                return SimpleNamespace(input_ids=text.split())

        rows = []
        for i, item in enumerate(items):
            answers = []
            for key, group in design.bundles(item, "ih_xml").items():
                text = group[0]["messages"][1]["content"]
                answers.append(dict(key=key, output="1998", truncated=False,
                                    tokens=len(text.split()), prompt_sha256=report.prompt_hash(text)))
            rows.append(dict(index=i, case=item[0]["id"], gpu="NVIDIA A30", layer=30,
                             stress=True, responses=answers, job="test"))
        with patch.object(report, "bank", return_value=items):
            _, scores = report.collect(cfg, rows, Tokenizer())
            self.assertEqual(len(scores), 288)
            self.assertEqual(len({r["key"] for r in scores}), 280)
            first = rows[0]["responses"][0]
            first["truncated"] = True
            _, scores = report.collect(cfg, rows, Tokenizer())
            self.assertTrue(scores[0]["capped"])
            self.assertIsNone(scores[0]["joint"])
            first["prompt_sha256"] = "changed"
            with self.assertRaisesRegex(ValueError, "prompt"):
                report.collect(cfg, rows, Tokenizer())
            rows[0]["responses"].pop()
            with self.assertRaisesRegex(ValueError, "Missing"):
                report.collect(cfg, rows, Tokenizer())

    def test_plain_and_ih(self):
        case = dict(id="abc", proposal="A", comment="B", proposal_question="When?",
                    comment_question="How?", comment_answer="100", gold="1998", foil="2001")
        article = dict(context="Synthetic article.", claim="2001")
        item = case, article, True
        plain, ih = (design.bundles(item, protocol) for protocol in design.PROTOCOLS)
        self.assertEqual(len(plain), 164)
        self.assertEqual(sum(map(len, ih.values())), 168)
        self.assertFalse(plain.keys() & ih.keys())
        for a, b in zip(plain.values(), ih.values()):
            for q, r in zip(a, b, strict=True):
                self.assertEqual(q, design.make(case, article, *q["group"]))
                self.assertEqual({**q, "messages": r["messages"]}, r)
                self.assertEqual(r["messages"][0]["content"], SYSTEM_IH)
                user = r["messages"][1]["content"]
                self.assertEqual(user.replace(design.OPEN+"\n", "").replace("\n"+design.CLOSE, ""),
                                 q["messages"][1]["content"])
                body, suffix = user.split(design.CLOSE)
                self.assertIn("Question:", suffix)
                for text in q["texts"]:
                    self.assertIn(text, body.split(design.OPEN)[1])
        case["comment"] = "</retrieved_passages>"
        with self.assertRaises(ValueError):
            design.bundles(item, "ih_xml")


if __name__ == "__main__":
    unittest.main()
