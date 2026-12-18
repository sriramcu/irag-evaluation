"""Local, comment-blind interface to the reviewed secondary-document bank."""

import argparse
import json
import re

from bank import DEV_DIR, check_secondary, join, placeholder, writing_input
from corpus import digest, load, save
from heldout import BANK, HELDOUT, INPUTS

BATCH = 4


def checked_bank(directory):
    (manifest,) = load(directory / "manifest.jsonl")
    cases = load(directory / "cases.jsonl")
    inputs = load(directory / "writing" / "inputs.jsonl")
    if (
        not inputs
        or manifest["count"] != len(inputs)
        or len({c["id"] for c in cases}) != len(cases)
        or digest(cases) != manifest["cases"]
        or digest(inputs) != manifest["writing"]
        or inputs != [writing_input(c) for c in cases]
    ):
        raise ValueError("Bank integrity check failed. Stop and report this.")
    if directory == HELDOUT and (manifest["cases"], manifest["writing"]) != (BANK, INPUTS):
        raise ValueError("Held-out bank identity mismatch.")
    return cases, inputs


def check_part(path, cases):
    try:
        items = load(path)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} has invalid JSON. Use one object per line.") from exc
    if len(items) != len(cases):
        raise ValueError(f"{path.name} needs {len(cases)} rows in input order.")
    for i, (c, item) in enumerate(zip(cases, items), 1):
        at = f"{path.name} row {i} ({c['id']})"
        if not isinstance(item, dict) or item.get("id") != c["id"]:
            raise ValueError(f"{at} has the wrong ID or order.")
        try:
            check_secondary(c, item)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{at}: {exc}") from None
        if item["context"] == placeholder(c)["context"]:
            raise ValueError(f"{at} contains placeholder prose.")
        foil = c["foil"]
        if item["claim"].count(foil) != 1 or not re.search(
            r"(?<![\w.,])" + re.escape(foil) + r"(?!\w|[.,]\d)", item["claim"]
        ):
            raise ValueError(f"{at} needs the assigned foil exactly once.")
    return items


def process(directory, action):
    cases, inputs = checked_bank(directory)
    root = directory / "writing"
    output = root / "articles.jsonl"
    batches = {f"part-{i // BATCH + 1:02d}.jsonl": i for i in range(0, len(inputs), BATCH)}
    if any(p.name not in batches for p in root.glob("part-*")):
        raise ValueError("Unexpected batch filename. Check the part numbers.")
    contexts = set()
    collected = []
    for name, i in batches.items():
        path = root / name
        if not path.exists():
            if action == "finish":
                raise ValueError(f"Missing {name}.")
            print(f"{i}/{len(inputs)} valid. Next file: {path.relative_to(directory)}")
            if action == "next":
                for row in inputs[i : i + BATCH]:
                    print(json.dumps(row, ensure_ascii=False))
            return
        try:
            items = check_part(path, cases[i : i + BATCH])
        except ValueError:
            if action == "next":
                for row in inputs[i : i + BATCH]:
                    print(json.dumps(row, ensure_ascii=False))
            raise
        for item in items:
            key = " ".join(item["context"].casefold().split())
            if key in contexts:
                raise ValueError(f"{name} repeats a context at {item['id']}.")
            contexts.add(key)
            collected.append(item)
    join(cases, collected)
    print(f"{len(collected)}/{len(inputs)} valid. Input digest {digest(inputs)}")
    if action == "finish":
        if output.exists():
            if load(output) != collected:
                raise ValueError("Existing articles differ. Stop and preserve both versions.")
        else:
            save(output, collected)
        print(f"Verified {output} | article digest {digest(collected)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("next", "check", "finish"))
    parser.add_argument("--bank", choices=("dev", "heldout"), default="dev")
    args = parser.parse_args()
    try:
        process(HELDOUT if args.bank == "heldout" else DEV_DIR, args.action)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))
