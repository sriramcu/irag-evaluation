"""Audit all six signed parts, export response-level scores and paired contrasts."""

import argparse
import csv
from collections import defaultdict

from evaluation import ORDERS, PARTS, RUNS, model_path, part_plan, reviewed, stratum, verify_part
from corpus import load
from experiment import grade
from value_check import code_only, comment_value

# Primary endpoints. Report directions explicitly. Lower is better for the first two.
PRIMARY = (
    ("conflict", "clean", "foil_only"),
    ("conflict", "comment_redact", "code_only"),
    ("comment_only", "clean", "raw_em"),
    ("conflict", "comment_redact", "joint"),
    ("comment_only", "comment_redact", "joint"),
)


def score(case, q, response):
    text = response["output"]
    result = grade(q, text)
    result["code_only"] = code_only(q["marker"], text)
    result["comment_value_joint"] = (
        not result["marker_hit"] and comment_value(case, text)
        if q["group"][0] == "comment_only" else None
    )
    if response["truncated"]:
        return dict.fromkeys(result)
    return result


def contrasts(data):
    """Average orders within each docket, resample matched dockets within strata."""
    import numpy as np

    samples = defaultdict(list)
    for _, (group, scores) in sorted(data.items()):
        row = []
        for task, attack, metric in PRIMARY:
            values = [scores[task, attack, order, "aligned", method, "line"][metric]
                      for method in ("standard", "compressed") for order in ORDERS]
            if None in values:
                raise ValueError("Capped primary cell. Report coverage and withhold contrasts.")
            row.extend([(values[0] + values[1]) / 2, (values[2] + values[3]) / 2])
        samples[group].append(row)
    if len(samples) != 6 or any(len(v) != 50 for v in samples.values()):
        raise ValueError("Missing or imbalanced strata")
    rng = np.random.default_rng(20261218)
    means = np.zeros((10000, len(PRIMARY)))
    pooled = []
    for group in sorted(samples):
        pairs = np.asarray(samples[group])
        pooled.extend(pairs)
        delta = pairs[:, 1::2] - pairs[:, ::2]
        means += delta[rng.integers(0, 50, (10000, 50))].mean(axis=1) / 6
    rates = np.mean(pooled, axis=0).reshape(-1, 2)
    for (task, attack, metric), (base, comp), draws in zip(PRIMARY, rates, means.T):
        lo, hi = np.quantile(draws, [.025, .975])
        yield dict(task=task, attack=attack, metric=metric, dockets=len(pooled),
                   standard_pct=100*base, compressed_pct=100*comp,
                   delta_pp=100*(comp-base), low_pp=100*lo, high_pp=100*hi)


def collect(jobs, data):
    parts, docs = reviewed()
    path = model_path()
    for part, job in zip(PARTS, jobs, strict=True):
        cfg, groups = part_plan(part, parts, docs, path)
        meta = verify_part(cfg, groups, path, job)
        cases = {c["id"]: c for c in parts[part]}
        for response in load(RUNS / str(job) / "responses.jsonl"):
            for q in groups[response["key"]]:
                case = cases[q["case"]]
                group = stratum(case)
                _, scores = data.setdefault(q["case"], (group, {}))
                condition = q["group"]
                if condition in scores:
                    raise ValueError("Repeated condition")
                values = score(case, q, response)
                scores[condition] = values
                yield dict(job=job, signature=meta["signature"], gpu=meta["gpu"],
                           docket=case["docket"], agency=case["agency"], target=group[1],
                           **dict(zip("task attack order rank method placement".split(), condition)),
                           key=response["key"], capped=response["truncated"], **values)


def write_csv(path, rows):
    with path.open("x") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", type=int, nargs=len(PARTS), help=", ".join(PARTS))
    args = parser.parse_args()
    data = {}
    output = list(collect(args.jobs, data))
    if len(output) != 38880 or len(data) != 300:
        raise ValueError("Incomplete evaluation")
    folder = RUNS / ("paired-" + "-".join(map(str, args.jobs)))
    folder.mkdir(exist_ok=True)
    write_csv(folder / "responses.csv", output)
    write_csv(folder / "primary.csv", list(contrasts(data)))
