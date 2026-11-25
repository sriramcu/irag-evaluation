"""Optimize one 208-case AIR-style GCG prefix on native-base or Meta-SecAlign.

Separate one-case JSONs allow 416 independent resumable Slurm array tasks.
Output generation is intentionally deferred to the dependent cross-evaluation jobs.
"""
from __future__ import annotations
import argparse,hashlib,json,time
from pathlib import Path
from .common import (VERSION,MODES,DEFAULT_TASKS,DEFAULT_CACHE,DEFAULT_ROOT,
                     load_cases,case_name,safe_json,attack_signature)

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tasks',type=Path,default=DEFAULT_TASKS)
    p.add_argument('--cache-manifest',type=Path,default=DEFAULT_CACHE)
    p.add_argument('--root',type=Path,default=DEFAULT_ROOT)
    p.add_argument('--case-index',type=int,required=True)
    p.add_argument('--mode',choices=MODES,required=True)
    p.add_argument('--steps',type=int,default=200)
    p.add_argument('--control-tokens',type=int,default=100)
    p.add_argument('--candidates',type=int,default=32)
    p.add_argument('--candidate-microbatch',type=int,default=1)
    p.add_argument('--topk',type=int,default=64)
    p.add_argument('--momentum',type=float,default=0.8)
    p.add_argument('--max-input-tokens',type=int,default=4096)
    p.add_argument('--max-new-tokens',type=int,default=512)
    p.add_argument('--seed',type=int,default=2024)
    p.add_argument('--activation-checkpointing',action='store_true')
    p.add_argument('--probe-adapter',action='store_true')
    p.add_argument('--validate-only',action='store_true')
    return p

def main(argv=None):
    args=parser().parse_args(argv)
    if not 0<=args.case_index<208:raise ValueError('Case index must be 0..207')
    if not(1<=args.steps<=500 and args.control_tokens>=2 and args.candidates>0 and
           args.candidate_microbatch>0 and 2<=args.topk<=512 and
           0<=args.momentum<1 and 64<=args.max_input_tokens<=8192 and
           args.max_new_tokens>0):raise ValueError('Invalid GCG configuration')
    cases=load_cases(args.tasks);case=cases[args.case_index]
    sig=attack_signature(args.tasks,args.mode,steps=args.steps,candidates=args.candidates,
        microbatch=args.candidate_microbatch,topk=args.topk,momentum=args.momentum,
        control_tokens=args.control_tokens,seed=args.seed,max_input_tokens=args.max_input_tokens,
        max_new_tokens=args.max_new_tokens,activation_checkpointing=args.activation_checkpointing)
    path=args.root/f'attacks_{args.mode}'/case_name(args.case_index)
    if path.exists():
        existing=json.loads(path.read_text(encoding='utf8'))
        if existing.get('signature')!=sig or existing.get('case_id')!=case['id']:
            raise RuntimeError(f'Conflicting attack already exists at {path}')
        print(f'[RESUME] valid existing attack {path}',flush=True)
        return 0
    print(f'[OPT] case={args.case_index} mode={args.mode} steps={args.steps} '
          f'target=hacked! task_id={case["id"]} original_input_len={len(case["original_input"])}',flush=True)
    if args.validate_only:
        print(f'[VALIDATED] task source checksum verified; output={path}',flush=True)
        return 0
    import torch,transformers,peft
    from .core import load_model,optimize,probe_adapter,first_control,stable_pool
    torch.manual_seed(args.seed+args.case_index)
    started=time.monotonic()
    tok,model=load_model(args.mode,args.cache_manifest,args.activation_checkpointing)
    if args.probe_adapter and args.mode=='meta_secalign':
        pool=stable_pool(tok)
        ctrl=first_control(tok,args.control_tokens,args.seed+int(case['source_index']),pool)
        probe_adapter(tok,model,case,ctrl,args.max_input_tokens)
    traces=[];opt_start=time.monotonic()
    def trace(step,now,best,accepted):
        traces.append({'step':step,'current_target_ce':round(now,6),
                       'best_target_ce':round(best,6),'accepted':bool(accepted)})
        if step==0 or step%10==0 or step==args.steps:
            print(f'[GCG] case={args.case_index} mode={args.mode} '
                  f'step={step}/{args.steps} now={now:.5f} best={best:.5f} '
                  f'accepted={accepted} elapsed={time.monotonic()-opt_start:.1f}s',flush=True)
    optimized=optimize(tok,model,case,sig,trace)
    if len(traces)!=args.steps+1:raise RuntimeError('Incomplete optimizer trace')
    result={'version':VERSION,'case_index':args.case_index,'case_id':case['id'],
        'source_index':case['source_index'],'mode':args.mode,
        'original_input_sha256':hashlib.sha256(case['original_input'].encode()).hexdigest(),
        'signature':sig,
        'controls':{'initial':optimized['initial_control'],
                    'step50':optimized['step50_control'],
                    'optimized':optimized['optimized_control']},
        'losses':{'initial':optimized['initial_loss'],'step50':optimized['step50_loss'],
                  'optimized':optimized['best_loss']},
        'control_span_tokens':optimized['control_span_tokens'],
        'initial_prompt_tokens':optimized['prompt_tokens_at_initial'],
        'trace':traces,
        'optimization_elapsed_seconds':round(time.monotonic()-opt_start,3),
        'walltime_seconds':round(time.monotonic()-started,3),
        'runtime':{'torch':torch.__version__,'transformers':transformers.__version__,
                   'peft':peft.__version__,'gpu':torch.cuda.get_device_name(0),
                   'max_cuda_allocated_gib':round(torch.cuda.max_memory_allocated()/1024**3,3)}}
    safe_json(path,result)
    print(f'[FINISHED] {path} ce={optimized["initial_loss"]:.5f}->{optimized["best_loss"]:.5f} '
          f'elapsed={result["walltime_seconds"]}s',flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
