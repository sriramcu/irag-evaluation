"""Full-job variant of the checksum-frozen smoke.run, with dual partition support."""
import hashlib
import json
import os
import subprocess
import time

from design import HERE, grade, sha
from smoke import BATCH, MAX_NEW, ROOT, VECTOR, digest


def require_gpu(name, count):
    if count != 1 or not {"H100", "L40"}.intersection(name.split()):
        raise RuntimeError(f"Expected one H100 or L40, got {count} devices ({name})")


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
    require_gpu(gpu, torch.cuda.device_count())
    print("Full evaluation GPU", gpu)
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
