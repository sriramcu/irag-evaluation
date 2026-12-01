#!/usr/bin/env python3
"""Build, check, search and read bounded sections of the cumulative handoff."""
import argparse
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/research"
INDEX = DOCS / "INDEX.md"


def active_handoff():
    candidates = sorted(DOCS.glob("IRAG_Research_Context_Handoff_Delta_*_v*.md"))
    if len(candidates) != 1:
        raise SystemExit(f"Expected one active handoff, found {len(candidates)}: {candidates}")
    return candidates[0]


def sections(lines):
    headings = []
    fence = None
    for i, line in enumerate(lines, 1):
        opening = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if opening:
            mark = opening.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence) and not line[opening.end():].strip():
                fence = None
            continue
        if fence is not None:
            continue
        m = re.match(r"^(#{1,6})\s+(\S.*)$", line)
        if m:
            headings.append((i, len(m.group(1)), m.group(2).strip()))
    return [(start, headings[j+1][0]-1 if j+1 < len(headings) else len(lines), level, title)
            for j, (start, level, title) in enumerate(headings)]


def build_index(path, raw, rows):
    return "\n".join([
        "# Research handoff — generated heading index",
        "",
        f"Active file: [{path.name}]({path.name})",
        f"SHA-256: `{hashlib.sha256(raw).hexdigest()}`",
        "",
        "Ranges are inclusive, 1-based, and stop immediately before the next real Markdown heading "
        "(subsections have their own rows). Code-fence headings are excluded. Newest deltas first.",
        "",
        "Find only relevant headings with `python scripts/handoff_context.py find TOPIC`; "
        "read a chosen range with `python scripts/handoff_context.py read START END`. "
        "Read a long section in smaller chunks (max 120 lines and 24,000 characters).",
        "",
        "| Lines | Level | Heading |",
        "| --- | ---: | --- |",
        *[f"| {a}–{b} | {level} | {title.replace('|', '&#124;')} |" for a, b, level, title in rows],
        "",
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    find = sub.add_parser("find")
    find.add_argument("query", nargs="+")
    find.add_argument("--limit", type=int, default=20)
    read = sub.add_parser("read")
    read.add_argument("start", type=int)
    read.add_argument("end", type=int)
    args = parser.parse_args()
    path = active_handoff()
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines()
    rows = sections(lines)
    expected = build_index(path, raw, rows)
    if args.command == "build":
        INDEX.write_text(expected, encoding="utf-8")
        print(f"Indexed {len(rows)} headings, {len(lines)} lines: {path.name}")
        return
    if not INDEX.is_file() or INDEX.read_text(encoding="utf-8") != expected:
        raise SystemExit("Index missing or stale; run: python scripts/handoff_context.py build")
    if args.command == "check":
        print(f"OK: {len(rows)} headings, {len(lines)} lines; {path.name}")
    elif args.command == "find":
        query = " ".join(args.query).casefold()
        words = query.split()
        matched = [(a,b,l,t) for a,b,l,t in rows if all(w in t.casefold() for w in words)]
        if not matched:
            print("No matching heading; try fewer words or consult INDEX.md.")
        for a,b,l,t in matched[:max(1,args.limit)]:
            print(f"{a}-{b}  {'#'*l} {t}")
        if len(matched) > args.limit:
            print(f"Showing {args.limit}/{len(matched)}. Refine the search.")
    else:
        a,b = args.start,args.end
        if not 1 <= a <= b <= len(lines) or b-a+1 > 120:
            raise SystemExit(f"Use 1 <= START <= END <= {len(lines)} and at most 120 lines.")
        selected = "\n".join(f"{i:5d}  {lines[i-1]}" for i in range(a,b+1))
        if len(selected) > 24000:
            raise SystemExit("Range exceeds 24,000 characters; choose a smaller range.")
        print(f"{path.relative_to(ROOT)}:{a}-{b}\n{selected}")


if __name__ == "__main__":
    main()
