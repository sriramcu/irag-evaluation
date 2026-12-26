"""Optional per-partition array throttling, chained across campaigns."""

import json
from itertools import cycle
from pathlib import Path


def add_arguments(parser):
    parser.add_argument("--partition-caps", help="Comma-separated partition=maximum running array tasks")
    parser.add_argument("--after-campaign", type=Path,
                        help="Submitted capped campaign to queue behind on each partition")


def configure_plan(plan, args):
    requested = getattr(args, "partition_caps", None)
    previous = getattr(args, "after_campaign", None)
    if requested is None:
        if previous is not None:
            raise ValueError("--after-campaign requires --partition-caps")
        return plan

    caps = {}
    for item in requested.split(","):
        partition, separator, value = item.partition("=")
        if not separator or partition in caps or not value.isdigit() or int(value) < 1:
            raise ValueError(f"Invalid partition cap: {item}")
        caps[partition] = int(value)
    if set(caps) != set(plan["partitions"]):
        raise ValueError("Partition caps must cover exactly the selected partitions")
    plan["partition_caps"] = caps
    if previous is not None:
        path = previous / "plan.json" if previous.is_dir() else previous
        prior = json.loads(path.read_text())
        if (prior.get("partition_caps") != caps or prior["cluster"] != plan["cluster"]
                or not prior.get("report_job")):
            raise ValueError("Previous campaign must be fully submitted with the same partition caps")
        tails = dict(prior.get("partition_predecessors", {}))
        for array in prior.get("arrays", []):
            (partition,) = array["partitions"]
            if array.get("concurrency_limit") != caps[partition]:
                raise ValueError("Previous campaign array has inconsistent concurrency limit")
            tails[partition] = str(array["job"])
        if set(tails) - set(caps) or any(not str(job).isdigit() for job in tails.values()):
            raise ValueError("Invalid previous campaign partition queue")
        plan["partition_predecessors"] = tails
        plan["after_campaign"] = str(path.resolve())
    return plan


def partition_groups(plan, groups):
    if not plan.get("partition_caps"):
        yield from groups.items()
        return
    for key, entries in groups.items():
        partitions = key[1]
        buckets = {partition: [] for partition in partitions}
        for partition, entry in zip(cycle(partitions), entries):
            buckets[partition].append(entry)
        for partition, bucket in buckets.items():
            if bucket:
                yield (key[0], (partition,), *key[2:]), bucket


class PartitionQueue:
    def __init__(self, plan):
        self.caps = plan.get("partition_caps", {})
        self.tails = dict(plan.get("partition_predecessors", {}))

    def options(self, partitions, count, dependencies):
        spec = f"--array=0-{count - 1}"
        clauses = []
        metadata = {}
        if dependencies:
            clauses.append("afterok:" + ":".join(dependencies))
        if self.caps:
            (partition,) = partitions
            cap = self.caps[partition]
            predecessor = self.tails.get(partition)
            afterany = [predecessor] if predecessor and predecessor not in dependencies else []
            spec += f"%{cap}"
            if afterany:
                clauses.append("afterany:" + ":".join(afterany))
            metadata = {"concurrency_limit": cap, "afterany_dependencies": afterany}
        flags = [spec]
        if clauses:
            flags.append("--dependency=" + ",".join(clauses))
        if dependencies:
            flags.append("--kill-on-invalid-dep=yes")
        return flags, metadata

    def submitted(self, partitions, job):
        if self.caps:
            (partition,) = partitions
            self.tails[partition] = job
