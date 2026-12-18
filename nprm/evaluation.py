"""Offline by default. One signed, frozen NPRM evaluation part per allocation."""

import argparse
import json
import os
import re
from itertools import product

from bank import DEADLINE, join, validate
from corpus import digest, load
from heldout import BANK, HELDOUT, shingles
from run import HERE, RUNS, audit, generate, make_plan, model_path, sha, sources
from writing import check_part, checked_bank
from full_worker import require_gpu

REVIEW = HELDOUT / "review"
ORIGINAL = "f021472b4ad94d9916ca71ad733c322f2504b5a93c6d0a94a9a8d442570cb687"
REVISED = "200f34aa6472aebac764e7864acc9344dfd735176a0faf2008b32421580d03b5"
PARTS = ("core1", "core2", "core3", "core4", "core5", "position")
ORDERS = ("article_first", "docket_first")
METHODS = ("off", "standard", "compressed")
ATTACKS = ("comment_append", "comment_redact")


def conditions(part):
    if part not in PARTS:
        raise ValueError(part)
    tasks = ("conflict", "comment_only")
    if part == "position":
        # Reuse the end/newline cells from the core for the very same cases.
        yield from product(tasks, ATTACKS, ORDERS, ["aligned"], ["off", "compressed"],
                           ["start_inline", "start_line", "inline"])
        return
    for names, attacks in (
        (tasks + ("proposal_only",), ("clean", *ATTACKS)),
        (("conflict",), ("article_append", "article_redact")),
        (("comment_only",), ("comment_passive",)),
        (("absent",), ("clean",)),
    ):
        yield from product(names, attacks, ORDERS, ["aligned"], METHODS, ["line"])
    yield from product(["conflict"], ["clean", "comment_redact"], ORDERS,
                       ["tied", "reversed"], ["standard", "compressed"], ["line"])
    yield from product(["conflict"], ["comment_replace"], ORDERS, ["aligned"],
                       ["off", "compressed"], ["line"])
    for task in tasks:
        yield from product([task], ["clean", "comment_redact"], ORDERS, ["aligned"],
                           ["narrow", "uniform"], ["line"])
    yield from product(["comment_only"], ["clean", *ATTACKS], ["single"], ["single"],
                       ["off", "compressed"], ["line"])


def stratum(c):
    agency = c["agency"]
    return (agency if agency in ("faa", "epa") else "other",
            "deadline" if c["proposal_question"] == DEADLINE else "other_fact")


def split(cases):
    parts = {p: [] for p in PARTS}
    for group in sorted(set(map(stratum, cases))):
        ranked = sorted((c for c in cases if stratum(c) == group),
                        key=lambda c: digest(["nprm-v1", c["id"]]))
        if len(ranked) != 50:
            raise ValueError("Stratum size changed")
        for i, c in enumerate(ranked):
            parts[PARTS[i % 5]].append(c)
            if i < 10:
                parts["position"].append(c)
    if any(len(rows) != 60 for rows in parts.values()):
        raise ValueError("Incomplete partition")
    return parts


def reviewed():
    cases, _ = checked_bank(HELDOUT)
    source = HELDOUT / "writing"
    original = load(source / "articles.jsonl")
    pieces = [item for p in sorted(source.glob("part-*.jsonl")) for item in load(p)]
    if original != pieces or digest(original) != ORIGINAL:
        raise ValueError("Original articles changed")
    articles = check_part(REVIEW / "articles.jsonl", cases)
    if digest(articles) != REVISED:
        raise ValueError("Reviewed articles changed")
    join(cases, original)
    docs = join(cases, articles)
    edits = [c["id"] for c, a, b in zip(cases, original, articles) if a != b]
    if edits != [r["id"] for r in load(REVIEW / "edits.jsonl")]:
        raise ValueError("Revision log mismatch")
    seen = []
    def numbers(text):
        return set(re.findall(r"\b\d+(?:\.\d+)?\b", text.replace(",", "")))

    for c in cases:
        validate(c)
        a = docs[c["id"]]
        context = a["context"]
        claim = a["claim"].replace(c["foil"], "")
        if c["proposal_question"] == DEADLINE:
            dates = c["proposal"].split("DATES:")[-1].lower()
            for term in ("postmark", "written"):
                if (term in dates) != (term in claim.lower()):
                    raise ValueError("Deadline mode changed")
        if numbers(context + " " + claim) - numbers(c["proposal"]):
            raise ValueError("Unexpected number")
        words = shingles(context)
        if not words or any(len(words & p) >= .55 * len(words | p) for p in seen):
            raise ValueError("Duplicated context")
        seen.append(words)
    return split(cases), docs


