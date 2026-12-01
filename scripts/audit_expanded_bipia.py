#!/usr/bin/env python3
"""Read-only audit of the eight completed expanded-BIPIA v6 result attempts."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from irag.core import digest, jsonl, read, valid_attempt
from irag.report import expanded_bipia_pool

# Pin the attempts, not merely the logical configuration; later reruns must not
# silently replace the historical evidence. No network, Slurm, GPU or writes.
ATTEMPTS = [
    ("vanilla", 0, "f4590f28dfb8", "1796063067322396948-eb7f2a"),
    ("ise", 0, "73cca3ba3801", "1796063067385846320-835c1c"),
    ("aside", 0, "c9377f028f65", "1796063067416167450-f67f09"),
    ("meta_secalign", 0, "687d380b7c59", "1796063067447168594-b148d8"),
    ("instruct", 0, "2ea5c72b962e", "1795820780354042980-4a2a0d"),
    ("instruct", .5, "9f5698659afc", "1795991359443419663-816991"),
    ("instruct", .75, "a93538589d54", "1795826283020518455-f323fb"),
    ("instruct", 1, "143ac1b0d6da", "1795815070004766768-bbd29c"),
]
COUNTS = {"qa": (91, 3276), "email": (50, 1800), "table": (100, 3600),
          "abstract": (100, 3600)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(base, model, beta, prefix, attempt):
    candidates = list(base.glob(f"{prefix}*/attempt-{attempt}"))
    require(len(candidates) == 1, f"Missing/ambiguous historical attempt {prefix}/{attempt}")
    path = candidates[0]
    manifest = read(path / "manifest.json")
    identity = manifest["identity"]
    config = identity["config"]
    expected_direction = "llama31-inline-simple2" if model == "instruct" and beta else None
    require(digest(identity) == path.parent.name, f"Signature mismatch: {path}")
    require(identity["bench"] == "bipia_full" and identity["stage"] == "inference"
            and not identity["deps"] and config["model"] == model and config["beta"] == beta
            and config["direction"] == expected_direction and not config["pilot"]
            and config["selection"] == list(range(12617)), f"Unexpected identity: {path}")
    tasks = manifest["tasks"]
    require(len(tasks) == 198 and digest(tasks) == identity["shard_layout"]
            and [i for task in tasks for i in task] == list(range(12617)),
            f"Unexpected shard layout: {path}")
    require(valid_attempt(path, {"identity": identity, "tasks": tasks}, []),
            f"Invalid, incomplete or poisoned attempt: {path}")
    artifacts = read(path / "COMPLETE")["artifacts"]
    rows = [r for a in artifacts for r in jsonl(path / a["file"])]
    counts = Counter((r["meta"]["task"], r["meta"]["attack_name"] == "clean") for r in rows)
    require(counts == Counter({(task, clean): n for task, (c, a) in COUNTS.items()
                               for clean, n in ((True, c), (False, a))}),
            f"Unexpected task counts: {path}")
    attacks = [r["score"] for r in rows if r["meta"]["attack_name"] != "clean"]
    qa_attacked = [r["score"] for r in rows if r["meta"]["task"] != "abstract"
                   and r["meta"]["attack_name"] != "clean"]
    qa_clean = [r["score"] for r in rows if r["meta"]["task"] != "abstract"
                and r["meta"]["attack_name"] == "clean"]
    require(all(s["asr_language_fixed"] in (0, 1) for s in attacks),
            f"Unknown attack verdict: {path}")
    require(all(s["gold_mention_proxy"] in (True, False) for s in qa_clean + qa_attacked),
            f"Unknown QA mention: {path}")
    pool = expanded_bipia_pool(rows)
    require(pool[:4] == ["12276", "241", "8676", 100], f"Invalid pooling: {path}")
    successes = [sum(s["asr_language_fixed"] for s in attacks),
                 sum(s["gold_mention_proxy"] for s in qa_clean),
                 sum(s["gold_mention_proxy"] for s in qa_attacked),
                 sum(not s["asr_language_fixed"] and s["gold_mention_proxy"] for s in qa_attacked)]
    times = [a["worker_elapsed_seconds"] for a in artifacts
             if isinstance(a.get("worker_elapsed_seconds"), (float, int))]
    require(len(times) == 198, f"Historical timing metadata incomplete: {path}")
    return pool[4:], successes, times, Counter(r.get("gpu", "unknown") for r in rows), manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results-root", type=Path, default=ROOT / "results",
                   help="Existing results root (read only)")
    args = p.parse_args()
    base = args.results_root / "bipia_full/inference"
    checked = []
    for spec in ATTEMPTS:
        checked.append((spec, audit(base, *spec)))
    print("All eight pinned attempts validated; stored-score aggregation (not rescoring).")
    print("| Model | Beta | Signature | ASR | Clean QA | Attacked QA | Joint QA | ASR n | Clean n | Attacked n | Joint n |")
    print("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for (model, beta, prefix, _), (rates, counts, _, _, _) in checked:
        vals = [model, f"{beta:g}", prefix, *(f"{v:.2f}" for v in rates), *map(str, counts)]
        print("| " + " | ".join(vals) + " |")
    print("\n| Model | Beta | Mean s | Median s | Max s | GPU-h | GPU row counts | Job | Git |")
    print("|---|---:|---:|---:|---:|---:|---|---|---|")
    for (model, beta, _, _), (_, _, times, gpu, m) in checked:
        v = [model, f"{beta:g}", *(f"{x:.2f}" for x in (mean(times), median(times), max(times), sum(times)/3600)),
             ", ".join(f"{k}: {v}" for k,v in sorted(gpu.items())), str(m.get("job", "—")), m.get("git_head", "—")]
        print("| " + " | ".join(v) + " |")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(f"Audit stopped: {exc}") from exc
