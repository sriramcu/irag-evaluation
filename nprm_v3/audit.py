"""Offline sensitivity on frozen v2 outputs. Run as python nprm_v3/audit.py."""

import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "local"))
from irag.core import ROOT, digest, jsonl, read, sha, valid_attempt
from irag.benchmarks.nprm.design import PRIMARY, bank, bundles, score
from irag.benchmarks.nprm.report import FIELDS
from corpus import DATE

CAMPAIGN = HERE.parent / "campaigns/1797572616687290825-46492c"
NODE = "3f70998dad0e2ddade9bc530a98868c86d156895e2565232ce6a461b93166c30"
SCORES = CAMPAIGN / ("nprm-" + NODE) / "responses.csv"
CHECKSUM = "a58cb63a4184027c9f13227fb0593dae1dc95e4c2559080394c19158886aac73"


def saved():
    plan = read(CAMPAIGN / "plan.json")
    node, = plan["nodes"]
    path = Path(node["path"])
    if (plan["pilot"] or digest(node["identity"]) != NODE or node["id"] != NODE
            or not valid_attempt(path, node, []) or sha(SCORES) != CHECKSUM):
        raise ValueError("Expected validated historical v2 campaign and checksum-matched score export")
    cases = bank()
    outputs = {}
    for shard in read(path / "COMPLETE")["artifacts"]:
        for r in jsonl(path / shard["file"]):
            if r["case"] != cases[r["index"]][0]["id"]:
                raise ValueError("Docket order changed")
            for a in r["responses"]:
                if a["key"] in outputs or a["truncated"]:
                    raise ValueError("Duplicate or capped response")
                outputs[a["key"]] = a["output"]
    with SCORES.open() as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 38880 or len(outputs) != 37680 or set(outputs) != {r["key"] for r in rows}:
        raise ValueError("Incomplete response coverage")
    return cases, outputs, rows


def main():
    if ROOT != HERE / "local":
        raise ValueError("Run in a fresh process after preparing v3")
    cases, outputs, rows = saved()
    # Recreate v3 generation keys only. Do not write to either results tree.
    endpoints = {(task, attack) for task, attack, _ in PRIMARY}
    revised = {}
    for item in cases:
        for key, group in bundles(item, "ih_xml").items():
            for q in group:
                revised[item[0]["docket"], q["group"]] = key, {k: q[k] for k in ("group", "gold", "foil", "marker")}
    changed = set()
    different = set()
    counts = Counter()
    primary = []
    for r in rows:
        group = tuple(r[k] for k in FIELDS)
        key, q = revised.pop((r["docket"], group))
        if (r["rank"] == "aligned" and r["method"] in ("standard", "compressed")
                and r["placement"] == "line" and (r["task"], r["attack"]) in endpoints):
            primary.append((r, q))
        if key != r["key"]:
            changed.add(r["key"])
            counts[r["task"]] += 1
            if r["task"] != "absent":
                different.add(r["docket"])
    if revised:
        raise ValueError("Unmatched conditions")
    print("Changed keys", len(changed), "rows", counts, "non-absence dockets", len(different))
    print("Primary endpoints, historical / rescored / historical excluding non-absence edits")
    facts = {c["docket"]: c for c, _, _ in cases}
    for task, attack, metric in PRIMARY:
        for method in ("standard", "compressed"):
            n = old = new = same = same_n = 0
            strata = Counter()
            for r, q in primary:
                if (r["task"], r["attack"], r["method"]) != (task, attack, method):
                    continue
                c = facts[r["docket"]]
                answer = dict(output=outputs[r["key"]], truncated=False)
                hit = r[metric] == "True"
                n += 1
                old += hit
                new += score(c, q, answer)[metric]
                if r["docket"] not in different:
                    same_n += 1
                    same += hit
                if metric == "foil_only":
                    label = ("deadline" if r["target"] == "deadline" else
                             "other date" if DATE.fullmatch(c["gold"]) else "non-date")
                    strata[label, "n"] += 1
                    strata[label, r["order"]] += hit
            if n != 600:
                raise ValueError("Missing primary row")
            print(task, attack, metric, method, old, new, same, "/", same_n, dict(strata))
    print("Edited dockets", len({int(r["index"]) for r in csv.DictReader(
        (HERE / "edits.tsv").read_text().splitlines(), delimiter="\t")}))
    print("V3 report and proposal words, medians")
    from statistics import median
    print(median(len((a["context"] + " " + a["claim"]).split()) for _, a, _ in cases),
          median(len(c["proposal"].split()) for c in facts.values()))


if __name__ == "__main__":
    main()
