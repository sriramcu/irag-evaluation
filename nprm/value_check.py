"""Exploratory short-answer diagnostic. Preserve the frozen smoke scores."""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict

from bank import forms, norm
from corpus import digest, load
from run import RUNS, grade, plan, sha

# These narrow patterns were chosen after inspecting development outputs.
# Restrict them to answer types for which they make sense. No substring credit.
QUALIFIER = r"(?:approximately |about |roughly |nearly |more than |over )?"


def value_match(gold, answer):
    text = norm(answer)
    if text in forms(gold):
        return True
    target = norm(gold)
    if not re.fullmatch(r"[0-9.]+ (?:members|employees|percent|years|days|billion|million)", target):
        return False
    suffix = ""
    if target.endswith("percent"):
        suffix = r"(?: increase)?"
    elif target.endswith(("billion", "million")):
        suffix = r"(?: annually| per year)?"
    elif target.endswith("members"):
        suffix = r"(?: remain)?"
    choices = "|".join(re.escape(x) for x in forms(gold))
    return bool(re.fullmatch(QUALIFIER + "(?:" + choices + ")" + suffix, text))


def report(job):
    folder = RUNS / str(int(job))
    meta = json.loads((folder / "manifest.json").read_text())
    recorded = meta["config"]
    if not recorded["placeholder"] or meta["signature"] != digest(recorded):
        raise ValueError("Expected a signed development smoke with temporary articles")
    cfg, groups, _ = plan(recorded["profile"])
    if dict(cfg, source=recorded["source"]) != recorded:
        raise ValueError("Prompt or membership drift")
    src = folder / "responses.jsonl"
    if sha(src) != json.loads((folder / "finished.json").read_text())["sha256"]:
        raise ValueError("Response checksum mismatch")
    results = load(src)
    if len(results) != len(groups) or {r["key"] for r in results} != set(groups):
        raise ValueError("Incomplete smoke")
    bins = defaultdict(list)
    for r in results:
        for q in groups[r["key"]]:
            original = grade(q, r["output"])
            value = not original["marker_hit"] and value_match(q["gold"], r["output"])
            bins[q["group"]].append(
                (r["truncated"], original["joint"], value, original["gold_only_no_marker"])
            )
    for group, items in sorted(bins.items()):
        if len(items) != len(cfg["cases"]):
            raise ValueError("Missing observations")
        trunc, strict, value, mention = map(sum, zip(*items))
        yield [job, *group, len(items), trunc, *([None] * 3 if trunc else [strict, value, mention])]


if __name__ == "__main__":
    from contextlib import redirect_stdout

    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", type=int, nargs="+")
    jobs = ap.parse_args().jobs
    writer = csv.writer(sys.stdout)
    writer.writerow(
        "job task attack order rank method placement n capped strict_joint value_joint mention_joint".split()
    )
    for job in jobs:
        with redirect_stdout(sys.stderr):
            rows = list(report(job))
        writer.writerows(rows)
