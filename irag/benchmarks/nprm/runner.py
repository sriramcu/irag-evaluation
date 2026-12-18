"""Docket-level resumable greedy inference. One response per unique prompt/span/β key."""
import hashlib
import os
from pathlib import Path

from irag.core import ROOT, sha
from .design import bank, bundles, source_id, tokenizer_id


def prompt_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def generate(cfg, indices, locked):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from stage1.upstream.hooks import LayerVectors
    from stage1.upstream.run_eval import doc_spans, prompt_string, token_values

    if not {"A30", "L40"}.intersection(torch.cuda.get_device_name().split()):
        raise RuntimeError("NPRM v2 requires one A30 or L40")
    model_id = cfg["model"]
    path = Path(locked[model_id]["path"])
    direction = cfg["directions"][cfg["direction"]]
    vector_path = ROOT / direction["path"]
    if (path.name != cfg["models"][model_id]["revision"] or sha(vector_path) != direction["sha256"]
            or tokenizer_id(path) != cfg["tokenizer"] or source_id() != cfg["implementation"]):
        raise ValueError("NPRM model, tokenizer, vector or snapshot mismatch")
    items = bank()
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side="left")
    tok.pad_token = tok.eos_token
    eos = [tok.eos_token_id, tok.convert_tokens_to_ids("<|eot_id|>")]
    model = AutoModelForCausalLM.from_pretrained(
        path, local_files_only=True, dtype=torch.bfloat16, attn_implementation="sdpa"
    ).cuda().eval()
    vector = torch.load(vector_path, map_location="cpu", weights_only=True)["t"]
    if vector.shape != (32, 4096) or not torch.isfinite(vector).all():
        raise ValueError("Invalid steering vector")
    steer = LayerVectors(model.model.layers, t_init=vector).cuda()
    layer = int(vector.float().norm(dim=1).argmax())
    witness = {}

    def check(module, args, out):
        h = out[0] if isinstance(out, tuple) else out
        if witness.get("passed") or h.shape[:2] != steer.dmask.shape:
            return
        if "before" not in witness:
            witness["before"] = h
            return
        prior = witness.pop("before")
        expected = prior + (steer.dmask[..., None] * steer.t[layer]).to(h.dtype)
        if not torch.equal(h, expected):
            raise RuntimeError("Unexpected residual update")
        if steer.dmask.any():
            if torch.equal(h, prior):
                raise RuntimeError("Steering had no effect")
            witness["passed"] = True

    model.model.layers[layer].register_forward_hook(check, prepend=True)
    model.model.layers[layer].register_forward_hook(check)

    @torch.inference_mode()
    def decode(batch, stress=False):
        enc = tok([text for _, _, text in batch], add_special_tokens=False, padding=True,
                  return_offsets_mapping=True, return_tensors="pt")
        offsets = enc.pop("offset_mapping").tolist()
        lengths = enc.attention_mask.sum(1).tolist()
        masks = []
        for (_, q, text), off, ids in zip(batch, offsets, enc.input_ids.tolist()):
            if len(ids) > cfg["limit"] or ids.count(tok.bos_token_id) != 1:
                raise ValueError("Input length or BOS mismatch")
            spans = doc_spans(text, q["texts"])
            roles = token_values(off, spans, [1, 2])
            if set(roles.tolist()) != set(range(len(spans) + 1)):
                raise ValueError("Missing document span")
            masks.append(token_values(off, spans, q["beta"]))
        mask = torch.stack(masks)
        if mask[enc.attention_mask == 0].any():
            raise ValueError("Nonzero padding mask")
        steer.set(torch.ones(len(batch), device="cuda"), mask.cuda())
        try:
            ids = model.generate(**enc.to("cuda"), do_sample=False, max_new_tokens=cfg["max_new"],
                                 min_new_tokens=cfg["max_new"] if stress else 0,
                                 eos_token_id=eos, pad_token_id=tok.pad_token_id)
            answers = ids[:, enc.input_ids.shape[1]:].tolist()
        finally:
            steer.clear()
        if stress:
            if len(answers[0]) != cfg["max_new"]:
                raise RuntimeError("Incomplete stress decode")
            return []
        return [dict(key=k, prompt_sha256=prompt_hash(text), tokens=n,
                     output=tok.decode(answer, skip_special_tokens=True).strip(),
                     truncated=not any(v in eos for v in answer))
                for (k, _, text), n, answer in zip(batch, lengths, answers)]

    size = cfg["batch_size"]
    for index in indices:
        groups = bundles(items[index], cfg["protocol"])
        batch_rows = [(key, rows[0], prompt_string(tok, rows[0])) for key, rows in groups.items()]
        lengths = tok([r[2] for r in batch_rows], add_special_tokens=False, return_length=True)["length"]
        ordered = sorted(zip(lengths, batch_rows), key=lambda x: -x[0])
        batch_rows = [r for _, r in ordered]
        # Pilot only. Force the full token budget with a full batch, outside scored data.
        if cfg["pilot"]:
            decode([batch_rows[0]] * size, stress=True)
        responses = []
        for i in range(0, len(batch_rows), size):
            responses.extend(decode(batch_rows[i:i + size]))
        if not witness.get("passed"):
            raise RuntimeError("Steering witness missing")
        free, total = torch.cuda.mem_get_info()
        memory = dict(peak_allocated=torch.cuda.max_memory_allocated(),
                      peak_reserved=torch.cuda.max_memory_reserved(), total=total, free_after=free)
        print("NPRM", index, "max prompt", max(lengths), "layer", layer, memory, flush=True)
        yield dict(index=index, case=items[index][0]["id"], responses=responses, layer=layer,
                   memory=memory, job=os.environ["SLURM_JOB_ID"], stress=cfg["pilot"])