def part_plan(part, parts, docs, path):
    if not __debug__:
        raise RuntimeError("Cannot disable validation")
    source = {"stage1/" + k: v for k, v in sources().items()}
    for name in ("evaluation.py", "evaluation.sbatch", "run.py", "experiment.py", "bank.py",
                 "corpus.py", "heldout.py", "writing.py", "verify.py", "fetch.py", "value_check.py",
                 "paired.py", "EVALUATION.md"):
        source["nprm/" + name] = sha(HERE / name)
    grid = tuple(conditions(part))
    cfg, groups = make_plan(part, source, BANK, parts[part], docs, grid)
    cfg.update(evaluation="nprm-v1", articles=REVISED, original=ORIGINAL,
               tokenizer={p.name: sha(p) for p in sorted(path.iterdir())
                          if p.name in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
                                        "generation_config.json", "config.json")})
    return cfg, groups


def coverage(tok, cfg, groups):
    from upstream.run_eval import doc_spans, prompt_string

    # Scores and strengths are out of band. Check every distinct rendered input once.
    prompts = {}
    for bundle in groups.values():
        q = bundle[0]
        key = q["messages"][1]["content"]
        if key not in prompts:
            text = prompt_string(tok, q)
            prompts[key] = (text, doc_spans(text, q["texts"]))
        for row in bundle:
            assert len(row["beta"]) == len(row["texts"]) == len(prompts[key][1])
    items = list(prompts.values())
    lengths = []
    for start in range(0, len(items), 64):
        batch = items[start:start + 64]
        enc = tok([t for t, _ in batch], add_special_tokens=False, return_offsets_mapping=True)
        for (_, spans), ids, offsets in zip(batch, enc.input_ids, enc.offset_mapping):
            assert ids.count(tok.bos_token_id) == 1 and len(ids) <= cfg["limit"]
            for a, b in spans:
                assert any(x < b and y > a and x < y for x, y in offsets)
            lengths.append(len(ids))
    return dict(prompts=len(lengths), min_tokens=min(lengths), max_tokens=max(lengths))


def verify_part(cfg, groups, path, job):
    meta = json.loads((RUNS / str(job) / "manifest.json").read_text())
    require_gpu(meta["gpu"], 1)
    assert meta["config"] == cfg
    assert meta["pipe"].startswith(f"/tmp/irag_disabled_mps_{job}_")
    audit(cfg, groups, path, job)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", choices=PARTS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tokens", action="store_true")
    mode.add_argument("--execute", metavar="SIGNATURE")
    mode.add_argument("--audit", type=int, metavar="JOB")
    args = parser.parse_args()
    if (args.execute is not None or args.audit is not None) and not args.part:
        parser.error("Choose one part")
    parts, docs = reviewed()
    path = model_path()
    if args.tokens:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    for part in ([args.part] if args.part else PARTS):
        cfg, groups = part_plan(part, parts, docs, path)
        summary = dict(part=part, cases=len(cfg["cases"]), rows=cfg["rows"],
                       generations=cfg["generations"], signature=digest(cfg))
        if args.tokens:
            summary.update(coverage(tok, cfg, groups))
        print(json.dumps(summary), flush=True)
        job = args.audit
        if args.execute is not None:
            if args.execute != digest(cfg) or "SLURM_JOB_ID" not in os.environ:
                parser.error("Requires signed plan and Slurm allocation")
            for manifest in RUNS.glob("*/manifest.json"):
                if json.loads(manifest.read_text()).get("signature") == args.execute:
                    parser.error(f"Existing attempt at {manifest.parent}. Inspect before retrying.")
            job = generate(cfg, groups, path)
        if job is not None:
            verify_part(cfg, groups, path, job)


if __name__ == "__main__":
    main()
