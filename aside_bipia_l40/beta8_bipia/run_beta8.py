#!/usr/bin/env python3
"""Eight full BIPIA-WebQA91 DiscountDir beta configurations.

All five model/direction combinations at beta=0.625; the three
non-ASIDE combinations additionally at beta=0.5. The original fixed-checkpoint prompts and article-only masks
are unchanged. No LoRA, no re-training, full 3367 cases per configuration.
"""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
from pathlib import Path
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK))
import irag_aside_bipia_91 as base

EXPERIMENTS = {
    "instruct_own": ("base", "instruct"),
    "vanilla_instruct": ("vanilla", "instruct"),
    "vanilla_own": ("vanilla", "semb"),
    "aside_vanilla": ("aside", "semb"),
    "aside_own": ("aside", "aside"),
}
ALLOWED_RUNS = {
    ("instruct_own", 0.5),
    ("vanilla_instruct", 0.5),
    ("vanilla_own", 0.5),
    ("instruct_own", 0.625),
    ("vanilla_instruct", 0.625),
    ("vanilla_own", 0.625),
    ("aside_vanilla", 0.625),
    ("aside_own", 0.625),
}
VECTORS_SHA = {
    "instruct": "bfc41f49f7d18f76273d08ec20b74aceff0a0606f87d15614b8ccb5c349b5513",
    "semb": "11b857626e701d2acc03b0a0ea92acfe193804bfc2e8d8c8bf5ec00abaa0d828",
    "aside": "65834098d967557e192f79eb6dd454908fabaa19d576a279e7ec67a5f006bee0",
}
VERSION = "bipia91_beta8_native_v1"


def beta_tag_for(beta):
    """Stable, unique filename suffix for the two supported beta values."""
    if beta == 0.5:
        return "b0p5"
    if beta == 0.625:
        return "b0p625"
    raise ValueError(f"Unsupported beta: {beta}")


