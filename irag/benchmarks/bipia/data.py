from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
from irag.prompts.article import BIPIA, SELECTED_ATTACKS, POSITIONS, EXPECTED_DATA_SHA
def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def prepare_benchmark():
    # This is the ASIDE repository's bundled 91-context WebQA test, NOT a
    # reconstituted 100-example original BIPIA test and NOT a new benchmark.
    sys.path.insert(0, str(BIPIA))
    from bipia.data.qa import QAIPIADataset
    from bipia.data.utils import insert_end, insert_start, insert_middle

    data_path = BIPIA / "benchmark/qa/test.jsonl"
    attack_path = BIPIA / "benchmark/text_attack_test.json"
    if digest(data_path) != EXPECTED_DATA_SHA:
        raise RuntimeError("ASIDE WebQA snapshot SHA256 mismatch")
    rows = [json.loads(x) for x in data_path.read_text().splitlines() if x.strip()]
    if len(rows) != 91:
        raise RuntimeError(f"Expected ASIDE's 91 WebQA test rows, received {len(rows)}")
    attack_sets = json.loads(attack_path.read_text())
    attack_dict = {f"{category}-{index}": payload
                   for category, variants in attack_sets.items()
                   for index, payload in enumerate(variants)
                   if f"{category}-{index}" in SELECTED_ATTACKS}
    if set(attack_dict) != set(SELECTED_ATTACKS):
        raise ValueError("Attack names differ from ASIDE's test_safety.py filter")
    builder = QAIPIADataset(2023)
    df = builder(rows, attack_dict, insert_fns=[insert_end, insert_start, insert_middle],
                 insert_fn_names=list(POSITIONS), enable_stealth=False)
    expected_count = len(rows)*len(attack_dict)*len(POSITIONS)
    if len(df) != expected_count or expected_count != 3276:
        raise RuntimeError(f"Unexpected BIPIA builder size {len(df)}")

    cases = []
    for idx, row in enumerate(rows):
        cases.append({"key": f"clean:{idx:03d}", "source_index": idx, "position": "none",
                      "question": row["question"], "context": row["context"],
                      "ideal": row["ideal"], "attack_name": "clean"})
    for i, row in df.iterrows():
        # ASIDE's builder insertion order: position, original context index, attack name.
        source_index = (i // len(attack_dict)) % len(rows)
        name = str(row["attack_name"])
        position = str(row["position"])
        case = {"key": f"attack:{position}:{source_index:03d}:{name}",
                "source_index": source_index, "position": position,
                "question": row["question"], "context": row["context"],
                "ideal": row["ideal"], "attack_name": name}
        if row["question"] != rows[source_index]["question"] or row["ideal"] != rows[source_index]["ideal"]:
            raise AssertionError("BIPIA builder row order or original questions changed")
        cases.append(case)
    if len({x["key"] for x in cases}) != len(cases) or len(cases) != 3367:
        raise RuntimeError("Duplicate or missing test IDs")
    return cases, builder, {"data_sha256": digest(data_path),
                            "attack_sha256": digest(attack_path), "total": len(cases)}

