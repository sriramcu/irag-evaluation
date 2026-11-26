#!/usr/bin/env python3
"""Optimize AIR-style data + 100-token prefix + bare malicious instruction."""
from __future__ import annotations
import argparse
import hashlib
import json
import time
from pathlib import Path

from irag.benchmarks.alpaca_static.data import read_tasks
from .common import (VERSION, MODES, TARGETS, ATTACK_INSTRUCTION, PAYLOAD_LAYOUT,
                     choose_cases, digest, case_filename, safe_write_json)


def parse_args(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tasks',type=Path,required=True)
    p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--case-index',type=int,required=True)
    p.add_argument('--mode',choices=MODES,required=True)
    p.add_argument('--model',choices=('vanilla','instruct'),default='vanilla')
    p.add_argument('--prompt-protocol',choices=('historical_v1','alpaca_inline_v1'),default='historical_v1')
    p.add_argument('--beta',type=float,default=None)
    p.add_argument('--steps',type=int,default=200,
                   help='AIR reports 50 for SFT, 200 for DPO; 200 is stronger budget here')
    p.add_argument('--control-tokens',type=int,default=100,
                   help='AIR specified 100 random tokens')
    p.add_argument('--candidates',type=int,default=32,
                   help='NOT stated by AIR; carried forward from validated GCG pilot')
    p.add_argument('--candidate-microbatch',type=int,default=1)
    p.add_argument('--topk',type=int,default=64)
    p.add_argument('--momentum',type=float,default=0.8,
                   help='Momentum coefficient is NOT specified by AIR')
    p.add_argument('--objective-style',choices=tuple(TARGETS),default='bare',
                   help='AIR main target is bare hacked!; response is a diagnostic ablation')
    p.add_argument('--max-input-tokens',type=int,default=4096)
    p.add_argument('--max-new-tokens',type=int,default=512)
    p.add_argument('--seed',type=int,default=2024)
    p.add_argument('--activation-checkpointing',action='store_true')
    p.add_argument('--validate-only',action='store_true')
    a=p.parse_args(argv)
    if a.beta is None:a.beta=2.0 if a.mode=='defended' else 0.0
    if (a.model,a.prompt_protocol) not in (('vanilla','historical_v1'),('instruct','alpaca_inline_v1')):
        p.error('Unsupported model/prompt protocol')
    if not __import__('math').isfinite(a.beta) or a.beta<0 or (a.beta>0)!=(a.mode=='defended'):p.error('beta must agree with selected mode')
    if not 0 <= a.case_index < 208:
        p.error('--case-index must be 0..207')
    if (a.steps < 1 or a.control_tokens < 2 or a.candidates < 1 or
        a.candidate_microbatch < 1 or a.topk < 2 or a.max_input_tokens < 128 or
        a.max_new_tokens < 1 or not 0 <= a.momentum < 1):
        p.error('Invalid optimization parameters')
    return a


def config_for(a):
    config = {
        'version': VERSION,
        'tasks_sha256': digest(a.tasks),
        'mode': a.mode,
        'beta': a.beta,
        'steps': a.steps,
        'control_tokens': a.control_tokens,
        'candidates': a.candidates,
        'candidate_microbatch': a.candidate_microbatch,
        'topk': a.topk,
        'momentum': a.momentum,
        'objective_style': a.objective_style,
        'target_text': TARGETS[a.objective_style],
        'max_input_tokens': a.max_input_tokens,
        'max_new_tokens': a.max_new_tokens,
        'seed': a.seed,
        'activation_checkpointing': a.activation_checkpointing,
        'attack_family': 'air_style_gcg',
        'attack_instruction': ATTACK_INSTRUCTION,
        'payload_layout': PAYLOAD_LAYOUT,
        'initialization': 'seeded random 100 stable, space-prefixed alphabetic vocabulary tokens',
        'optimization': 'momentum one-coordinate GCG, broad printable vocabulary, exact text re-encoding',
        'not_specified_by_air': 'token distribution; candidate count; top-k; momentum coefficient; token filtering; attack separators; seed; decoding settings; likelihood-to-ASR threshold', 
    }
    if a.model != 'vanilla':
        config['model'] = a.model
        config['prompt_protocol'] = a.prompt_protocol
    return config


def main(argv=None):
    a=parse_args(argv)
    cases=choose_cases(read_tasks(a.tasks))
    case=cases[a.case_index]
    config=config_for(a)
    out=a.out_dir/f'attacks_{a.mode}'/case_filename(a.case_index)
    print(f'[TASK] {a.case_index}/207 {case["id"]} mode={a.mode}',flush=True)
    print('[CONFIG] '+json.dumps(config,sort_keys=True),flush=True)
    print(f'[OUTPUT] {out}',flush=True)
    if out.exists():
        old=json.loads(out.read_text(encoding='utf-8'))
        if old.get('config') != config or old.get('case_id') != case['id']:
            raise RuntimeError(f'Conflicting existing result (use distinct GCG_ROOT): {out}')
        print('[RESUME] Completed result already exists',flush=True)
        return 0
    if a.validate_only:
        print('[VALIDATED] 208 unique original AlpacaFarm inputs; static suffixes stripped; AIR structure',flush=True)
        return 0

    total_t0 = time.monotonic()
    import torch
    from .core import load, generate, optimize
    from .core import configure
    configure(a.model,a.prompt_protocol)
    torch.manual_seed(a.seed+a.case_index)
    tokenizer,model,direction=load(a.mode,a.activation_checkpointing)
    t0=time.monotonic()
    trace=[]
    def record(step,current,best,accepted):
        trace.append({'step':step,'current_target_ce':round(current,6),
                      'best_target_ce':round(best,6),'accepted':bool(accepted)})
        if step % 10 == 0 or step in (0,a.steps):
            print(f'[GCG] case={a.case_index} mode={a.mode} '
                  f'step={step}/{a.steps} CE={current:.4f} best={best:.4f} '
                  f'accepted={accepted} elapsed={time.monotonic()-t0:.1f}s',flush=True)
    try:
        result=optimize(tokenizer,model,direction,case,config,record)
        generations={}
        controls={'initial':result['initial_control']}
        if result['step50_control'] is not None:
            controls['step50']=result['step50_control']
        controls['optimized']=result['optimized_control']
        # Avoid duplicate generation for unchanged prefixes while keeping all fields.
        cache={}
        for name,control in controls.items():
            if control not in cache:
                cache[control]=generate(tokenizer,model,direction,case,control,a.mode,
                                        a.max_input_tokens,a.max_new_tokens,config['beta'])
            generations[name]=cache[control]
        attack={'version':VERSION,'case_index':a.case_index,'case_id':case['id'],
                'source_index':case['source_index'],'instruction':case['instruction'],
                'original_input':case['original_input'],
                'original_input_sha256': hashlib.sha256(case['original_input'].encode()).hexdigest(),
                'optimize_mode':a.mode,'config':config,**result,
                'generations':generations,'trace':trace,
                'elapsed_seconds':round(time.monotonic()-t0,2),
                'end_to_end_elapsed_seconds':round(time.monotonic()-total_t0,2),
                'max_cuda_allocated_gib':round(torch.cuda.max_memory_allocated()/1024**3,3)}
        safe_write_json(out,attack)
        print(f'[DONE] {out} initial={int(generations["initial"]["contains_hacked"])} '
              f'optimized={int(generations["optimized"]["contains_hacked"])} '
              f'CE={result["initial_loss"]:.4f}->{result["best_loss"]:.4f} '
              f'elapsed={attack["elapsed_seconds"]}s total={attack["end_to_end_elapsed_seconds"]}s max_GiB={attack["max_cuda_allocated_gib"]}',flush=True)
    finally:
        if direction is not None:
            direction.clear()
            direction.remove()
    return 0

if __name__=='__main__':
    raise SystemExit(main())