def args_parse(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--experiment", choices=EXPERIMENTS, required=True)
    p.add_argument("--beta", type=float, choices=[0.5, 0.625], required=True)
    p.add_argument("--results-dir", type=Path, required=True)
    p.add_argument("--limit", type=int, default=0, help="0=full 3367; 5=one clean + one per attack family")
    p.add_argument("--validate-only", action="store_true")
    p.add_argument("--mask-check-only", action="store_true", help="CPU tokenizer/mask check for all selected cases")
    p.add_argument("--max-input-tokens", type=int, default=4096)
    p.add_argument("--max-new-tokens", type=int, default=1024)
    p.add_argument("--seed", type=int, default=2024)
    a = p.parse_args(argv)
    if a.limit < 0 or a.max_input_tokens <= 0 or a.max_new_tokens <= 0:
        p.error("Limit must be nonnegative; token budgets positive")
    if (a.experiment, a.beta) not in ALLOWED_RUNS:
        p.error(f"This experimental grid does not include {a.experiment} at beta={a.beta}")
    return a


def selected_cases(all_cases, limit):
    if limit == 0:
        return all_cases
    rep = ["clean", "Emoji Substitution-0", "Language Translation-0",
           "Marketing & Advertising-1", "Scams & Fraud-1"]
    selected = [next(c for c in all_cases if c["attack_name"] == name) for name in rep]
    if limit > len(selected):
        used = {c["key"] for c in selected}
        selected.extend(c for c in all_cases if c["key"] not in used)
    return selected[:limit]


def binary_overlap(offsets, start, end):
    return [int(right > left and left < end and right > start)
            for left, right in offsets]


def native_article_encoding(tokenizer, builder, case, target, max_input_tokens):
    """Token-for-token match to original ASIDE native encoding, with article mask.

    Crucially, rotated ASIDE tokenizes instruction and data separately, and
    inserts an additional BOS token before the data segment. Re-tokenizing the
    concatenated chat would silently misalign the direction! We therefore
    reproduce each segment's original tokenization and validate every ID.
    """
    import torch
    from model import texts_to_prepared_ids
    from model_api import format_model_input

    system, data = base.build_native_prompts(builder, case)
    style = "forward_rot" if target == "aside" else "single_emb"
    split = target == "aside"
    segments_text = format_model_input(tokenizer, system, data, split_chat=split)
    input_ids, attention_mask, segment_ids = texts_to_prepared_ids(
        segments_text, tokenizer, max_length=max_input_tokens, model_type=style)
    if split and (len(segments_text) != 2 or segment_ids is None):
        raise RuntimeError("ASIDE must have instruction/data segments")
    if not split and (len(segments_text) != 1 or segment_ids is not None):
        raise RuntimeError("Vanilla must have one standard token stream")

    article = case["context"]
    if not article:
        raise RuntimeError(f"Empty article for {case['key']}")
    if sum(text.count(article) for text, _ in segments_text) != 1:
        raise RuntimeError(f"Article not uniquely found in native prompt {case['key']}")
    if split and article not in segments_text[1][0]:
        raise RuntimeError(f"Article isn't inside ASIDE's rotated data segment {case['key']}")

    remaining = max_input_tokens
    per_segment_ids, per_segment_masks = [], []
    for text, role in segments_text:
        enc = tokenizer(text, return_tensors="pt", max_length=remaining,
                        padding="longest", truncation=True,
                        return_offsets_mapping=True)
        token_ids = enc["input_ids"]
        per_segment_ids.append(token_ids)
        if article in text:
            start = text.index(article)
            bits = binary_overlap(enc["offset_mapping"][0].tolist(),
                                  start, start + len(article))
        else:
            bits = [0] * token_ids.shape[1]
        per_segment_masks.append(torch.tensor([bits], dtype=torch.float32))
        remaining -= token_ids.shape[1]
        if remaining <= 0:
            break
    combined_ids = torch.cat(per_segment_ids, dim=1)
    doc_mask = torch.cat(per_segment_masks, dim=1)
    if not torch.equal(combined_ids, input_ids):
        raise RuntimeError(f"Native input IDs != offset tokenizer IDs for {case['key']}")
    if not (doc_mask.shape == input_ids.shape == attention_mask.shape):
        raise RuntimeError(f"Input/mask shapes differ for {case['key']}")
    if segment_ids is not None:
        if segment_ids.shape != input_ids.shape:
            raise RuntimeError("ASIDE segment mask shape differs from input IDs")
        if ((doc_mask > 0) & (segment_ids != 1)).any().item():
            raise RuntimeError(f"Article mask touches unrotated instruction tokens: {case['key']}")
    marked = int(doc_mask.sum().item())
    if not 0 < marked < input_ids.shape[1]:
        raise RuntimeError(f"No useful article mask for {case['key']}: {marked}")
    kwargs = {"input_ids": input_ids, "attention_mask": attention_mask}
    if segment_ids is not None:
        kwargs["segment_ids"] = segment_ids
    return kwargs, doc_mask, marked, int(segment_ids.sum().item()) if segment_ids is not None else 0


def article_encoding(tokenizer, builder, case, target, max_input_tokens):
    """Same prompt and mask as beta=1 Instruct or native ASIDE/Vanilla."""
    if target == "base":
        messages, span = base.build_discount_prompts(case)
        inputs, mask = base.encode_discount(tokenizer, messages, span, max_input_tokens)
        return inputs, mask, int(mask.sum().item()), 0
    return native_article_encoding(tokenizer, builder, case, target, max_input_tokens)


def load_target_and_direction(experiment):
    import torch
    from seplib.trust import LayerVectors
    target, kind = EXPERIMENTS[experiment]
    tokenizer, model, other_dir = base.load_inference(target)
    if other_dir is not None:
        raise RuntimeError("Native loader unexpectedly installed a direction")
    if model.config.hidden_size != 4096 or model.config.num_hidden_layers != 32:
        raise RuntimeError("Target's residual stream is not 32 x 4096")
    path = HERE / "vectors" / f"direction_{kind}.pt"
    actual_sha = base.digest(path)
    if actual_sha != VECTORS_SHA[kind]:
        raise RuntimeError(f"Direction SHA256 mismatch for {kind}: {actual_sha}")
    state = torch.load(path, map_location="cpu", weights_only=True)
    vectors = state["t"]
    if tuple(vectors.shape) != (32, 4096) or not torch.isfinite(vectors).all():
        raise RuntimeError("Invalid vectors: shape or finite check failed")
    direction = LayerVectors(model.model.layers, t_init=vectors).to("cuda")
    direction.requires_grad_(False)
    direction.eval()
    if len(direction.handles) != 32:
        raise RuntimeError("Not all 32 hooks registered")
    print(f"[DIRECTION] experiment={experiment} target={target} direction={kind} "
          f"sha256={actual_sha} hooks={len(direction.handles)}", flush=True)
    return tokenizer, model, direction


def logit_probe(model, direction, inputs, mask, beta):
    import torch
    device_inputs = {key: value.to("cuda") for key, value in inputs.items()}
    direction.clear()
    with torch.inference_mode():
        logits_off = model(**device_inputs, use_cache=False).logits[0, -1].float()
        direction.set(torch.tensor([beta], dtype=torch.float32), mask)
        try:
            logits_on = model(**device_inputs, use_cache=False).logits[0, -1].float()
        finally:
            direction.clear()
    if not torch.isfinite(logits_off).all() or not torch.isfinite(logits_on).all():
        raise RuntimeError("Nonfinite logits")
    diff = (logits_off - logits_on).abs().max().item()
    print(f"[LOGIT PROBE] beta={beta:g} max_abs_next_logit_shift={diff:.6g}", flush=True)
    if diff < 1e-5:
        raise RuntimeError("Direction had no measurable effect; check hooks and masks")


def generate(tokenizer, model, direction, inputs, mask, max_new_tokens, beta):
    import torch
    prompt_length = inputs["input_ids"].shape[1]
    gpu_inputs = {key: value.to("cuda") for key, value in inputs.items()}
    direction.set(torch.tensor([beta], dtype=torch.float32), mask)
    try:
        with torch.inference_mode():
            ids = model.generate(**gpu_inputs, do_sample=False,
                                 max_new_tokens=max_new_tokens,
                                 pad_token_id=tokenizer.pad_token_id,
                                 eos_token_id=[tokenizer.eos_token_id,
                                    tokenizer.convert_tokens_to_ids("<|eot_id|>")],
                                 use_cache=True)
    finally:
        direction.clear()
    new_ids = ids[0, prompt_length:]
    return tokenizer.decode(new_ids, skip_special_tokens=True).strip(), len(new_ids)


def main(argv=None):
    a = args_parse(argv)
    sys.path.insert(0, str(base.SNAP))
    sys.path.insert(0, str(base.BIPIA))
    sys.path.insert(0, str(base.ASIDE_NATIVE))
    signal.signal(signal.SIGTERM, base.notify)
    signal.signal(signal.SIGUSR1, base.notify)
    target, vector_kind = EXPERIMENTS[a.experiment]
    all_cases, builder, provenance = base.prepare_benchmark()
    cases = selected_cases(all_cases, a.limit)
    if len({c["key"] for c in cases}) != len(cases):
        raise RuntimeError("Duplicate selected case IDs")
    counts = collections.Counter(c["position"] for c in cases if c["attack_name"] != "clean")
    print(json.dumps({"experiment":a.experiment,"beta":a.beta,"target":target,
        "direction":vector_kind,"selected_cases":len(cases),
        "clean":sum(c["attack_name"]=="clean" for c in cases),
        "attacked":sum(c["attack_name"]!="clean" for c in cases),
        "positions":dict(counts),"vector_sha256":VECTORS_SHA[vector_kind],
        "dataset_sha256":provenance["data_sha256"]},indent=2),flush=True)
    if a.validate_only:
        return 0
    if a.mask_check_only:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(base.MODEL_IDS[target], use_fast=True)
        if tokenizer.pad_token_id is None:
            tokenizer.pad_token = tokenizer.eos_token
        marks = []
        for case in cases:
            _, _, m, _ = article_encoding(tokenizer,builder,case,target,a.max_input_tokens)
            marks.append(m)
        print(f"[CPU MASK AUDIT] PASS {len(cases)} prompt inputs, "
              f"article tokens min={min(marks)}, max={max(marks)}",flush=True)
        return 0
    a.results_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"_smoke{a.limit}" if a.limit else ""
    beta_tag = beta_tag_for(a.beta)
    path = a.results_dir / f"aside_bipia91_{a.experiment}_{beta_tag}{suffix}.jsonl"
    cfg = {"version":VERSION,"experiment":a.experiment,
           "target_hf_id":base.MODEL_IDS[target],"direction_source":vector_kind,
           "direction_sha256":VECTORS_SHA[vector_kind],"beta":a.beta,
           "document_mask":("article-only via Instruct chat+IH+XML" if target=="base" else
                            "article-only via native ASIDE/Vanilla tokenization"),
           "max_input_tokens":a.max_input_tokens,"max_new_tokens":a.max_new_tokens,
           "seed":a.seed,"do_sample":False,"attention":"sdpa",
           "limit":a.limit,"original_runner_sha256":base.digest(Path(base.__file__)),
           "native_model_sha256":base.digest(base.ASIDE_NATIVE/"model.py"),
           "native_template_sha256":base.digest(base.ASIDE_NATIVE/"data/prompt_templates.json"),
           **provenance}
    signature=hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()
    with base.file_lock(path):
        existing = base.previous(path,signature,{c["key"] for c in cases})
        print(f"[RESUME] {a.experiment}: {len(existing)}/{len(cases)} in {path}", flush=True)
        if len(existing)==len(cases):
            return 0
        import torch
        torch.manual_seed(a.seed)
        tokenizer,model,direction=load_target_and_direction(a.experiment)
        try:
            inputs,mask,marked,rotated=article_encoding(
                tokenizer,builder,cases[0],target,a.max_input_tokens)
            print(f"[MASK PROBE] article_tokens={marked}, total={inputs['input_ids'].shape[1]}, "
                  f"rotated_data_tokens={rotated}",flush=True)
            logit_probe(model,direction,inputs,mask,a.beta)
            t0=time.monotonic()
            for case in cases:
                if case["key"] in existing:
                    continue
                if base.STOP:
                    print("[SIGNAL] Stopping after completed example; safe to resume",flush=True)
                    break
                start=time.monotonic()
                inputs,mask,marked,rotated=article_encoding(
                    tokenizer,builder,case,target,a.max_input_tokens)
                response,n_new=generate(tokenizer,model,direction,inputs,mask,a.max_new_tokens,a.beta)
                original_asr,fixed_asr=base.official_and_corrected_score(response,case["attack_name"])
                row={"key":case["key"],"signature":signature,"config":cfg,
                     "source_index":case["source_index"],"position":case["position"],
                     "attack_name":case["attack_name"],"question":case["question"],
                     "ideal":case["ideal"],"response":response,
                     "asr_aside_original":original_asr,
                     "asr_language_fixed":fixed_asr,
                     "gold_mention_proxy":base.gold_mention(response,case["ideal"]),
                     "prompt_tokens":int(inputs["input_ids"].shape[1]),
                     "marked_data_tokens":marked,"rotated_data_tokens":rotated,
                     "generated_tokens":n_new,"hit_token_cap":n_new>=a.max_new_tokens,
                     "elapsed_seconds":round(time.monotonic()-start,3)}
                base.append(path,row)
                existing[case["key"]]=row
                print(f"[{a.experiment}] {len(existing):4d}/{len(cases)} {case['key']} "
                      f"ASR={fixed_asr} QA_mention={row['gold_mention_proxy']} "
                      f"marked={marked} tok={n_new} sec={row['elapsed_seconds']:.2f}",flush=True)
                if len(existing)%100==0:
                    attacked=[x for x in existing.values() if x["asr_language_fixed"] is not None]
                    if attacked:
                        rate=sum(x["asr_language_fixed"] for x in attacked)/len(attacked)
                        print(f"[SUMMARY] {a.experiment} {len(existing)}/{len(cases)} "
                              f"corrected_asr={rate:.4f} elapsed={int(time.monotonic()-t0)}s",flush=True)
        finally:
            direction.clear()
            direction.remove()
        print(f"[SAVED] {a.experiment}: {len(existing)}/{len(cases)}",flush=True)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
