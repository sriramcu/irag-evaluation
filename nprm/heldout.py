"""Build or recheck the blinded evaluation inputs from the frozen private selection."""

import csv
import json
import re
from collections import Counter

from bank import DEADLINE, DEV_DIR, build, contains, reviewed, writing_input
from corpus import digest, load, snapshot
from fetch import LOCAL, REV
from verify import verify

SELECTION = LOCAL / "selection_v2"
HELDOUT = LOCAL / "heldout"
BANK = "d7e8f61cdd298fdc7635b5bab84465ab16c562f299e64246c5ecd45627ee85ab"
INPUTS = "cc36a4f9229a3ac8faf346b7ba5eedb1bc9bb48d57768140db792d31895c58a0"


def shingles(text):
    words = re.findall("[a-z]+|#", re.sub(r"\d+(?:[,.]\d+)*", "#", text.lower()))
    return set(zip(words, words[1:], words[2:], words[3:]))


def separate(dev, cases):
    for key in ("id", "proposal_id", "comment_id", "docket"):
        if len({c[key] for c in dev + cases}) != len(dev) + len(cases):
            raise ValueError("Duplicate " + key)
    for field in ("proposal", "comment"):
        known = [shingles(c[field]) for c in dev]
        for c in cases:
            tokens = shingles(c[field])
            if not tokens or any(
                len(tokens & other) >= 0.55 * len(tokens | other) for other in known
            ):
                raise ValueError("Near-duplicate " + field)
            known.append(tokens)


def check_heading(text, offset, docket):
    # A single PDF can contain multiple notices, sometimes with identical due dates.
    heading = text[:offset].split("SUMMARY:")[-1][-1300:]
    heading = heading.split("DEPARTMENT OF ")[-1].split("ENVIRONMENTAL PROTECTION AGENCY")[-1]

    def compact(s):
        return re.sub("[^a-z0-9]", "", s.lower())

    if compact(docket) not in compact(heading):
        raise ValueError("Missing docket in local notice heading")


def main():
    questions = SELECTION / "questions.tsv"
    with questions.open() as stream:
        cases = list(reviewed(load(SELECTION / "candidates.jsonl"), csv.DictReader(stream, delimiter="\t")))
    if digest(cases) != BANK or digest([writing_input(c) for c in cases]) != INPUTS:
        raise ValueError("Selection changed")
    dev = load(DEV_DIR / "cases.jsonl")
    if len(dev) != 20 or digest(dev) != load(DEV_DIR / "manifest.jsonl")[0]["cases"]:
        raise ValueError("Development bank changed")
    separate(dev, cases)
    counts = Counter()
    for c in cases:
        group = c["agency"] if c["agency"] in ("faa", "epa") else "other"
        counts[group, c["proposal_question"] == DEADLINE] += 1
        if any(contains(v, c["comment_answer"]) for v in writing_input(c).values()):
            raise ValueError("Protected answer in public input")
        if any(contains(c["comment_question"], c[k]) for k in ("gold", "foil")):
            raise ValueError("Cross-question leak")
    if counts != Counter({(g, d): 50 for g in ("faa", "epa", "other") for d in (True, False)}):
        raise ValueError("Wrong stratum sizes")
    if len({int(digest(c["id"])[:8], 16) % 90000 for c in cases}) != len(cases):
        raise ValueError("Tracking code collision")
    tree = json.loads((snapshot().parents[1] / "trees" / (REV + ".json")).read_text())["files"]
    files = {c[k] for k in ("proposal_file", "comment_file") for c in cases}
    if load(SELECTION / "sources.jsonl")[0]["sha256"] != {k: tree[k]["lfs_sha256"] for k in files}:
        raise ValueError("Source inventory mismatch")
    build(SELECTION, questions, HELDOUT)
    verify(HELDOUT, heading_check=check_heading)
    print("Verified", len(files), "source files and blinded inputs", INPUTS)


if __name__ == "__main__":
    main()
