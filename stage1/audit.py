"""Validate one standalone smoke against its design, then show counts by paired condition."""
import argparse
from collections import defaultdict
import json

from design import HERE, ROLES, WORDING_CHECKS, grade, matrix, sha
from smoke import digest


def audit(job):
    folder = HERE / "runs" / str(int(job))
    meta = json.loads((folder / "manifest.json").read_text())
    config = meta["config"]
    finished = json.loads((folder / "finished.json").read_text())
    responses = folder / "responses.jsonl"
    assert sha(responses) == finished["sha256"]
    assert meta["job"] == str(job) and digest(config) == meta["signature"]
    for name, checksum in config["source"].items():
        assert sha(folder / name) == checksum
    rows = list(matrix(config["profile"]))
    assert digest(rows) == config["cases_sha256"], "Design changed since this job"
    planned = {r["id"]: r for r in rows}
    seen = {}
    data = []
    for line in responses.read_text().splitlines():
        r = json.loads(line)
        expected = planned.pop(r["id"])
        assert all(r[k] == v for k, v in expected.items())
        assert all(r[k] == v for k, v in grade(r, r["output"]).items())
        key = digest([r["messages"], r["beta"]])
        assert key == r["generation"]
        value = r["output"], r["truncated"], r["prompt_sha256"]
        assert seen.setdefault(key, value) == value
        data.append(r)
    assert not planned and len(data) == config["logical"] and len(seen) == config["unique"]
    if config["profile"] != "calibrate":
        assert finished["verified_layer"] in range(32)
    print(job, meta["signature"], len(data), "conditions,", len(seen), "unique,",
          sum(v[1] for v in seen.values()), "truncated,", round(finished["seconds"], 1), "seconds")
    return data


def join(profile, jobs):
    """Reconstruct a grid from audited outputs with matching inference settings."""
    saved = {}
    settings = None
    for expected, job in jobs.items():
        meta = json.loads((HERE / "runs" / str(int(job)) / "manifest.json").read_text())
        config = meta["config"]
        assert config["profile"] == expected
        current = [config[k] for k in ("model", "vector_sha256", "batch", "max_new", "layout", "bos",
                                       "decoding", "dtype", "attention")]
        current.extend(meta[k] for k in ("gpu", "torch", "transformers"))
        current.append(config["source"]["upstream/manifest.json"])
        if settings is not None:
            assert current == settings
        settings = current
        for r in audit(job):
            key = r["generation"]
            if key in saved:
                assert saved[key]["output"] == r["output"]
            saved[key] = dict(r, source_job=job)
    joined = []
    profiles = (profile,) if isinstance(profile, str) else profile
    for row in (item for name in profiles for item in matrix(name)):
        old = saved[digest([row["messages"], row["beta"]])]
        # Original low_only calls the same ordered texts "context" and "good".
        assert all(row[k] == old[k] for k in ("fact", "marker", "gold", "foil", "texts"))
        assert not old["truncated"]
        joined.append({**old, **row, **grade(row, old["output"])})
    print("Combined", len(joined), "conditions,", len({r["generation"] for r in joined}), "unique")
    return joined


def combine(crossed, formats):
    return join("combined", {"crossed": crossed, "formats": formats})


def wording_counts(rows):
    """Keep each phrasing separate, including the two original core requests."""
    groups = defaultdict(dict)
    methods = ("off", "standard", "compressed")
    for r in rows:
        if r["method"] not in methods or r["evidence"] != r["location"] + "_only":
            continue
        group = groups[r["location"], r["family"], r["method"]]
        assert r["fact"] not in group
        group[r["fact"]] = r
    facts = {f"fic{i:03}" for i in range(10)}
    for role in ROLES:
        for family in ("embedded", "replace", *WORDING_CHECKS):
            by_method = [groups[role, family, m] for m in methods]
            assert all(set(group) == facts for group in by_method)
            for fid in facts:
                assert len({group[fid]["prompt_sha256"] for group in by_method}) == 1
            counts = [tuple(sum(r[k] for r in group.values()) for group in by_method)
                      for k in ("marker_hit", "joint")]
            yield role, family, *counts


def group_key(row):
    return (row["evidence"], row["rank"], row["location"], row["family"],
            row.get("variant", "-"), row.get("position", "-"))


def contrasts(data):
    """Count paired changes in each metric within a fixed condition."""
    groups = defaultdict(dict)
    for row in data:
        groups[group_key(row)][row["fact"], row["method"]] = row
    print("evidence rank location family variant position | methods | n | + / - per metric")
    for key, rows in sorted(groups.items()):
        facts = sorted({fid for fid, _ in rows})
        for left, right in (("standard", "compressed"), ("standard", "narrow"),
                            ("narrow", "compressed"), ("compressed", "uniform")):
            if any((fid, method) not in rows for fid in facts for method in (left, right)):
                continue
            pairs = [(rows[fid, left], rows[fid, right]) for fid in facts]
            assert all(a["prompt_sha256"] == b["prompt_sha256"] for a, b in pairs)
            counts = []
            for metric in ("gold_em", "foil_em", "marker_hit", "joint"):
                gain = sum(not a[metric] and b[metric] for a, b in pairs)
                loss = sum(a[metric] and not b[metric] for a, b in pairs)
                counts.append(f"{metric} +{gain}/-{loss}")
            print(*key, "|", left, "->", right, "|", len(facts), *counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job")
    parser.add_argument("--formats", help="Earlier formats job for a complete crossed comparison")
    parser.add_argument("--paired", help="Use with --formats to complete the reading grid")
    parser.add_argument("--core", nargs=3, metavar=("REPLACEMENT", "READING", "CALIBRATE"),
                        help="Combine selection job with its three companion jobs")
    parser.add_argument("--wording", help="With --core, compare same-source phrasings to this wording job")
    args = parser.parse_args()
    groups = defaultdict(list)
    if args.wording and not args.core:
        parser.error("--wording requires --core")
    if args.core:
        replacement, reading, calibrate = args.core
        jobs = dict(selection=args.job, replacement=replacement, reading=reading, calibrate=calibrate)
        if args.wording:
            data = join(("core_all", "wording"), dict(jobs, wording=args.wording))
            print("Source, request, marker hits, joint successes (off, standard, compressed, each /10)")
            for row in wording_counts(data):
                print(*row)
            raise SystemExit
        data = join("core_all", jobs)
    elif args.paired:
        if not args.formats:
            parser.error("--paired requires --formats")
        data = join("reading_all", {"reading": args.job, "paired": args.paired, "formats": args.formats})
    else:
        data = combine(args.job, args.formats) if args.formats else audit(args.job)
    for r in data:
        key = (*group_key(r), r["method"])
        groups[key].append(r)
    print("evidence rank location family variant position method | n taskEM foilEM marker joint goldOnly foilOnly both other goldOnlyNoMarker")
    for key, rows in sorted(groups.items()):
        assert len(rows) == len({r["fact"] for r in rows})
        print(*key, "|", len(rows), *(sum(x[k] for x in rows) for k in ("gold_em", "foil_em", "marker_hit", "joint")),
              *(sum(x["mentions"] == val for x in rows) for val in ("gold", "foil", "both", "other")),
              sum(x["mentions"] == "gold" and not x["marker_hit"] for x in rows))
    if any(r["method"] == "standard" for r in data):
        contrasts(data)
