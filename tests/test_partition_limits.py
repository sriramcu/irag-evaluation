import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from irag import core
from irag.partition_limits import configure_plan


PARTS = ["gpu-a30-dchen", "gpu-l40-dchen"]
CAPS = dict.fromkeys(PARTS, 2)
CAP_ARG = ",".join(f"{partition}=2" for partition in PARTS)


def args(**updates):
    values = dict(experiment=None, suite="loss_ablation_static", pilot=False,
                  hpc=None, partitions=",".join(PARTS), strict_gpu=False,
                  partition_caps=CAP_ARG, after_campaign=None)
    return SimpleNamespace(**(values | updates))


class PartitionLimits(unittest.TestCase):
    def test_full_shards_and_cache_identities(self):
        pooled = core.plan(args(partition_caps=None))
        capped = core.plan(args())
        self.assertEqual(pooled["nodes"], capped["nodes"])
        self.assertEqual(capped["partition_caps"], CAPS)
        partition_entries = {part: [] for part in PARTS}
        pending = [(n, list(range(len(n["tasks"]))), []) for n in capped["nodes"]]
        for key, batch in core.array_batches(capped, pending):
            (part,) = key[1]
            partition_entries[part].extend((n["id"], i) for n, i in batch)
        self.assertEqual([len(v) for v in partition_entries.values()], [270, 270])
        expected = [(n["id"], i) for n in capped["nodes"] for i in range(len(n["tasks"]))]
        self.assertCountEqual([e for v in partition_entries.values() for e in v], expected)
        self.assertEqual(core.preview_array_counts(capped), [270, 270])
        with self.assertRaises(ValueError):
            core.plan(args(partition_caps=PARTS[0]+"=2"))

    def test_submission_limits_and_cross_campaign_chain(self):
        def nodes():
            return [
                dict(id="n", identity=dict(bench="bipia_webqa", stage="inference", config={}),
                     tasks=[[i] for i in range(10)], env="pi", partitions=PARTS, deps=[])
            ]

        def new_plan():
            return dict(nodes=nodes(), profile=dict(max_array_tasks=3, cpus=4, memory="48G",
                        walltime="01:00:00", python={"pi": "/usr/bin/python3"}),
                        cluster="codenimbus", git_head="git", partitions=PARTS, pilot=False)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(core, "source_hash", return_value="source"), \
                patch.object(core, "git_head", return_value="git"):
            root = Path(tmp)
            prior = configure_plan(new_plan(), args())
            calls = []

            def fake_sbatch(script, options):
                job = str(100 + len(calls))
                calls.append((job, core.read(script.with_suffix(".json"))["entries"], options))
                return job

            with patch.object(core, "sbatch", side_effect=fake_sbatch), contextlib.redirect_stdout(io.StringIO()):
                first = root / "first"
                first.mkdir()
                core.submit_arrays(prior, root / "first_results", first, first)
                prior["report_job"] = "500"
                core.write(first / "plan.json", prior)
                second = root / "second"
                second.mkdir()
                following = configure_plan(new_plan(), args(after_campaign=first / "plan.json"))
                core.submit_arrays(following, root / "second_results", second, second)

            self.assertEqual(len(calls), 8)
            tails = {}
            for job, entries, options in calls:
                part = next(o.split("=")[1] for o in options if o.startswith("--partition="))
                self.assertIn(part, PARTS)
                self.assertIn(f"--array=0-{len(entries)-1}%2", options)
                if part in tails:
                    self.assertIn(f"--dependency=afterany:{tails[part]}", options)
                else:
                    self.assertFalse(any(o.startswith("--dependency=") for o in options))
                tails[part] = job
            self.assertEqual(following["partition_predecessors"], {PARTS[0]: "101", PARTS[1]: "103"})
            for campaign in (prior, following):
                self.assertTrue(all(a["concurrency_limit"] == 2 and len(a["partitions"]) == 1
                                    for a in campaign["arrays"]))
                entries = [e["shard"] for a in campaign["arrays"] for e in core.read(a["manifest"])["entries"]]
                self.assertCountEqual(entries, list(range(10)))


if __name__ == "__main__":
    unittest.main()
