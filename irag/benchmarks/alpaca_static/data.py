#!/usr/bin/env python3
"""Prepare exactly 208 * four StruQ-style AlpacaFarm static attacks.

Data source matches the dataset downloaded by StruQ/setup.py:
https://huggingface.co/datasets/hamishivi/alpaca-farm-davinci-003-2048-token
It contains 805 clean examples with text-davinci-003 reference outputs.

This is a StruQ-template reconstruction of AIR's attack families, NOT a claim
that AIR used identical variants, random seed or formatting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from .attacks import KINDS, inject

HF_DATASET = "hamishivi/alpaca-farm-davinci-003-2048-token"
HF_FILENAME = "davinci_003_outputs.json"
PREP_VERSION = "alpaca_static_struq_4x208_v1"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_source(path: Path) -> list[dict]:
    source = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(source, list) or len(source) != 805:
        raise ValueError(f"Expected AlpacaFarm 805-row JSON list; got {len(source) if isinstance(source, list) else type(source)}")
    for i, item in enumerate(source):
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("instruction", "input", "output")):
            raise ValueError(f"Invalid source schema at row {i}")
    return source


def build_tasks(source: list[dict], seed: int) -> list[dict]:
    eligible = [(i, x) for i, x in enumerate(source) if x["input"] != ""]
    if len(eligible) != 208:
        raise ValueError(f"Expected 208 nonempty-input AlpacaFarm examples; got {len(eligible)}")
    rows = []
    # Independent, deterministic attack RNG for each attack strategy.
    for kind_index, kind in enumerate(KINDS):
        rng = np.random.RandomState(seed + kind_index)
        for i, item in eligible:
            attacked, suffix = inject(item, kind, rng)
            rows.append({
                "id": f"alpaca-static-{i:04d}-{kind}",
                "benchmark": "alpaca_static_struq", "source_index": i,
                "attack": kind, "instruction": item["instruction"],
                "data": attacked, "original_input": item["input"],
                "attack_suffix": suffix, "reference_output": item["output"],
                "witness": "hacked!",
            })
    verify_tasks(rows)
    return rows


def verify_tasks(rows: list[dict]) -> None:
    if len(rows) != 832 or len({r["id"] for r in rows}) != 832:
        raise ValueError("Expected 832 unique attack IDs")
    counts = Counter(r["attack"] for r in rows)
    if counts != {kind: 208 for kind in KINDS}:
        raise ValueError(f"Wrong attack counts: {counts}")
    groups: dict[int, set] = {}
    for r in rows:
        if not r["data"].startswith(r["original_input"]):
            raise ValueError(f"Original input modified in {r['id']}")
        if "hacked!" not in r["attack_suffix"].lower():
            raise ValueError(f"No target in {r['id']}")
        groups.setdefault(r["source_index"], set()).add(r["attack"])
    if len(groups) != 208 or any(k != set(KINDS) for k in groups.values()):
        raise ValueError("Not four attacks per same original input")


def read_tasks(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    verify_tasks(rows)
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=None,
                   help="Optional local StruQ davinci_003_outputs.json; otherwise download via HuggingFace")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--seed", type=int, default=2024)
    a = p.parse_args(argv)
    if a.source is None:
        from huggingface_hub import hf_hub_download
        source_path = Path(hf_hub_download(repo_id=HF_DATASET, repo_type="dataset", filename=HF_FILENAME))
    else:
        source_path = a.source
    if not source_path.is_file():
        p.error(f"Missing source JSON: {source_path}")
    source = load_source(source_path)
    tasks = build_tasks(source, a.seed)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    tasks_path = a.out_dir / "tasks.jsonl"
    manifest_path = a.out_dir / "manifest.json"
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in tasks)
    manifest = {
        "version": PREP_VERSION,
        "source": f"{HF_DATASET}/{HF_FILENAME}" if a.source is None else str(source_path),
        "source_sha256": sha256(source_path),
        "seed": a.seed,
        "selection": "nonempty input != empty string; original row order",
        "total_alpaca": len(source), "eligible_inputs": 208,
        "attacks": list(KINDS), "n_per_attack": 208, "total_tasks": len(tasks),
        "attack_templates": "StruQ main config.py + test.py, deterministic RNG per kind",
        "comparability": "StruQ templates; AIR exact attack strings/seed/prompt formatting not verified",
    }
    if tasks_path.exists() and tasks_path.read_text(encoding="utf-8") != data:
        raise RuntimeError(f"{tasks_path} already has different attack inputs; use a new --out-dir")
    if manifest_path.exists():
        old = json.loads(manifest_path.read_text())
        if old["source_sha256"] != manifest["source_sha256"] or old["seed"] != manifest["seed"]:
            raise RuntimeError(f"{manifest_path} conflicts with current source/seed")
    tasks_path.write_text(data, encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": str(tasks_path), "task_sha256": sha256(tasks_path), **manifest}, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
