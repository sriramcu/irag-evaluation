from types import SimpleNamespace
import unittest

from irag import core
from loss_ablation.prepare_nprm import direction_ids, extend_design, SOURCE


def plan(suite, pilot=False, partitions=None, strict_gpu=False):
    return core.plan(SimpleNamespace(experiment=None, suite=suite, pilot=pilot,
                                     hpc=None, partitions=partitions, strict_gpu=strict_gpu))


class LossAblation(unittest.TestCase):
    def test_registered_training_arms(self):
        provenance = core.read(core.ROOT / "vendor/loss_ablation/provenance.json")
        registered = core.y("directions")
        self.assertEqual(len(direction_ids()), 10)
        schedules = []
        for series in provenance["series"].values():
            for key, arm in series["arms"].items():
                self.assertEqual(registered[key], arm["direction"])
                self.assertEqual(core.sha(core.ROOT / arm["direction"]["path"]), arm["direction"]["sha256"])
                for item in arm["records"].values():
                    self.assertEqual(core.sha(core.ROOT / item["path"]), item["sha256"])
                if "schedule.json" in arm["records"]:
                    schedule = core.read(core.ROOT / arm["records"]["schedule.json"]["path"])
                    schedules.append((schedule["steps"], schedule["rows"], schedule["epoch_order_sha256"]))
        self.assertEqual(len(schedules), 7)
        self.assertTrue(all(s == schedules[0] for s in schedules))
        self.assertEqual(schedules[0][:2], (644, 5148))

    def test_static_scope_and_control_reuse(self):
        full = plan("loss_ablation_static")
        pilot = plan("loss_ablation_static", True, "gpu-a30-dchen", True)
        self.assertEqual(full["partitions"], ["gpu-a30-dchen", "gpu-l40-dchen"])
        self.assertEqual(len(full["nodes"]), 24)
        self.assertEqual(sum(len(n["tasks"]) for n in full["nodes"]), 540)
        self.assertEqual(len(pilot["nodes"]), 24)
        pooled = plan("loss_ablation_static", True)
        batches = list(core.array_batches(pooled, [(n, [0], []) for n in pooled["nodes"]]))
        self.assertEqual(len(batches), 1)
        self.assertEqual(batches[0][0][1], ("gpu-a30-dchen", "gpu-l40-dchen"))
        self.assertEqual(batches[0][0][4], "00:30:00")
        self.assertFalse(pooled["strict_gpu"])
        self.assertTrue(all(n["identity"]["gpu_classes"] == [24] for n in pilot["nodes"]))
        self.assertFalse({n["id"] for n in full["nodes"]} & {n["id"] for n in pilot["nodes"]})
        historical_path = core.ROOT / "campaigns/1796967037098905773-21e0dd/plan.json"
        historical = core.read(historical_path) if historical_path.exists() else plan("golden")
        old = {n["id"] for n in historical["nodes"]}
        controls = [r for r in full["rows"] if r["direction"] == "llama31-inline-simple2"]
        self.assertEqual(len(controls), 4)
        self.assertTrue(all(r["node"] in old for r in controls))
        with self.assertRaises(ValueError):
            plan("loss_ablation_static", True, "gpu-h100-dchen")

    def test_nprm_adaptation_preserves_rendering_and_grid(self):
        original = (SOURCE / "irag/benchmarks/nprm/design.py").read_text()
        updated = extend_design(original)
        self.assertEqual(original.split("def configurations")[0].replace("import sys\n", "import sys\nfrom itertools import product\n", 1),
                         updated.split("def configurations")[0])
        compile(updated, "ablation-design", "exec")


if __name__ == "__main__":
    unittest.main()
