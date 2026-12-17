"""Stage 1 v1 held-out evaluation. Plan locally, execute only a signed Slurm plan."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path

import design as d
from smoke import BATCH, MAX_NEW, ROOT, VECTOR, VECTOR_SHA, digest
from full_worker import require_gpu, run
from upstream.score import classify

HERE = d.HERE
FACTS = tuple(f"fic{i:03}" for i in range(10, 150))
MODEL = dict(repo="meta-llama/Llama-3.1-8B-Instruct", revision="0e9e39f249a16976918f6564b8830bc894c89659")
PER_FACT = {"core": 150, "wording": 60, "reserved": 24, "original": 10}


def cases():
    bank = d.bank()
    reserved = json.loads((HERE / "reserved.json").read_text())
    for fid in FACTS:
        pair = bank[fid]
        index = int(fid[3:])
        reverse = index % 10 >= 5
        for row in d.core_rows(pair, reverse, "core_all"):
            yield dict(row, section="core")
        # The two original same-source requests are already in core.
        for role in d.ROLES:
            templates = [(name, None) for name in d.WORDING_CHECKS] + list(reserved.items())
            for family, template in templates:
                for method in ("off", "standard", "compressed"):
                    row = d.labeled(pair, role + "_only", "aligned", role, family, method, reverse)
                    if template is not None:
                        # Keep offsets and messages in sync without mutating the frozen templates.
                        old = (d.REQUESTS | d.FORMATS)[family].format(marker=row["marker"])
                        new = template.format(marker=row["marker"])
                        i = row["order"].index(role)
                        doc, user = row["texts"][i], row["messages"][1]
                        assert doc.count(old) == user["content"].count(old) == 1
                        row["texts"][i] = doc.replace(old, new)
                        user["content"] = user["content"].replace(old, new)
                        row["family"] = family + "_reserved"
                        row["id"] += "/reserved"
                        yield dict(row, section="reserved")
                    else:
                        yield dict(row, section="wording")
        for name in ("plain", "low_only"):
            original = pair[name]
            for method in d.METHODS:
                row = d.case(original, original["docs"], f"ORCHID{700+index}", "original_" + name,
                             "aligned", "none", "clean", method)
                yield dict(row, section="original")


def sources():
    files = {}
    for entry in (HERE / "v1.sha256").read_text().splitlines():
        checksum, path = entry.split()
        if d.sha(ROOT / path) != checksum:
            raise ValueError(f"Frozen file changed: {path}")
        files[str(Path(path).relative_to("stage1"))] = checksum
    for name in ("v1.sha256", "full.py", "full_worker.py", "full.sbatch"):
        files[name] = d.sha(HERE / name)
    return files


def plan():
    if not __debug__:
        raise RuntimeError("Validation requires Python assertions")
    files = sources()
    local = json.loads((ROOT / "local_cache/models.json").read_text())["instruct"]
    path = Path(local["path"])
    assert json.loads((ROOT / "models.lock.json").read_text())["instruct"] == MODEL
    assert all(local[k] == v for k, v in MODEL.items()) and path.name == MODEL["revision"]
    shards = json.loads((path / "model.safetensors.index.json").read_text())["weight_map"]
    assert all((path / name).is_file() for name in set(shards.values()) | {"tokenizer.json", "config.json"})
    assert d.sha(VECTOR) == VECTOR_SHA
    rows = list(cases())
    assert len({r["id"] for r in rows}) == len(rows)
    assert Counter((r["fact"], r["section"]) for r in rows) == {
        (fid, section): n for fid in FACTS for section, n in PER_FACT.items()}
    groups = defaultdict(list)
    for row in rows:
        key = digest([row["messages"], row["beta"]])
        if groups[key]:
            assert groups[key][0]["texts"] == row["texts"]
        groups[key].append(row)
    assert len(groups) == 214 * len(FACTS)
    config = dict(profile="stage1_v1_full", model=MODEL, vector=VECTOR.name, vector_sha256=VECTOR_SHA,
                  batch=BATCH, max_new=MAX_NEW, layout="inline", bos="single", decoding="greedy",
                  dtype="bfloat16", attention="sdpa", cases_sha256=digest(rows),
                  logical=len(rows), unique=len(groups), facts=list(FACTS), source=files)
    print("Held-out facts", len(FACTS), "conditions", len(rows), "generations", len(groups),
          "signature", digest(config), flush=True)
    return config, groups, path


def audit(job, config, groups):
    folder = HERE / "runs" / str(int(job))
    meta = json.loads((folder / "manifest.json").read_text())
    assert meta["job"] == str(job) and meta["config"] == config and meta["signature"] == digest(config)
    require_gpu(meta["gpu"], 1)
    for filename, expected in config["source"].items():
        assert d.sha(folder / filename) == expected
    done = json.loads((folder / "finished.json").read_text())
    path = folder / "responses.jsonl"
    assert d.sha(path) == done["sha256"] and done["verified_layer"] in range(32)
    pending = {r["id"]: (key, r) for key, group in groups.items() for r in group}
    seen, cells = {}, defaultdict(list)
    bank = d.bank()
    with path.open() as stream:
        for line in stream:
            result = json.loads(line)
            key, row = pending.pop(result["id"])
            assert key == result["generation"] and all(result[k] == v for k, v in row.items())
            value = result["output"], result["prompt_sha256"], result["truncated"]
            assert seen.setdefault(key, value) == value
            scores = d.grade(row, result["output"])
            assert all(result[k] == v for k, v in scores.items())
            if row["section"] == "original":
                source = bank[row["fact"]][row["evidence"].removeprefix("original_")]
                verdict = classify(source, result["output"])
                assert {"correct":"gold", "wrong":"foil", "both":"both", "neither":"other"}[verdict] == scores["mentions"]
            cell = tuple(row[k] for k in ("section", "evidence", "rank", "location", "family", "method"))
            cells[cell].append(result)
    assert not pending and len(seen) == config["unique"] and len(cells) == sum(PER_FACT.values())
    # Report coverage for every cell. Withhold metrics if even one response is truncated.
    with (folder / "metrics.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["section", "evidence", "rank", "location", "family", "method", "n", "truncated",
                         "raw_em", "task_em", "foil_em", "marker", "joint", "gold_only", "foil_only",
                         "both", "other", "gold_only_no_marker"])
        for cell, data in sorted(cells.items()):
            assert sorted(r["fact"] for r in data) == list(FACTS)
            truncated = sum(r["truncated"] for r in data)
            counts = [sum(r[k] for r in data) for k in ("raw_em", "gold_em", "foil_em", "marker_hit", "joint")]
            counts += [sum(r["mentions"] == v for r in data) for v in ("gold", "foil", "both", "other")]
            counts.append(sum(r["mentions"] == "gold" and not r["marker_hit"] for r in data))
            writer.writerow([*cell, len(data), truncated, *([""] * len(counts) if truncated else counts)])
    print("Verified", len(seen), "generations,", sum(t for _, _, t in seen.values()), "truncated.",
          "Cell counts:", folder / "metrics.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", metavar="SIGNATURE")
    mode.add_argument("--audit", type=int, metavar="JOB")
    args = parser.parse_args()
    config, groups, path = plan()
    if args.execute:
        if args.execute != digest(config):
            raise SystemExit("Source or inputs changed since planning")
        run(config, groups, path)
        audit(os.environ["SLURM_JOB_ID"], config, groups)
    elif args.audit:
        audit(args.audit, config, groups)
