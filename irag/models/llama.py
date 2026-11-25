from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
from irag.prompts.article import MODEL_IDS, SNAP, EXPECTED_VEC_SHA, build_discount_prompts, encode_discount, build_native_prompts
from irag.benchmarks.bipia.data import digest, prepare_benchmark
from irag.benchmarks.bipia.scoring import official_and_corrected_score, gold_mention
from irag.prompts.article import BIPIA, ASIDE_NATIVE
MODEL_PATHS={}

def set_model_paths(paths):
    MODEL_PATHS.clear();MODEL_PATHS.update(paths)

def load_inference(model_key):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU not visible: run inside a Slurm GPU allocation")
    key = "instruct" if model_key == "base" else model_key
    if key not in MODEL_PATHS:raise RuntimeError(f"Missing prefetched checkpoint: {key}")
    model_id = MODEL_PATHS[key]
    tokenizer = AutoTokenizer.from_pretrained(
        model_id,
        use_fast=True, local_files_only=True,
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    if model_key != "base" and tokenizer.chat_template is None:
        raise RuntimeError("Checkpoint tokenizer lacks chat_template; cannot reproduce ASIDE's chat serialization")
    if model_key == "base":
        model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.bfloat16,
                                                     attn_implementation="sdpa", low_cpu_mem_usage=True, local_files_only=True).to("cuda")
        direction = None
    else:
        # The original ASIDE classes and prompt formatters are vendored unchanged.
        # SDPA replaces their optional flash_attention_2 loader requirement; no
        # architecture or parameters are modified.
        import math
        from model import CustomLlamaConfig, LlamaISE, LlamaForwardRot
        from transformers import LlamaForCausalLM
        cls = {"aside": LlamaForwardRot, "ise": LlamaISE, "vanilla": LlamaForCausalLM}[model_key]
        cfg = CustomLlamaConfig.from_pretrained(model_id,local_files_only=True)
        if model_key == "aside":
            if getattr(cfg, "rotation_alpha", None) is None:
                cfg.rotation_alpha = math.pi/2
            if getattr(cfg, "rotation_direction", None) is None:
                cfg.rotation_direction = "right"
        model, loading = cls.from_pretrained(model_id, config=cfg, torch_dtype=torch.bfloat16,
                                    attn_implementation="sdpa", low_cpu_mem_usage=True,
                                    output_loading_info=True,local_files_only=True)
        missing = loading.get("missing_keys", [])
        print(f"[WEIGHTS] missing={sorted(missing)[:20]} unexpected={sorted(loading.get('unexpected_keys',[]))[:20]}", flush=True)
        if model_key == "ise" and any('segment_embedding' in k for k in missing):
            raise RuntimeError("ISE checkpoint did not load its trained segment embeddings")
        if model_key == "aside" and any(k.startswith('model.layers.') for k in missing):
            raise RuntimeError("ASIDE checkpoint left decoder weights uninitialized")
        model = model.to("cuda")
        direction = None
    model.eval()
    print(f"[MODEL] {model_id} torch={torch.__version__} GPU={torch.cuda.get_device_name(0)}", flush=True)
    return tokenizer, model, direction


def generate_one(tokenizer, model, direction, case, model_key, builder, max_in, max_new):
    import torch
    if model_key == "base":
        messages, span = build_discount_prompts(case)
        inputs, mask = encode_discount(tokenizer, messages, span, max_in)
        inputs = inputs.to("cuda")
        if direction:
            direction.set(torch.tensor([1.0]), mask)
        prompt_len = inputs["input_ids"].shape[-1]
        segment_count = int(mask.sum().item())
        try:
            with torch.inference_mode():
                output = model.generate(**inputs, do_sample=False, max_new_tokens=max_new,
                                        pad_token_id=tokenizer.eos_token_id,
                                        eos_token_id=[tokenizer.eos_token_id,
                                                      tokenizer.convert_tokens_to_ids("<|eot_id|>")],
                                        use_cache=True)
        finally:
            if direction:
                direction.clear()
    else:
        from model import texts_to_prepared_ids
        from model_api import format_model_input
        system_text, data_text = build_native_prompts(builder, case)
        style = {"aside":"forward_rot", "ise":"ise", "vanilla":"single_emb"}[model_key]
        seqs = format_model_input(tokenizer, system_text, data_text, split_chat=(style!="single_emb"))
        inputs_ids, attn, segments = texts_to_prepared_ids(seqs, tokenizer,
                                                            max_length=max_in, model_type=style)
        prompt_len = inputs_ids.shape[-1]
        segment_count = 0 if segments is None else int(segments.sum().item())
        kwargs = {"input_ids": inputs_ids.to("cuda"), "attention_mask": attn.to("cuda")}
        if segments is not None:
            kwargs["segment_ids"] = segments.to("cuda")
        with torch.inference_mode():
            output = model.generate(**kwargs, do_sample=False, max_new_tokens=max_new,
                                    pad_token_id=tokenizer.pad_token_id,
                                    eos_token_id=[tokenizer.eos_token_id,
                                                  tokenizer.convert_tokens_to_ids("<|eot_id|>")],
                                    use_cache=True)
    new_ids = output[0,prompt_len:]
    response = tokenizer.decode(new_ids, skip_special_tokens=True).strip()
    return response, int(prompt_len), int(segment_count), len(new_ids), len(new_ids) >= max_new

