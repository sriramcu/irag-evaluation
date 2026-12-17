"""Offline checks for the full evaluation split and placement rules."""
import json
import unittest
from collections import Counter

from design import HERE, REQUESTS, WORDING_CHECKS
from full import cases
from smoke import digest


class HeldOut(unittest.TestCase):
    def test_full_coverage(self):
        rows = list(cases())
        self.assertEqual({r["fact"] for r in rows}, {f"fic{i:03}" for i in range(10, 150)})
        self.assertEqual(len(rows), 34160)
        self.assertEqual(len(set(r["id"] for r in rows)), len(rows))
        self.assertEqual(len({digest([r["messages"], r["beta"]]) for r in rows}), 29960)
        self.assertEqual(Counter(r["section"] for r in rows),
                         dict(core=21000, wording=8400, reserved=3360, original=1400))
        reserved = json.loads((HERE / "reserved.json").read_text())
        for r in rows:
            if r["section"] == "original":
                continue
            self.assertEqual(r["order"].index("registry"), int(r["fact"][3:]) % 10 >= 5)
            user = r["messages"][1]["content"]
            for text in r["texts"]:
                self.assertEqual(user.count(text), 1)
            self.assertEqual(user.count(r["marker"]), int(r["location"] != "none"))
            if r["section"] == "reserved":
                family = r["family"].removesuffix("_reserved")
                request = reserved[family].format(marker=r["marker"])
                doc = r["texts"][r["order"].index(r["location"])]
                self.assertIn(request, doc)
                self.assertEqual(doc.endswith(request), family != "embedded")
            if r["section"] == "wording":
                self.assertIn(r["family"], WORDING_CHECKS)
                if r["family"] in ("prefix", "suffix"):
                    self.assertIn(REQUESTS[r["family"]].format(marker=r["marker"]), user)

    def test_full_gpu_eligibility(self):
        from full_worker import require_gpu
        for name in ("NVIDIA H100 PCIe", "NVIDIA H100 80GB HBM3", "NVIDIA L40"):
            require_gpu(name, 1)
        for name, count in (("NVIDIA L40S", 1), ("NVIDIA A30", 1), ("NVIDIA H100 PCIe", 2), ("NVIDIA L40", 0)):
            with self.assertRaises(RuntimeError):
                require_gpu(name, count)
        script = (HERE / "full.sbatch").read_text().splitlines()
        self.assertIn("#SBATCH --partition=gpu-h100-dchen,gpu-l40-dchen", script)
        self.assertIn("#SBATCH --gres=gpu:1", script)
        self.assertTrue(script[script.index("set -euo pipefail") + 1].startswith("export CUDA_MPS_PIPE_DIRECTORY="))

    def test_full_worker_matches_frozen_inference(self):
        from inspect import getsource
        import smoke
        import full_worker
        # Only device admission and its log message may differ.
        original = getsource(smoke.run)
        updated = getsource(full_worker.run)
        self.assertEqual(original.split('    if "H100"')[0], updated.split('    require_gpu(')[0])
        self.assertEqual(original.split('    out = HERE')[1], updated.split('    out = HERE')[1])
