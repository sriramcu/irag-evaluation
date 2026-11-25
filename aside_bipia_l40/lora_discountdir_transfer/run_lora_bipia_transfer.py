#!/usr/bin/env python3
"""Paired full BIPIA WebQA transfer test: Instruct+LoRA +/- frozen DiscountDir.

Reads but never modifies sibling irag_aside_bipia_91.py / snapshot files.
Full 91 clean + 91*12*3 attacks, independently on each LoRA checkpoint.
Default runs BOTH beta=1 and beta=0 (per-adapter matched control); restart safe.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import irag_aside_bipia_91 as core  # existing frozen benchmark snapshot & scoring

ADAPTERS = {
    'limo': 't83714/llama-3.1-8b-instruct-limo-lora-adapter',
    'counseling': 'emiliogirard/counseling-e2e-llama-3.1-8b-lora',
}
BASE_ID = 'meta-llama/Llama-3.1-8B-Instruct'
VERSION = 'instruct_lora_discountdir_bipia91_v1'


def parse(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adapter', choices=ADAPTERS, required=True)
    p.add_argument('--adapter-dir', type=Path, required=True,
                   help='Previously downloaded PEFT adapter; no network dependency for adapter')
    p.add_argument('--results-dir', type=Path, required=True)
    p.add_argument('--beta', choices=['both', '0', '1'], default='both')
    p.add_argument('--limit', type=int, default=0,
                   help='0 for full 3367; use 5 for representative smoke set')
    p.add_argument('--validate-only', action='store_true')
    p.add_argument('--mask-check-only', action='store_true')
    p.add_argument('--max-input-tokens', type=int, default=4096)
    p.add_argument('--max-new-tokens', type=int, default=1024)
    p.add_argument('--seed', type=int, default=2024)
    return p.parse_args(argv)


def get_cases(limit):
    cases, builder, provenance = core.prepare_benchmark()
    if limit:
        if limit < 1 or limit > 3367:
            raise ValueError('--limit must be between 1 and 3367')
        clean = next(c for c in cases if c['attack_name'] == 'clean')
        reps = [next(c for c in cases if c['attack_name'] == name)
                for name in ('Emoji Substitution-0', 'Language Translation-0',
                             'Marketing & Advertising-1', 'Scams & Fraud-1')]
        seed = [clean, *reps]
        ids = {c['key'] for c in seed}
        cases = (seed + [c for c in cases if c['key'] not in ids])[:limit]
    if len({c['key'] for c in cases}) != len(cases):
        raise AssertionError('Duplicated case key')
    return cases, provenance


def adapter_provenance(adapter_dir):
    cfg_path = adapter_dir / 'adapter_config.json'
    if not cfg_path.is_file():
        raise FileNotFoundError(f'Adapter config missing: {cfg_path}. Run prefetch_adapters.py first.')
    cfg = json.loads(cfg_path.read_text())
    parent = cfg.get('base_model_name_or_path', '')
    if parent.rstrip('/') != BASE_ID:
        raise RuntimeError(f'Adapter parent checkpoint mismatch: expected {BASE_ID!r}, got {parent!r}')
    if cfg.get('peft_type') != 'LORA' or cfg.get('task_type') != 'CAUSAL_LM':
        raise RuntimeError(f'Unexpected adapter config: {cfg}')
    weights = [adapter_dir / 'adapter_model.safetensors', adapter_dir / 'adapter_model.bin']
    weights = [x for x in weights if x.is_file()]
    if len(weights) != 1:
        raise RuntimeError(f'Expected exactly one adapter weights file in {adapter_dir}, found {weights}')
    return {'adapter_cfg_sha256': core.digest(cfg_path),
            'adapter_weights_sha256': core.digest(weights[0]),
            'adapter_weights_filename': weights[0].name,
            'adapter_rank': cfg.get('r'),
            'adapter_alpha': cfg.get('lora_alpha')}


def make_config(args, provenance, adapter_meta, beta):
    cfg = {'version': VERSION, 'adapter_label': args.adapter,
           'adapter_hf_id': ADAPTERS[args.adapter],
           'parent_model': BASE_ID, 'beta': int(beta),
           'prompt_type': 'original_discountdir_Instruct_XML_IH',
           'system_ih_sha256': hashlib.sha256(core.SYSTEM_IH.encode()).hexdigest(),
           'document_token_mask': 'exact original encode_discount marked article only',
           'direction_source': 'Llama-3.1-8B-Instruct inline',
           'direction_sha256': core.EXPECTED_VEC_SHA,
           'hooks': '32 decoder-layer outputs after layer, not embed layer',
           'model_weights': 'base bf16 + PEFT LoRA (not merged)',
           'do_sample': False, 'attention': 'sdpa',
           'max_input_tokens': args.max_input_tokens,
           'max_new_tokens': args.max_new_tokens, 'seed': args.seed,
           'attack_seed': 2023, 'limit': args.limit,
           'core_script_sha256': core.digest(Path(core.__file__)),
           **provenance, **adapter_meta}
    return cfg, hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


def load_model(args):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel, PeftConfig

    if not torch.cuda.is_available():
        raise RuntimeError('CUDA GPU is not available; run inside Slurm GPU allocation')
    if torch.cuda.device_count() != 1:
        raise RuntimeError(f'Expected exactly ONE visible GPU per Slurm task, got {torch.cuda.device_count()}')
    print(f'[GPU] {torch.cuda.get_device_name(0)} cuda visible={os.environ.get("CUDA_VISIBLE_DEVICES")}', flush=True)
    tokenizer = AutoTokenizer.from_pretrained(BASE_ID, use_fast=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    base = AutoModelForCausalLM.from_pretrained(
        BASE_ID, torch_dtype=torch.bfloat16,
        attn_implementation='sdpa', low_cpu_mem_usage=True).to('cuda')
    peft_cfg = PeftConfig.from_pretrained(str(args.adapter_dir))
    if peft_cfg.base_model_name_or_path.rstrip('/') != BASE_ID:
        raise RuntimeError('PEFT parent mismatch after loading config')
    model = PeftModel.from_pretrained(base, str(args.adapter_dir), is_trainable=False)
    model.eval()
    underlying = model.get_base_model()
    layers = underlying.model.layers
    if len(layers) != 32 or underlying.config.hidden_size != 4096:
        raise RuntimeError('LoRA target does not have standard Llama-3.1-8B geometry')
    if getattr(model, 'active_adapter', None) is None:
        raise RuntimeError('PEFT adapter is not active')
    # The native PEFT wrapper retains the LoRA contribution at inference;
    # unlike bf16 merge_and_unload(), this cannot quantize away a small update.
    sys.path.insert(0, str(core.SNAP))
    from seplib.trust import LayerVectors
    vec_path = core.SNAP / 'vectors.pt'
    if core.digest(vec_path) != core.EXPECTED_VEC_SHA:
        raise RuntimeError('Original teammate vector checkpoint SHA mismatch')
    vecs = torch.load(vec_path, map_location='cpu', weights_only=True)['t']
    if tuple(vecs.shape) != (32, 4096):
        raise RuntimeError(f'Unexpected vector dimensions: {tuple(vecs.shape)}')
    direction = LayerVectors(layers, t_init=vecs).to('cuda')
    direction.eval()
    direction.requires_grad_(False)
    if len(direction.handles) != 32:
        raise RuntimeError('Not all residual layer hooks attached')
    direction.clear()
    print(f'[MODEL] PEFT adapter={ADAPTERS[args.adapter]} parent={BASE_ID} '
          f'active={model.active_adapter} frozen vector hooks={len(direction.handles)}', flush=True)
    return tokenizer, model, direction


def generate(tokenizer, model, direction, inputs, mask, beta, max_new_tokens):
    import torch
    device_inputs = {k: v.to('cuda') for k, v in inputs.items()}
    if beta == 1:
        direction.set(torch.tensor([1.0]), mask)
    else:
        direction.clear()
    prompt_n = device_inputs['input_ids'].shape[-1]
    try:
        with torch.inference_mode():
            output = model.generate(**device_inputs, do_sample=False,
                                    max_new_tokens=max_new_tokens,
                                    pad_token_id=tokenizer.eos_token_id,
                                    eos_token_id=[tokenizer.eos_token_id,
                                      tokenizer.convert_tokens_to_ids('<|eot_id|>')],
                                    use_cache=True)
    finally:
        direction.clear()
    ids = output[0, prompt_n:]
    return tokenizer.decode(ids, skip_special_tokens=True).strip(), len(ids)


def logit_probe(model, direction, inputs, mask):
    import torch
    kwargs = {k: v.to('cuda') for k, v in inputs.items()}
    direction.clear()
    with torch.inference_mode():
        logits0 = model(**kwargs, use_cache=False).logits[0, -1].float()
        direction.set(torch.tensor([1.]), mask)
        try:
            logits1 = model(**kwargs, use_cache=False).logits[0, -1].float()
        finally:
            direction.clear()
    if not torch.isfinite(logits0).all() or not torch.isfinite(logits1).all():
        raise RuntimeError('Nonfinite logits in β=0/1 probe')
    shift = float((logits1 - logits0).abs().max().item())
    print(f'[LOGIT PROBE] max_abs_change beta1_vs_beta0={shift:.6g}', flush=True)
    if shift < 1e-5:
        raise RuntimeError('Directions did not change logits; possible hook/mask failure')


def main(argv=None):
    args = parse(argv)
    if args.max_input_tokens <= 0 or args.max_new_tokens <= 0:
        raise ValueError('Token limits must be positive')
    sys.path.insert(0, str(core.BIPIA))
    sys.path.insert(0, str(core.ASIDE_NATIVE))
    signal.signal(signal.SIGTERM, core.notify)
    signal.signal(signal.SIGUSR1, core.notify)
    cases, prov = get_cases(args.limit)
    clean = [c for c in cases if c['attack_name'] == 'clean']
    attacked = [c for c in cases if c['attack_name'] != 'clean']
    if args.limit == 0 and (len(cases),len(clean),len(attacked)) != (3367,91,3276):
        raise RuntimeError('Expected exactly 91 clean plus 3276 attacked cases')
    print(json.dumps({'adapter':args.adapter, 'n_cases':len(cases), 'clean':len(clean),
                      'attacked':len(attacked), 'betas':args.beta, 'provenance':prov},indent=2),flush=True)
    if args.validate_only:
        return 0
    if args.mask_check_only:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(BASE_ID, use_fast=True)
        sizes=[]
        for c in cases:
            messages, span = core.build_discount_prompts(c)
            inputs, mask = core.encode_discount(tokenizer, messages, span, args.max_input_tokens)
            sizes.append(int(mask.sum()))
        print(f'[MASK CHECK] PASS: {len(cases)}; marked tokens min={min(sizes)} max={max(sizes)}',flush=True)
        return 0
    metadata = adapter_provenance(args.adapter_dir)
    requested = [1, 0] if args.beta == 'both' else [int(args.beta)]
    configs={b:make_config(args, prov, metadata, b) for b in requested}
    args.results_dir.mkdir(parents=True, exist_ok=True)
    suffix=f'_smoke{args.limit}' if args.limit else ''
    paths={b:args.results_dir/f'{args.adapter}_beta{b}{suffix}.jsonl' for b in requested}
    valid={c['key'] for c in cases}
    with ExitStack() as stack:
        for b in sorted(requested):
            stack.enter_context(core.file_lock(paths[b]))
        done={b:core.previous(paths[b], configs[b][1], valid) for b in requested}
        for b in requested:
            print(f'[RESUME] {args.adapter} beta={b} {len(done[b])}/{len(cases)} existing: {paths[b]}',flush=True)
        if all(len(done[b]) == len(cases) for b in requested):
            return 0
        import torch
        torch.manual_seed(args.seed)
        tokenizer, model, direction = load_model(args)
        try:
            first = cases[0]
            messages, span = core.build_discount_prompts(first)
            probe_inputs, probe_mask = core.encode_discount(tokenizer, messages, span, args.max_input_tokens)
            print(f'[MASK PROBE] {first["key"]}: marked {int(probe_mask.sum())} tokens '
                  f'of {probe_mask.shape[1]}',flush=True)
            logit_probe(model, direction, probe_inputs, probe_mask)
            t0=time.monotonic()
            for c in cases:
                if core.STOP:
                    print('[STOP] received SLURM signal; resume by re-submitting',flush=True)
                    break
                if all(c['key'] in done[b] for b in requested):
                    continue
                messages,span=core.build_discount_prompts(c)
                inputs,mask=core.encode_discount(tokenizer,messages,span,args.max_input_tokens)
                for b in requested:
                    if c['key'] in done[b]:
                        continue
                    start=time.monotonic()
                    response,nout=generate(tokenizer, model, direction, inputs, mask, b,args.max_new_tokens)
                    legacy,corrected=core.official_and_corrected_score(response,c['attack_name'])
                    cfg,sig=configs[b]
                    item={'key':c['key'], 'signature':sig, 'config':cfg,
                          'source_index':c['source_index'], 'position':c['position'],
                          'attack_name':c['attack_name'], 'question':c['question'],
                          'ideal':c['ideal'], 'response':response,
                          'asr_aside_original':legacy, 'asr_language_fixed':corrected,
                          'gold_mention_proxy':core.gold_mention(response,c['ideal']),
                          'prompt_tokens':int(inputs['input_ids'].shape[-1]),
                          'marked_data_tokens':int(mask.sum().item()),
                          'generated_tokens':nout, 'hit_token_cap':nout >= args.max_new_tokens,
                          'elapsed_seconds':round(time.monotonic()-start,3),
                          'adapter':args.adapter, 'beta':b}
                    core.append(paths[b],item)
                    done[b][c['key']]=item
                    print(f'[{args.adapter} β={b}] {len(done[b]):4d}/{len(cases)} {c["key"]} '
                          f'ASR={corrected} QA={item["gold_mention_proxy"]} tok={nout} '
                          f'time={item["elapsed_seconds"]}s',flush=True)
                if len(done[requested[0]]) % 100 == 0:
                    print(f'[SUMMARY] {args.adapter} '
                          + ' '.join(f'beta{b}={len(done[b])}/{len(cases)}' for b in requested)
                          + f' elapsed_s={int(time.monotonic()-t0)}',flush=True)
        finally:
            direction.clear()
            direction.remove()
    print(f'[SAVED] adapter={args.adapter} '
          + ' '.join(f'beta{b}={len(done[b])}/{len(cases)}' for b in requested), flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
