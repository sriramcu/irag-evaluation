"""Build an isolated ablation project from the audited NPRM v3 pipeline."""

import json
import os
from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "nprm_v3/local"
OUT = ROOT / "loss_ablation/local"
SIGNED_SOURCE = "dc8507eedbd0a84e06ccfd8e33302a8c85ba8ac2c3e266ced2a0091b4bf32f9b"


def put(name, content):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == content:
        return
    with path.open("xb") as stream:
        stream.write(content)


def direction_ids():
    suite = yaml.safe_load((ROOT / "configs/suites/loss_ablation_static.yaml").read_text())
    overrides = suite["experiment_overrides"]
    rows = overrides["bipia_webqa"]["configurations"]
    if rows != overrides["sep256"]["configurations"]:
        raise ValueError("Static ablation series differ")
    directions = [r["direction"] for r in rows if r["direction"].startswith("simple2-ablation-")]
    provenance = json.loads((ROOT / "vendor/loss_ablation/provenance.json").read_text())
    registered = {d for series in provenance["series"].values() for d in series["arms"]}
    if len(directions) != len(registered) or set(directions) != registered:
        raise ValueError("Ablation directions differ from their provenance")
    return directions


def extend_design(text):
    old = (
        '    if cfg["model"] != "instruct" or cfg["direction"] != "llama31-inline-simple2":\n'
        '        raise ValueError("NPRM v3 requires Instruct with Golden inline Simple2")'
    )
    new = (
        '    directions = cfg["directions"]\n'
        '    if (cfg["model"] != "instruct" or not directions or len(set(directions)) != len(directions)\n'
        '            or any(not d.startswith("simple2-ablation-") for d in directions)):\n'
        '        raise ValueError("NPRM v3 ablation requires distinct Instruct ablation directions")'
    )
    if text.count(old) != 1 or text.count("    for mode in protocols:\n") != 1:
        raise ValueError("Unexpected frozen direction selection")
    text = text.replace("import sys\n", "import sys\nfrom itertools import product\n", 1)
    text = text.replace(old, new)
    text = text.replace("    for mode in protocols:\n", "    for mode, direction in product(protocols, directions):\n")
    text = text.replace('direction=cfg["direction"]', "direction=direction")
    text = text.replace('_directions=[cfg["direction"]]', "_directions=[direction]")
    return text


def extend_scheduler(text):
    """Apply the same optional scheduling hooks to the frozen v3 planner."""
    replacements = [
        ("from functools import lru_cache\n",
         "from functools import lru_cache\nfrom .partition_limits import add_arguments, configure_plan, partition_groups, PartitionQueue\n"),
        (" return {'pilot':pilot,'cluster':cluster,'profile':hcfg,'partitions':parts,'nodes':list(nodes.values()),'rows':rows,'locked_models':locked,'strict_gpu':args.strict_gpu,'suite':args.suite or ('main' if not args.experiment else args.experiment)}",
         " return configure_plan({'pilot':pilot,'cluster':cluster,'profile':hcfg,'partitions':parts,'nodes':list(nodes.values()),'rows':rows,'locked_models':locked,'strict_gpu':args.strict_gpu,'suite':args.suite or ('main' if not args.experiment else args.experiment)},args)"),
        (" for key,entries in groups.items():\n",
         " for key,entries in partition_groups(p,groups):\n"),
        (" q=shlex.quote;profile=p['profile'];resolved={};jobs={};submitted=[]\n",
         " q=shlex.quote;profile=p['profile'];resolved={};jobs={};submitted=[];queue=PartitionQueue(p)\n"),
        ("    if state in ('cached','active'):\n",
         "    if state=='active' and queue.caps:raise RuntimeError('Cannot guarantee partition caps with an already-active attempt: '+nid)\n    if state in ('cached','active'):\n"),
        (",f'--array=0-{len(batch)-1}']", "]"),
        ("    if ds:opts+=['--dependency=afterok:'+':'.join(ds),'--kill-on-invalid-dep=yes']\n",
         "    flags,queue_metadata=queue.options(parts,len(batch),ds);opts+=flags\n"),
        ("    job=sbatch(script,opts);submitted.append(job)\n",
         "    job=sbatch(script,opts);submitted.append(job);queue.submitted(parts,job)\n"),
        ("'stage':stage,'partitions':list(parts)})\n",
         "'stage':stage,'partitions':list(parts),**queue_metadata})\n"),
        ("s.add_argument('--strict-gpu',action='store_true')\n",
         "s.add_argument('--strict-gpu',action='store_true');add_arguments(s)\n"),
        (" if args.command=='plan':\n  sizes=preview_array_counts(p)\n",
         " if args.command=='plan':\n  if p.get('partition_caps'):print('Partition caps:',p['partition_caps'],'Predecessors:',p.get('partition_predecessors',{}))\n  sizes=preview_array_counts(p)\n"),
    ]
    for old, new in replacements:
        if text.count(old) != 1:
            raise ValueError(f"Unexpected scheduler source near {old[:70]!r}")
        text = text.replace(old, new)
    return text


def prepare():
    # Import in a fresh process so the v2 sibling modules cannot affect the v3 bank.
    check = (
        "import json; from irag.benchmarks.nprm import design; "
        "print(json.dumps([design.source_id(), list(design.SOURCES + design.INPUTS)]))"
    )
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    signature, files = json.loads(subprocess.check_output(
        [sys.executable, "-c", check], cwd=SOURCE, env=env, text=True
    ))
    if signature != SIGNED_SOURCE:
        raise ValueError("NPRM v3 source no longer matches the audited implementation")

    OUT.mkdir(parents=True, exist_ok=True)
    for folder in ("assets", "vendor", "seplib", "docs"):
        path = OUT / folder
        if not path.exists():
            path.symlink_to(ROOT / folder, target_is_directory=True)
        if path.resolve() != (ROOT / folder).resolve():
            raise ValueError(f"Unexpected shared directory: {path}")

    for name in ("models.lock.json", "local_cache/models.json", "configs/assets.json",
                 "configs/directions.yaml", "configs/models.yaml", "configs/hpc.yaml",
                 "configs/published_refs.json"):
        put(name, (ROOT / name).read_bytes())

    for file in sorted((SOURCE / "irag").rglob("*.py")):
        name = str(file.relative_to(SOURCE))
        content = file.read_bytes()
        if name == "irag/benchmarks/nprm/design.py":
            content = extend_design(content.decode()).encode()
        if name == "irag/core.py":
            upgraded = extend_scheduler(content.decode()).encode()
            # Existing generated v3 projects may upgrade the scheduler without
            # touching the signed benchmark or previously frozen campaigns.
            target = OUT / name
            if target.exists() and target.read_bytes() == content:
                target.write_bytes(upgraded)
            content = upgraded
        put(name, content)
    put("irag/partition_limits.py", (ROOT / "irag/partition_limits.py").read_bytes())
    for name in files:
        put(name, (SOURCE / name).read_bytes())

    cfg = yaml.safe_load((SOURCE / "configs/experiments/nprm_v3.yaml").read_text())
    cfg.pop("direction")
    cfg["directions"] = direction_ids()
    put("configs/experiments/nprm_v3.yaml", yaml.safe_dump(cfg, sort_keys=False).encode())
    put("configs/suites/loss_ablation_nprm.yaml", b"experiments: [nprm_v3]\n")
    print(f"Prepared {len(cfg['directions'])} NPRM ablation directions in {OUT}")


if __name__ == "__main__":
    prepare()
