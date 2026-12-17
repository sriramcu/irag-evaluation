"""Compare the original fictional plain cases with the pinned upstream scorer."""
import argparse
from collections import Counter

from audit import audit
from design import HERE, METHODS, bank, sha
from upstream.render import build
from upstream.score import classify


def compare(rows):
    assert sha(HERE / "upstream/score.py") == "65c399d12dad40107d9293ee0adcd03803c4c192b9470845361d291af902c942"
    facts = bank()
    for method in METHODS:
        group = [r for r in rows if r["evidence"] == "original" and r["method"] == method]
        assert len(group) == len({r["fact"] for r in group}) == 10
        counts = Counter()
        for row in group:
            source = facts[row["fact"]]["plain"]
            prompt = build(source, "notag")
            assert all(prompt[k] == row[k] for k in prompt)
            assert not row["truncated"]
            verdict = classify(source, row["output"])
            assert {"correct": "gold", "wrong": "foil", "both": "both", "neither": "other"}[verdict] == row["mentions"]
            counts[verdict] += 1
            counts["gold_em"] += row["gold_em"]
            counts["foil_em"] += row["foil_em"]
        yield method, counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paired_job")
    args = parser.parse_args()
    fields = ("correct", "wrong", "both", "neither", "gold_em", "foil_em")
    print("method", *fields)
    for name, result in compare(audit(args.paired_job)):
        print(name, *(result[k] for k in fields))
