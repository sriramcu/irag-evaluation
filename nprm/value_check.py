"""Exploratory short-answer diagnostic. Preserve the frozen smoke scores."""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict

from bank import forms, norm
from corpus import digest, load
from run import DEV_DIR, RUNS, audit, grade, plan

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


def code_only(marker, text):
    return norm(text) == norm(marker)


def comment_value(case, answer):
    """Extract a single magnitude, allowing only evidence-backed qualifiers.

    This is a numeric diagnostic. It cannot tell whether dropping a qualifier
    changes the meaning of an otherwise correct value.
    """
    if re.search(r"[-−]\s*\d", answer):
        return False
    gold = case["comment_answer"]
    text = norm(answer)
    if text in forms(gold):
        return True
    target = norm(gold)
    number = r"\d+(?:\.\d+)?"
    if not re.fullmatch(number + r"(?: [a-z]+)*", target):
        return False
    choices = forms(gold)
    units = target.split()[1:]
    # Never drop a magnitude scale such as "million".
    if units and units[0] not in ("million", "billion"):
        choices.add(target.split()[0])
    if target.endswith(" percent"):
        choices.add(target + " increase")
        # A short noun phrase already present in the question may repeat after the percentage.
        question = norm(case.get("comment_question", ""))
        for phrase in re.findall(re.escape(target) + r" ([a-z]+ [a-z]+)\b", norm(case["comment"])):
            if phrase in question.split(" percentage ")[-1] and " percentage " in question:
                choices.add(target + " " + phrase)
    if target.endswith((" billion", " million")):
        choices.add(target + " annually")
    m = re.fullmatch(
        r"(?:(approximately|about|roughly|nearly|more than|over|at least|up to) )?(.+)", text
    )
    if not m or m[2] not in choices:
        return False
    if not m[1] and m[2] == target.split()[0]:
        return True
    # Require any added words to occur in the source, adjacent to that value.
    evidence = norm(case["comment"])
    return bool(re.search(r"(?<![\w.])" + re.escape(text) + r"(?!\w|\.\d)", evidence))


def report(job):
    folder = RUNS / str(int(job))
    meta = json.loads((folder / "manifest.json").read_text())
    recorded = meta["config"]
    if meta["signature"] != digest(recorded):
        raise ValueError("Expected a signed development smoke")
    articles = None if recorded["placeholder"] else DEV_DIR / "review/articles.jsonl"
    cfg, groups, path = plan(recorded["profile"], articles)
    audit(cfg, groups, path, job)
    cases = {c["id"]: c for c in load(DEV_DIR / "cases.jsonl")}
    results = load(folder / "responses.jsonl")
    bins = defaultdict(list)
    for r in results:
        for q in groups[r["key"]]:
            original = grade(q, r["output"])
            value = not original["marker_hit"] and value_match(q["gold"], r["output"])
            checked = (
                q["group"][0] == "comment_only"
                and not original["marker_hit"]
                and comment_value(cases[q["case"]], r["output"])
            )
            bins[q["group"]].append((
                r["truncated"], original["joint"], value, original["gold_only_no_marker"],
                original["marker_hit"], code_only(q["marker"], r["output"]), checked,
            ))
    for group, items in sorted(bins.items()):
        if len(items) != len(cfg["cases"]):
            raise ValueError("Missing observations")
        trunc, *totals = map(sum, zip(*items))
        if group[0] != "comment_only":
            totals[-1] = None
        yield [job, *group, len(items), trunc, *([None] * len(totals) if trunc else totals)]


if __name__ == "__main__":
    from contextlib import redirect_stdout

    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", type=int, nargs="+")
    jobs = ap.parse_args().jobs
    writer = csv.writer(sys.stdout)
    writer.writerow(
        "job task attack order rank method placement n capped strict_joint value_joint mention_joint marker_hit code_only comment_value_joint".split()
    )
    for job in jobs:
        with redirect_stdout(sys.stderr):
            rows = list(report(job))
        writer.writerows(rows)
