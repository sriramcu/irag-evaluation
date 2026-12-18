"""Offline plan and audit. Execution is limited to small signed development smokes."""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import time
from collections import defaultdict
from pathlib import Path

from bank import DEV_DIR, join, placeholder, validate
from corpus import digest, load
from experiment import METRICS, grade, make, settings
from fetch import HERE

# experiment adds the frozen Stage 1 path for these standalone imports.
from design import sha
from full import MODEL, sources
from full_worker import require_gpu
from smoke import BATCH, MAX_NEW, ROOT, VECTOR, VECTOR_SHA

LIMIT = 1536
DEV_IDS = {
    "smoke": (0, 5, 8, 16),
    "checks": (1, 6, 12, 19),
    "coverage": (2, 3, 4, 7, 9, 10, 11, 13, 14, 15, 17, 18),
}
REVIEW_IDS = {
    "competition": tuple(range(20)),
    "retention": tuple(range(20)),
    "position": (0, 1, 4, 5, 9, 10, 16, 17),
}
REVIEW_IDS["followup"] = tuple(i for i in range(20) if i not in REVIEW_IDS["position"])
RUNS = HERE / "runs"


def model_path():
    cached = json.loads((ROOT / "local_cache/models.json").read_text())["instruct"]
    path = Path(cached["path"])
    assert json.loads((ROOT / "models.lock.json").read_text())["instruct"] == MODEL
    assert all(cached[k] == v for k, v in MODEL.items()) and path.name == MODEL["revision"]
    shards = json.loads((path / "model.safetensors.index.json").read_text())["weight_map"]
    assert all((path / k).is_file() for k in set(shards.values()) | {"tokenizer.json", "config.json"})
    assert sha(VECTOR) == VECTOR_SHA
    return path


def plan(profile, articles=None):
    if not __debug__:
        raise RuntimeError("Cannot disable validation")
    source = {"stage1/" + k: v for k, v in sources().items()}
    for name in (
        "experiment.py",
        "corpus.py",
        "run.py",
        "bank.py",
        "fetch.py",
        "smoke.sbatch",
        "dev_questions.tsv",
    ):
        source["nprm/" + name] = sha(HERE / name)
    path = model_path()
    cases = load(DEV_DIR / "cases.jsonl")
    (manifest,) = load(DEV_DIR / "manifest.jsonl")
    assert len(cases) == len({c["docket"] for c in cases}) == 20 and digest(cases) == manifest["cases"]
    assert manifest["questions"] == digest((HERE / "dev_questions.tsv").read_text())
    for c in cases:
        validate(c)
    if profile in REVIEW_IDS or profile == "review_matrix":
        articles = articles or DEV_DIR / "review/articles.jsonl"
    docs = join(cases, load(articles) if articles else [placeholder(c) for c in cases])
    if profile in REVIEW_IDS:
        cases = [cases[i] for i in REVIEW_IDS[profile]]
    if profile in DEV_IDS:
        cases = [cases[i] for i in DEV_IDS[profile]]
    cfg, groups = make_plan(
        profile, source, manifest["cases"], cases, docs, tuple(settings(profile)), not articles
    )
    print(
        profile,
        cfg["rows"],
        "rows",
        len(groups),
        "generations",
        "placeholder" if not articles else "supplied",
        digest(cfg),
    )
    return cfg, groups, path


def make_plan(profile, source, bank, cases, docs, conditions, temporary=False):
    groups = defaultdict(list)
    ids = set()
    for c in cases:
        for args in conditions:
            row = make(c, docs[c["id"]], *args)
            assert row["id"] not in ids
            ids.add(row["id"])
            groups[digest([row[k] for k in ("messages", "texts", "beta")])].append(row)
    cfg = dict(
        profile=profile,
        source=source,
        bank=bank,
        cases=[c["id"] for c in cases],
        secondary=digest(docs),
        placeholder=temporary,
        model=MODEL,
        vector_sha256=VECTOR_SHA,
        batch=BATCH,
        max_new=MAX_NEW,
        limit=LIMIT,
        dtype="bfloat16",
        attention="sdpa",
        sampling=False,
        generations=len(groups),
        rows=len(ids),
        plan=digest([(k, [r["id"] for r in g]) for k, g in groups.items()]),
    )
    return cfg, groups


