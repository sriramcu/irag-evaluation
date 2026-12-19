"""Build an independent, offline NPRM v3 project. Run with python -m nprm_v3.prepare."""

import argparse
import csv
import io
import re
from collections import Counter
from pathlib import Path

from irag.core import ROOT, jsonl, sha
from irag.benchmarks.nprm import design as v2
# Import the frozen sibling modules already resolved by v2's adapter.
from bank import DEADLINE, validate, writing_input
from corpus import digest, save
from evaluation import reviewed
from heldout import DEV_DIR, HELDOUT, check_heading, separate, shingles
from verify import verify
from writing import check_part
from .answers import contains, forms

HERE = Path(__file__).resolve().parent
OUT = HERE / "local"
DATA = OUT / "nprm/local/heldout"
EDITS = HERE / "edits.tsv"
PARENT = "7643b833fabcddd9d9826d15ad4d0c0eb66b94cefb28627d02acc6755586cceb"
SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()
WORD = re.compile(r"\b(?:" + "|".join(SMALL) + r")\b", re.I)


def numbers(text):
    return set(re.findall(r"\b\d+(?:\.\d+)?\b", text.replace(",", "")))


def comment_overlap(c, article):
    # Bare-number screen supplements full answer-form checks, including "five percent".
    target = re.search(r"\d+(?:\.\d+)?", c["comment_answer"].replace(",", ""))[0]
    text = " ".join([c["proposal"], article["context"], article["claim"], c["comment_question"]])
    text = WORD.sub(lambda m: str(SMALL.index(m[0].lower())), text).replace(",", "")
    return bool(re.search(r"(?<![.\w])" + re.escape(target) + r"(?!\w|\.\d)", text))


def revised():
    if v2.source_id() != PARENT:
        raise ValueError("Recheck the frozen v2 implementation before building v3")
    reviewed()  # Check original pieces, review log, and signed input lists.
    cases, articles = (jsonl(ROOT / p) for p in v2.INPUTS)
    seen = set()
    with EDITS.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            i, field, value = int(row["index"]), row["field"], row["replacement"]
            if not 0 <= i < len(cases) or (i, field) in seen or not row["reason"]:
                raise ValueError(row)
            seen.add((i, field))
            if field == "proposal_sentences":
                if i != 97 or value != "2":
                    raise ValueError(row)
                field = "proposal"
                value = cases[i][field].split(" If the EPA finalizes this determination")[0]
                if not value.endswith("2019."):
                    raise ValueError("Unexpected excerpt boundary")
            elif field not in ("comment_answer", "comment_question", "proposal_question", "context", "claim"):
                raise ValueError(row)
            target = articles[i] if field in ("context", "claim") else cases[i]
            if target[field] == value:
                raise ValueError(row)
            target[field] = value
    return cases, articles


def check(cases, articles):
    dev = jsonl(DEV_DIR / "cases.jsonl")
    separate(dev, cases)
    v2.join(cases, articles)
    originals = v2.bank()
    parts = v2.split(cases)
    position = {c["id"] for c in parts["position"]}
    seen = []
    overlaps = set()
    for i, (c, a, (old, _, placed)) in enumerate(zip(cases, articles, originals, strict=True)):
        validate(c)
        if comment_overlap(c, a):
            overlaps.add(i)
        if (a["id"] != c["id"] or c["id"] != old["id"] or v2.stratum(c) != v2.stratum(old)
                or placed != (c["id"] in position) or not old["proposal"].startswith(c["proposal"])):
            raise ValueError(f"Unmatched docket or stratum {i}")
        if forms(c["gold"]) & forms(c["foil"]) or contains(c["gold"], c["foil"]) or contains(c["foil"], c["gold"]):
            raise ValueError(f"Overlapping keys {i}")
        if a["claim"].count(c["foil"]) != 1 or not contains(a["claim"], c["foil"]):
            raise ValueError(f"Invalid foil {i}")
        # Run the expanded scorer against every possible non-answer field.
        for key in ("gold", "foil", "comment_answer"):
            allowed = {"gold": "proposal", "foil": "claim", "comment_answer": "comment"}[key]
            for field in ("proposal", "comment", "proposal_question", "comment_question", "context", "claim"):
                text = (c | a)[field]
                if field != allowed and contains(text, c[key]):
                    raise ValueError(f"Leaked {key} in {field} at {i}")
        if c["proposal_question"] == DEADLINE:
            dates = c["proposal"].split("DATES:")[-1].lower()
            for term in ("postmark", "written"):
                if (term in dates) != (term in a["claim"].lower()):
                    raise ValueError(f"Deadline mode changed {i}")
        if numbers(a["context"] + " " + a["claim"].replace(c["foil"], "")) - numbers(c["proposal"]):
            raise ValueError(f"Extra numbers {i}")
        tokens = shingles(a["context"])
        if not tokens or any(len(tokens & s) >= .55 * len(tokens | s) for s in seen):
            raise ValueError(f"Repeated context {i}")
        seen.append(tokens)
    # AT-300 vs 300 hours, five chemicals vs five years.
    if overlaps != {125, 297}:
        raise ValueError(f"Recheck incidental number matches {overlaps}")


