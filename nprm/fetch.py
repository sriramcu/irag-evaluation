"""Fetch only explicitly selected DOCKET Parquet partitions. Never fetch attachments."""

import argparse
import re
from pathlib import Path

REPO = "docket-dataset-bench/docket"
REV = "dc976435239df57b06b8e12553d771afda2d3078"
HERE = Path(__file__).resolve().parent
LOCAL = HERE / "local"


def main():
    from huggingface_hub import snapshot_download

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("agencies", nargs="+")
    ap.add_argument("--proposals-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if any(not re.fullmatch("[a-z_]+", a) for a in args.agencies):
        ap.error("Expected agency codes only")
    tables = ["proposals"] if args.proposals_only else ["proposals", "comments"]
    patterns = [f"{t}/agency={a}/*.parquet" for a in args.agencies for t in tables]
    result = snapshot_download(
        REPO,
        revision=REV,
        repo_type="dataset",
        allow_patterns=patterns,
        max_workers=4,
        dry_run=args.dry_run,
        token=False,
    )
    if args.dry_run:
        print(
            len(result), "files,", sum(f.file_size for f in result if f.will_download), "bytes to fetch"
        )
    else:
        print(result)


if __name__ == "__main__":
    main()