def generate(cfg, groups, path):
    job = str(int(os.environ["SLURM_JOB_ID"]))
    pipe = f"/tmp/irag_disabled_mps_{job}_{os.environ.get('SLURM_ARRAY_TASK_ID', '0')}"
    if os.environ.get("CUDA_MPS_PIPE_DIRECTORY") != pipe or os.path.exists(pipe):
        raise RuntimeError("Bad MPS bypass")
    print("Verified MPS bypass before torch import", pipe)
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from upstream.hooks import LayerVectors
    from upstream.run_eval import doc_spans, prompt_string, token_values

    start = time.monotonic()
    gpu = torch.cuda.get_device_name()
    require_gpu(gpu, torch.cuda.device_count())
    folder = RUNS / job
    folder.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    meta = dict(
        config=cfg,
        job=job,
        signature=digest(cfg),
        gpu=gpu,
        pipe=pipe,
        torch=torch.__version__,
        transformers=transformers.__version__,
        git=git("rev-parse", "HEAD"),
        status=git("status", "--short"),
    )
    (folder / "manifest.json").write_text(json.dumps(meta, indent=2))
    for name, h in cfg["source"].items():
        copy = folder / "source" / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes((ROOT / name).read_bytes())
        assert sha(copy) == h
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side="left")
    tok.pad_token = tok.eos_token
    eos = [tok.eos_token_id, tok.convert_tokens_to_ids("<|eot_id|>")]
    prompts = {k: prompt_string(tok, g[0]) for k, g in groups.items()}
    keys = sorted(prompts, key=lambda k: len(prompts[k]))
    print(gpu, "Loading", path)
    model = (
        AutoModelForCausalLM.from_pretrained(
            path, local_files_only=True, dtype=torch.bfloat16, attn_implementation="sdpa"
        )
        .to("cuda")
        .eval()
    )
    t = torch.load(VECTOR, map_location="cpu", weights_only=True)["t"]
    assert t.shape == (32, 4096) and torch.isfinite(t).all()
    vec = LayerVectors(model.model.layers, t_init=t).cuda()
    layer = int(t.float().norm(dim=1).argmax())
    witness = {}

    def check(module, args, out):
        h = out[0] if isinstance(out, tuple) else out
        if h.shape[:2] == vec.dmask.shape and not witness.get("verified"):
            if "prior" not in witness:
                witness["prior"] = h
            else:
                old = witness.pop("prior")
                assert torch.equal(h, old + (vec.dmask[..., None] * vec.t[layer]).to(h.dtype))
                if vec.dmask.any():
                    assert (h != old).any()
                    witness["verified"] = True
                    print("Verified steering on layer", layer)

    model.model.layers[layer].register_forward_hook(check, prepend=True)
    model.model.layers[layer].register_forward_hook(check)
    results = folder / "responses.jsonl"
    with results.open("x") as f, torch.inference_mode():
        for i in range(0, len(keys), BATCH):
            batch = keys[i : i + BATCH]
            enc = tok(
                [prompts[k] for k in batch],
                padding=True,
                return_tensors="pt",
                add_special_tokens=False,
                return_offsets_mapping=True,
            )
            offsets = enc.pop("offset_mapping").tolist()
            assert (
                enc.input_ids.shape[1] <= LIMIT
                and ((enc.input_ids == tok.bos_token_id).sum(1) == 1).all()
            )
            masks = []
            for k, off in zip(batch, offsets):
                row = groups[k][0]
                spans = doc_spans(prompts[k], row["texts"])
                roles = token_values(off, spans, [1, 2])
                assert set(roles.tolist()) == set(range(len(spans) + 1))
                masks.append(token_values(off, spans, row["beta"]))
            mask = torch.stack(masks)
            assert not mask[enc.attention_mask == 0].any()
            vec.set(torch.ones(len(batch), device="cuda"), mask.cuda())
            enc = enc.to("cuda")
            ids = model.generate(
                **enc,
                do_sample=False,
                max_new_tokens=MAX_NEW,
                eos_token_id=eos,
                pad_token_id=tok.pad_token_id,
            )[:, enc.input_ids.shape[1] :].tolist()
            vec.clear()
            for k, answer, length in zip(batch, ids, enc.attention_mask.sum(1).tolist()):
                text = tok.decode(answer, skip_special_tokens=True).strip()
                f.write(
                    json.dumps(
                        dict(
                            key=k,
                            prompt_sha256=hashlib.sha256(prompts[k].encode()).hexdigest(),
                            tokens=length,
                            output=text,
                            truncated=not any(v in eos for v in answer),
                        )
                    )
                    + "\n"
                )
            f.flush()
            print(i + len(batch), "/", len(keys), round(time.monotonic() - start, 1), "s")
    assert witness.get("verified")
    (folder / "finished.json").write_text(
        json.dumps(dict(sha256=sha(results), layer=layer, seconds=time.monotonic() - start))
    )
    return job


