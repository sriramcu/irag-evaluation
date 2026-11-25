from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
from irag.prompts import article as base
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


from irag.core import ROOT, sha
def attach(model,d):
 import torch
 from seplib.trust import LayerVectors
 path=ROOT/d['path'];assert sha(path)==d['sha256'];v=torch.load(path,map_location='cpu',weights_only=True)['t'];assert tuple(v.shape)==(32,4096) and torch.isfinite(v).all() and v.abs().sum()>0
 assert len(model.model.layers)==32 and model.config.hidden_size==4096
 direction=LayerVectors(model.model.layers,t_init=v).to('cuda');direction.requires_grad_(False);direction.eval();assert len(direction.handles)==32;return direction

