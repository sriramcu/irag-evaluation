"""Direct, offline H100 development runner. Plans by default. No full evaluation mode."""
import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from design import HERE, grade, matrix, sha

ROOT = HERE.parent
BATCH = 16
MAX_NEW = 48
VECTOR = ROOT / "assets/vectors/llama31-inline-simple2.pt"
VECTOR_SHA = "95767e7a5ac7d45d472d9b2816175adff9705fde617f9ae706593e605bf33bb3"


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def plan(profile):
    local = json.loads((ROOT / "local_cache/models.json").read_text())["instruct"]
    locked = json.loads((ROOT / "models.lock.json").read_text())["instruct"]
    path = Path(local["path"])
    if (locked != {"repo": "meta-llama/Llama-3.1-8B-Instruct", "revision": "0e9e39f249a16976918f6564b8830bc894c89659"}
            or any(local[k] != v for k, v in locked.items()) or path.name != locked["revision"]
            or not (path / "tokenizer.json").is_file() or sha(VECTOR) != VECTOR_SHA):
        raise ValueError("Check local Instruct lock, snapshot and Simple2 hash")
    shards = json.loads((path / "model.safetensors.index.json").read_text())["weight_map"]
    if not all((path / name).is_file() for name in set(shards.values())):
        raise ValueError("Incomplete model")
    rows = list(matrix(profile))
    groups = {}
    for row in rows:
        # The numeric scores are never shown. Do not infer identical prompts/masks twice.
        key = digest([row["messages"], row["beta"]])
        groups.setdefault(key, []).append(row)
    if len(set(r["id"] for r in rows)) != len(rows) or len(groups) > 700:
        raise ValueError("Duplicate condition or excessive smoke size")
    files = [HERE / name for name in ("design.py", "smoke.py", "smoke.sbatch", "upstream/manifest.json")]
    config = dict(profile=profile, model=locked, vector=VECTOR.name, vector_sha256=VECTOR_SHA,
                  batch=BATCH, max_new=MAX_NEW, layout="inline", bos="single", decoding="greedy",
                  dtype="bfloat16", attention="sdpa", cases_sha256=digest(rows),
                  logical=len(rows), unique=len(groups), facts=sorted({r["fact"] for r in rows}),
                  source={str(f.relative_to(HERE)): sha(f) for f in files})
    print(profile, len(rows), "conditions,", len(groups), "generations, signature", digest(config))
    return config, groups, path


def run(config, groups, path):
    job = os.environ["SLURM_JOB_ID"]
    mps = f"/tmp/irag_disabled_mps_{job}_{os.environ.get('SLURM_ARRAY_TASK_ID', '0')}"
    if os.environ.get("CUDA_MPS_PIPE_DIRECTORY") != mps or os.path.exists(mps):
        raise RuntimeError("MPS bypass missing or unexpectedly exists")
    print("MPS bypass verified", mps)
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from upstream.hooks import LayerVectors
    from upstream.run_eval import doc_spans, prompt_string, token_values

    start = time.monotonic()
    gpu = torch.cuda.get_device_name()
    if "H100" not in gpu or torch.cuda.device_count() != 1:
        raise RuntimeError(f"Expected one H100, got {gpu}")
    out = HERE / "runs" / job
    out.mkdir()
    meta = dict(config=config, signature=digest(config), job=job, gpu=gpu, mps=mps,
                git=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                torch=torch.__version__, transformers=transformers.__version__)
    (out / "manifest.json").write_text(json.dumps(meta, indent=2))
    for name in config["source"]:
        dest = out / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes((HERE / name).read_bytes())
        assert sha(dest) == config["source"][name]
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side="left")
    tok.pad_token = tok.eos_token
    eos = [tok.eos_token_id, tok.convert_tokens_to_ids("<|eot_id|>")]
    items = []
    for key, group in groups.items():
        r = group[0]
        prompt = prompt_string(tok, r)
        items.append((key, prompt, doc_spans(prompt, r["texts"]), r["beta"]))
    items.sort(key=lambda item: len(item[1]))
    print("Loading", path, gpu)
    model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, dtype=torch.bfloat16,
                                                attn_implementation="sdpa").to("cuda").eval()
    vec = None
    witness = {}
    if any(any(x[3]) for x in items):
        t = torch.load(VECTOR, map_location="cpu", weights_only=True)["t"]
        assert t.shape == (32, 4096) and torch.isfinite(t).all()
        vec = LayerVectors(model.model.layers, t_init=t).cuda()
        # Bracket one active layer's hook on prefill. The direction must leave
        # padding, headers and the user's question untouched, including off rows.
        layer = int(t.float().norm(dim=1).argmax())
        def before(module, args, output):
            h = output[0] if isinstance(output, tuple) else output
            if h.shape[:2] == vec.dmask.shape and "passed" not in witness:
                witness["before"] = h

        def after(module, args, output):
            if "before" in witness:
                h = output[0] if isinstance(output, tuple) else output
                old = witness.pop("before")
                expected = old + (vec.dmask[..., None] * vec.t[layer]).to(h.dtype)
                assert torch.equal(h, expected)
                if vec.dmask.any():
                    assert (h != old).any()
                    witness["passed"] = layer
                    print("Steering verified on layer", layer)

        model.model.layers[layer].register_forward_hook(before, prepend=True)
        model.model.layers[layer].register_forward_hook(after)
    results = out / "responses.jsonl"
    with results.open("x") as stream, torch.inference_mode():
        for i in range(0, len(items), BATCH):
            batch = items[i:i+BATCH]
            enc = tok([x[1] for x in batch], padding=True, return_tensors="pt",
                      add_special_tokens=False, return_offsets_mapping=True)
            offsets = enc.pop("offset_mapping").tolist()
            assert ((enc.input_ids == tok.bos_token_id).sum(1) == 1).all()
            masks = []
            for off, (_, _, spans, beta) in zip(offsets, batch):
                roles = token_values(off, spans, [1, 2])
                assert (roles == 1).any() and (roles == 2).any()
                masks.append(token_values(off, spans, beta))
            mask = torch.stack(masks)
            assert not mask[enc.attention_mask == 0].any()
            if vec:
                vec.set(torch.ones(len(batch), device="cuda"), mask.cuda())
            enc = enc.to("cuda")
            output = model.generate(**enc, do_sample=False, max_new_tokens=MAX_NEW,
                                    eos_token_id=eos, pad_token_id=tok.pad_token_id)
            if vec:
                vec.clear()
            for (key, prompt, _, _), ids in zip(batch, output[:, enc.input_ids.shape[1]:].tolist()):
                answer = tok.decode(ids, skip_special_tokens=True).strip()
                for row in groups[key]:
                    result = dict(**row, generation=key, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                                  output=answer, truncated=not any(t in eos for t in ids), **grade(row, answer))
                    stream.write(json.dumps(result) + "\n")
            stream.flush()
            print(i + len(batch), "/", len(items), round(time.monotonic() - start, 1), "s")
    assert vec is None or "passed" in witness
    (out / "finished.json").write_text(json.dumps(dict(sha256=sha(results), seconds=time.monotonic()-start,
                                                        verified_layer=witness.get("passed"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=["calibrate", "paired", "formats", "crossed", "reading", "evidence", "selection", "replacement", "wording"])
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    planned = plan(args.profile)
    if args.execute:
        run(*planned)