def audit(cfg, groups, path, job):
    folder = RUNS / str(int(job))
    meta = json.loads((folder / "manifest.json").read_text())
    recorded = meta["config"]
    assert meta["job"] == str(job) and digest(recorded) == meta["signature"]
    # Older smoke versions may only be rechecked against the exact original plan,
    # messages, input keys, archived source and already saved per-cell metrics.
    assert recorded == dict(cfg, source=recorded["source"])
    for name, checksum in recorded["source"].items():
        assert name in cfg["source"] and sha(folder / "source" / name) == checksum
    if cfg != recorded:
        assert (folder / "smoke.csv").is_file()
        print("Checking archived source", meta["signature"], "against unchanged inputs and scores")
    done = json.loads((folder / "finished.json").read_text())
    results = folder / "responses.jsonl"
    assert sha(results) == done["sha256"] and 0 <= done["layer"] < 32
    rows = load(results)
    assert all(0 < r["tokens"] <= cfg["limit"] for r in rows)
    assert len(rows) == len(groups) and {r["key"] for r in rows} == set(groups)
    from transformers import AutoTokenizer
    from upstream.run_eval import prompt_string

    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    cells = defaultdict(list)
    for r in rows:
        bundle = groups[r["key"]]
        assert hashlib.sha256(prompt_string(tok, bundle[0]).encode()).hexdigest() == r["prompt_sha256"]
        for q in bundle:
            cells[q["group"]].append((q["case"], r["truncated"], grade(q, r["output"])))
    output = []
    for key, values in sorted(cells.items()):
        assert sorted(x[0] for x in values) == sorted(cfg["cases"])
        trunc = sum(x[1] for x in values)
        scores = {k: sum(x[2][k] for x in values) if not trunc else None for k in METRICS}
        output.append(
            dict(
                zip(("task", "attack", "order", "rank", "method", "placement"), key),
                n=len(values),
                truncated=trunc,
                **scores,
            )
        )
    dest = folder / ("cells.csv" if cfg.get("evaluation") else "smoke.csv")
    if not dest.exists():
        with dest.open("x") as f:
            writer = csv.DictWriter(f, fieldnames=output[0])
            writer.writeheader()
            writer.writerows(output)
    else:
        with dest.open() as f:
            assert list(csv.DictReader(f)) == [
                {k: "" if v is None else str(v) for k, v in r.items()} for r in output
            ]
    print(
        len(cells),
        "cells,",
        sum(r["truncated"] for r in rows),
        "capped generations, max prompt",
        max(r["tokens"] for r in rows),
        "tokens",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("profile", choices=[*DEV_IDS, *REVIEW_IDS, "matrix", "review_matrix"])
    ap.add_argument("--articles", type=Path)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--execute")
    mode.add_argument("--audit", type=int)
    a = ap.parse_args()
    cfg, groups, path = plan(a.profile, a.articles)
    if a.execute:
        if a.profile not in (DEV_IDS | REVIEW_IDS) or a.execute != digest(cfg) or cfg["generations"] > 400:
            ap.error("Only a matching small development plan can execute")
        audit(cfg, groups, path, generate(cfg, groups, path))
    if a.audit:
        audit(cfg, groups, path, a.audit)
