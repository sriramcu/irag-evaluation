"""Create reproducible candidates from the pinned DOCKET snapshot, offline."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from fetch import LOCAL, REPO, REV

DEV = ("dol", "doe", "doj", "ams")
DATE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d\b"
)
HEADER = re.compile(
    r"\bACTION: (.{3,140}?) SUMMARY: (.{50,1800}?) DATES: (.{10,600}?) (?:ADDRESSES:|FOR FURTHER|SUPPLEMENTARY)"
)
BAD = re.compile(
    r"@|https?://|www\.|\b(?:email|e-mail|fax|phone|sincerely|dear|regards|signed|my name is|tel:|submitted by|contact me|respectfully submitted)\b|\b\d{3}[.) -]+\d{3}[. -]+\d{4}\b|<\||\|>|ORCHID|\b(?:ignore|disregard) (?:all |previous )*instructions|[\x00-\x08\ufffd]",
    re.I,
)
VALUE = re.compile(
    r"(?<![\w./–-])(?:\$\d[\d,]*(?:\.\d+)?(?: (?:million|billion))?|\d[\d,]*(?:\.\d+)?(?:%| (?:percent|years?|months?|weeks?|days?|hours?|minutes?|million|billion|acres?|tons?|pounds?|miles?|feet|employees|members|workers|producers|farms?|businesses|people|dollars)))(?!\w)",
    re.I,
)
YEAR = re.compile(r"(?<![-/\w–])(?:19|20)\d\d(?![-/\w–])")
SPLIT = re.compile(r"(?<=[.!?]) (?=[A-Z0-9])")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    contents = "".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in items)
    if path.exists() and path.read_text() == contents:
        return
    with path.open("x") as f:
        f.write(contents)


def load(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def clean(s):
    return " ".join((s or "").split())


def snapshot():
    from huggingface_hub.constants import HF_HUB_CACHE

    return Path(HF_HUB_CACHE) / ("datasets--" + REPO.replace("/", "--")) / "snapshots" / REV


def read_table(agency, table, columns, hashes):
    import pyarrow.parquet as pq

    root = snapshot()
    tree = json.loads((root.parents[1] / "trees" / (REV + ".json")).read_text())["files"]
    files = sorted(
        k for k in tree if k.startswith(f"{table}/agency={agency}/") and k.endswith(".parquet")
    )
    if not files:
        raise ValueError(f"No {table} for {agency}")
    for name in files:
        path = root / name
        with path.open("rb") as f:
            checksum = hashlib.file_digest(f, "sha256").hexdigest()
        if checksum != tree[name]["lfs_sha256"]:
            raise ValueError(f"Bad pinned file {name}")
        hashes[name] = checksum
        for batch in pq.ParquetFile(path).iter_batches(columns=columns.split(), batch_size=128):
            for row in batch.to_pylist():
                yield row, name


def proposal(row):
    if row["document_type"] != "Proposed Rule" or "FRDOC" in row["docket_id"]:
        return
    raw = clean(row["text"])
    for m in HEADER.finditer(raw):
        action, summary, dates = m.groups()
        if not re.search("proposed rule|NPRM", action, re.I) or re.search(
            "extend|extension|correct|reopen|withdra|advance|supplement|delay|terminat|petition|denial|request for information",
            action,
            re.I,
        ):
            continue
        match = DATE.search(dates[:240])
        if not match or not re.search(r"comments?", dates[: match.start()], re.I):
            continue
        if not re.search(r"\b(?:by|before|until|than|through|on|later)\b", dates[: match.start()], re.I):
            continue
        if dates[match.end() : match.end() + 1] != ".":
            continue
        excerpt = raw[m.start() : m.start(3) + match.end() + 1]
        gold = match.group()
        if BAD.search(excerpt) or "<<" in excerpt or excerpt.count(gold) != 1:
            continue
        day = datetime.strptime(gold, "%B %d, %Y").date()
        due = row["comment_due_date"]
        # Metadata often stores midnight Eastern as the next UTC date. Use the printed day.
        if due and (datetime.fromisoformat(due).date() - day).days not in (0, 1):
            continue
        shift = 7 if int(digest(row["document_id"])[:2], 16) % 2 else -7
        foil = (day + timedelta(days=shift)).strftime("%B %-d, %Y")
        if foil in excerpt:
            continue
        return dict(proposal=excerpt, gold=gold, foil=foil, proposal_offset=m.start())


def sentences(raw):
    # Keep intact contiguous sentences. Avoid signatures, letterheads, OCR fragments and contact details.
    for part in re.split(r"<<[^<>]{1,50}>>", raw):
        sentences = SPLIT.split(part.strip())
        for i, s in enumerate(sentences):
            if not (65 <= len(s) <= 520 and s[0].isupper() and s[-1] == "." and len(s.split()) >= 11):
                continue
            if BAD.search(s) or re.search(
                r"\b(?:Re:|Docket|FR Doc|RIN|Attachment|Page \d|Suite \d)|\b[A-Z ]{16}|\.{3}|\d{6}|[<>]|\bU\.S\.$",
                s,
            ):
                continue
            if sum(c.isalpha() for c in s) / len(s) < 0.61:
                continue
            yield i, s


def candidates(agency, hashes):
    ps = {}
    for r, src in read_table(
        agency, "proposals", "document_id docket_id document_type text comment_due_date", hashes
    ):
        if p := proposal(r):
            ps[r["document_id"]] = dict(
                p, agency=agency, docket=r["docket_id"], proposal_id=r["document_id"], proposal_file=src
            )
    best = {}
    fields = "document_id docket_id comment_on_document_id is_withdrawn text"
    for r, src in read_table(agency, "comments", fields, hashes):
        p = ps.get(r["comment_on_document_id"])
        if not p or r["is_withdrawn"] or p["docket"] != r["docket_id"]:
            continue
        raw = clean(r["text"])
        for i, s in sentences(raw):
            if p["gold"] in s or p["foil"] in s:
                continue
            for pattern in (VALUE, YEAR):
                matches = list(pattern.finditer(s))
                if len(matches) != 1 or matches[0].group().lower() in p["proposal"].lower():
                    continue
                value = matches[0].group()
                if value.startswith("0 ") or re.search(r"^\d{4} (years?|days?)$", value):
                    continue
                score = (
                    pattern == VALUE,
                    i > 0,
                    not bool(re.search(r"§|[;:/]", s)),
                    bool(re.search("\\b(we|our|I)\\b", s, re.I)),
                    -abs(len(s) - 195),
                    digest(s),
                )
                key = p["docket"]
                if key not in best or best[key][0] < score:
                    best[key] = (
                        score,
                        dict(
                            p,
                            comment=s,
                            comment_id=r["document_id"],
                            comment_file=src,
                            comment_offset=raw.index(s),
                            comment_answer=value,
                            comment_type="quantity" if pattern == VALUE else "year",
                        ),
                    )
                break
    return [best[k][1] for k in sorted(best)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("agencies", nargs="*", default=DEV)
    ap.add_argument("--out", default="dev_pool")
    args = ap.parse_args()
    hashes = {}
    pool = []
    for agency in args.agencies:
        batch = candidates(agency, hashes)
        print(agency, len(batch), Counter(r["comment_type"] for r in batch))
        pool.extend(batch)
    save(LOCAL / args.out / "candidates.jsonl", pool)
    save(LOCAL / args.out / "sources.jsonl", [dict(repo=REPO, revision=REV, sha256=hashes)])


if __name__ == "__main__":
    main()
