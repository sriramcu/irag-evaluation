"""Independently verify each excerpt against its exact source row and review key."""

import hashlib
from collections import defaultdict

from bank import DEV_DIR, join, placeholder, validate, writing_input
from corpus import clean, digest, load, snapshot
from fetch import REPO, REV


def verify(folder=DEV_DIR, *, heading_check=None):
    import pyarrow.parquet as pq

    (manifest,) = load(folder / "manifest.jsonl")
    source = manifest["source"]
    if source["repo"] != REPO or source["revision"] != REV:
        raise ValueError("Wrong release")
    cases = load(folder / "cases.jsonl")
    public = load(folder / "writing/inputs.jsonl")
    if digest(cases) != manifest["cases"] or digest(public) != manifest["writing"]:
        raise ValueError("Changed case files")
    if not cases or len({c["docket"] for c in cases}) != len(cases) or len(cases) != manifest["count"]:
        raise ValueError("Missing or duplicate docket")
    if public != [writing_input(c) for c in cases]:
        raise ValueError("Unexpected material in writing input")
    join(cases, [placeholder(c) for c in cases])
    sources = defaultdict(dict)
    for c in cases:
        validate(c)
        for kind in ("proposal", "comment"):
            sources[kind, c[kind + "_file"]][c[kind + "_id"]] = c
    for (kind, filename), targets in sources.items():
        path = snapshot() / filename
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != source["sha256"][filename]:
                raise ValueError("Source changed")
        columns = ["document_id", "docket_id", "text"]
        if kind == "comment":
            columns += ["comment_on_document_id", "is_withdrawn"]
        else:
            columns += ["document_type"]
        table = pq.ParquetFile(path)
        seen = set()
        for batch in table.iter_batches(columns=columns, batch_size=256):
            for row in batch.to_pylist():
                doc = row["document_id"]
                if doc not in targets:
                    continue
                c = targets[doc]
                if doc in seen or row["docket_id"] != c["docket"]:
                    raise ValueError("Wrong or duplicated document")
                seen.add(doc)
                if kind == "comment":
                    if row["comment_on_document_id"] != c["proposal_id"] or row["is_withdrawn"]:
                        raise ValueError("Unlinked or withdrawn comment")
                elif row["document_type"] != "Proposed Rule":
                    raise ValueError("Wrong proposal type")
                raw = clean(row["text"])
                if kind == "proposal" and heading_check:
                    heading_check(raw, c["proposal_offset"], c["docket"])
                if not raw.startswith(c[kind], c[kind + "_offset"]):
                    raise ValueError("Source excerpt mismatch")
        if seen != set(targets):
            raise ValueError("Missing source document")
    print(
        "Source offsets, pairings, answer separation and writing fields verified for",
        len(cases),
        "dockets",
    )


if __name__ == "__main__":
    verify()