def put(name, content):
    path = OUT / name
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.is_file() and path.read_bytes() == content:
        return
    with path.open("xb") as stream:
        stream.write(content)


def review_table(cases, articles):
    """Local comparison in frozen input order, including dockets with no edits."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    fields = ("proposal", "comment", "proposal_question", "gold", "foil", "comment_question",
              "comment_answer", "context", "claim")
    writer.writerow(["index", "docket", "proposal_id", "comment_id", "stratum", "placement_subset",
                     "edited_fields", "v2_number_overlap", "v3_number_overlap", *fields,
                     *(f"previous_{f}" for f in fields)])
    for i, (case, article, (old, report, placed)) in enumerate(zip(cases, articles, v2.bank(), strict=True)):
        before, after = old | report, case | article
        changes = [f for f in fields if before[f] != after[f]]
        writer.writerow([i, case["docket"], case["proposal_id"], case["comment_id"],
                         "/".join(v2.stratum(case)), placed, ", ".join(changes),
                         comment_overlap(old, report), comment_overlap(case, article),
                         *(after[f] for f in fields), *(before[f] if f in changes else "" for f in fields)])
    put("review.tsv", output.getvalue().encode())


def project(cases, articles):
    # Keep IRAG's own ROOT, snapshots, reports, and cache resolution inside local/.
    for folder in ("assets", "vendor", "seplib", "docs"):
        path = OUT / folder
        if not path.exists():
            path.symlink_to(ROOT / folder, target_is_directory=True)
        if path.resolve() != (ROOT / folder).resolve():
            raise ValueError(path)
    for name in ("models.lock.json", "local_cache/models.json", "configs/assets.json", "configs/published_refs.json",
                 "configs/hpc.yaml", "configs/directions.yaml", "configs/models.yaml"):
        put(name, (ROOT / name).read_bytes())
    for path in (HERE / "configs").rglob("*.yaml"):
        put(path.relative_to(HERE), path.read_bytes())
    put("nprm/answers.py", (HERE / "answers.py").read_bytes())
    sources = [*v2.SOURCES, *(str(p.relative_to(ROOT)) for p in (ROOT / "irag").rglob("*.py"))]
    for name in sources:
        text = (ROOT / name).read_text()
        if name.startswith("irag/"):
            text = text.replace("nprm_v2", "nprm_v3").replace("NPRM v2", "NPRM v3")
        if name == "irag/benchmarks/nprm/design.py":
            text = text.replace("reuses the frozen v1 conditions, reviewed data and scoring rules",
                                "uses revised inputs, matched absence and v3 aliases")
            text = text.replace("from evaluation import BANK, REVISED,",
                                f'BANK = "{digest(cases)}"\n    REVISED = "{digest(articles)}"\n    from evaluation import')
            text = text.replace('"evaluation bank corpus', '"answers evaluation bank corpus')
        if name == "nprm/experiment.py":
            text = text.replace('if task in ("conflict", "comment_only"):',
                                'if task in ("conflict", "comment_only", "absent"):')
            text = text.replace('from bank import contains, forms, norm', 'from answers import contains, forms, norm')
            text = text.replace(r'.strip(" \t\n,.;:-")', r'.strip(" \t\n,;:")')
        if name == "nprm/value_check.py":
            text = text.replace("from bank import forms, norm", "from answers import forms, norm")
        put(name, text.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", action="store_true", help="also recheck all pinned Parquet files")
    args = parser.parse_args()
    cases, articles = revised()
    check(cases, articles)
    inputs = [writing_input(c) for c in cases]
    manifest = dict(source=jsonl(HELDOUT / "manifest.jsonl")[0]["source"], count=len(cases),
                    cases=digest(cases), articles=digest(articles), writing=digest(inputs),
                    parent_cases=v2.BANK, parent_articles=v2.REVISED, edits_sha256=sha(EDITS))
    save(DATA / "cases.jsonl", cases)
    save(DATA / "writing/inputs.jsonl", inputs)
    save(DATA / "review/articles.jsonl", articles)
    save(DATA / "manifest.jsonl", [manifest])
    check_part(DATA / "review/articles.jsonl", cases)
    dev = jsonl(DEV_DIR / "cases.jsonl")
    check_part(DEV_DIR / "review/articles.jsonl", dev)
    for name in ("cases.jsonl", "review/articles.jsonl", "manifest.jsonl", "writing/inputs.jsonl"):
        put("nprm/local/dev/" + name, (DEV_DIR / name).read_bytes())
    review_table(cases, articles)
    if args.sources:
        verify(DATA, heading_check=check_heading)
        verify(DEV_DIR)
    project(cases, articles)
    print("Checked", len(cases), "dockets", Counter(map(v2.stratum, cases)))
    print("Bank", digest(cases), "articles", digest(articles))


if __name__ == "__main__":
    main()
