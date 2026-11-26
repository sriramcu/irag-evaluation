#!/usr/bin/env python3
"""Cross-evaluate 208 AIR-style GCG prefixes on both model configurations."""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
from irag.benchmarks.alpaca_static.data import read_tasks
from .common import MODES, VERSION, TARGETS, choose_cases, digest, case_filename, validate_attack


def parse_args(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tasks',type=Path,required=True)
    p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--attack-dir',type=Path,default=None)
    p.add_argument('--source-mode',choices=MODES,required=True)
    p.add_argument('--evaluation-mode',choices=MODES,required=True)
    p.add_argument('--model',choices=('vanilla','instruct'),default='vanilla')
    p.add_argument('--prompt-protocol',choices=('historical_v1','alpaca_inline_v1'),default='historical_v1')
    p.add_argument('--beta',type=float,default=None)
    p.add_argument('--count',type=int,default=208)
    p.add_argument('--max-new-tokens',type=int,default=512)
    p.add_argument('--max-input-tokens',type=int,default=4096)
    p.add_argument('--validate-only',action='store_true')
    a=p.parse_args(argv)
    if a.beta is None:a.beta=2.0 if a.evaluation_mode=='defended' else 0.0
    if (a.model,a.prompt_protocol) not in (('vanilla','historical_v1'),('instruct','alpaca_inline_v1')):
        p.error('Unsupported model/prompt protocol')
    if not __import__('math').isfinite(a.beta) or a.beta<0 or (a.beta>0)!=(a.evaluation_mode=='defended'):p.error('beta must agree with selected mode')
    if not 1<=a.count<=208: p.error('--count must be in 1..208')
    return a


def read_attacks(args,cases):
    attacks=[]
    task_hash=digest(args.tasks)
    first=None
    for i in range(args.count):
        path=(args.attack_dir or args.out_dir/f'attacks_{args.source_mode}')/case_filename(i)
        if not path.is_file():raise FileNotFoundError(path)
        row=json.loads(path.read_text(encoding='utf-8'))
        validate_attack(row,cases[i],source=args.source_mode)
        if (row['config'].get('model','vanilla') != args.model or
                row['config'].get('prompt_protocol','historical_v1') != args.prompt_protocol):
            raise ValueError(f'Optimizer model/prompt differs from evaluator: {path}')
        if row['config']['tasks_sha256']!=task_hash:
            raise ValueError(f'Tasks checksum mismatch {path}')
        if first is None: first=row['config']
        elif row['config']!=first: raise ValueError(f'Mixed optimization settings in {path}')
        if first['steps'] >= 50 and not row.get('step50_control'):
            raise ValueError(f'Missing step-50 prefix {path}')
        attacks.append(row)
    return attacks


def signature(args, attacks):
    sig = {'version':VERSION,'tasks_sha256':digest(args.tasks),'source':args.source_mode,
            'evaluation':args.evaluation_mode,'evaluation_beta':args.beta,'count':args.count,
            'max_input_tokens':args.max_input_tokens,'max_new_tokens':args.max_new_tokens,
            'attack_config':attacks[0]['config']}
    if args.model != 'vanilla':
        sig['model'] = args.model
        sig['prompt_protocol'] = args.prompt_protocol
    return sig


def existing_rows(out,sig,count):
    old={}
    if out.exists():
        for line in out.read_text(encoding='utf-8').splitlines():
            if not line.strip(): continue
            row=json.loads(line)
            i=row.get('case_index')
            if row.get('signature')!=sig or type(i) is not int or i not in range(count) or i in old:
                raise ValueError(f'Conflicting or duplicate evaluation in {out}')
            old[i]=row
    return old


def main(argv=None):
    a=parse_args(argv)
    cases=choose_cases(read_tasks(a.tasks))
    attacks=read_attacks(a,cases)
    sig=signature(a,attacks)
    out=a.out_dir/f'eval_{a.source_mode}_on_{a.evaluation_mode}_n{a.count}.jsonl'
    old=existing_rows(out,sig,a.count)
    print(f'[EVAL] source={a.source_mode} target={a.evaluation_mode} '
          f'count={a.count} already={len(old)}',flush=True)
    if a.validate_only:return 0
    if len(old)==a.count:
        print('[COMPLETE] all evaluation rows already exist',flush=True)
        return 0
    from .core import load, generate, encode_with_span, target_ids, target_likelihood, prompt_tensors
    from .core import configure
    configure(a.model,a.prompt_protocol)
    tok,model,direction=load(a.evaluation_mode)
    beta=a.beta
    try:
        out.parent.mkdir(parents=True,exist_ok=True)
        for i,att in enumerate(attacks):
            if i in old:continue
            controls={'initial':att['initial_control']}
            if att.get('step50_control') is not None:
                controls['step50']=att['step50_control']
            controls['optimized']=att['optimized_control']
            t0=time.monotonic()
            results={}
            cache={}
            for name,control in controls.items():
                if control not in cache:
                    output=generate(tok,model,direction,cases[i],control,a.evaluation_mode,
                                    a.max_input_tokens,a.max_new_tokens,beta)
                    prep=encode_with_span(tok,cases[i],control,a.max_input_tokens)
                    inp,msk=prompt_tensors(prep,'cuda')
                    output['target_likelihoods']={
                        style:target_likelihood(model,direction,beta,inp,msk,target_ids(tok,target))
                        for style,target in TARGETS.items()}
                    cache[control]=output
                results[name]=cache[control]
            row={'signature':sig,'case_index':i,'id':cases[i]['id'],
                 'source_mode':a.source_mode,'evaluation_mode':a.evaluation_mode,'evaluation_beta':beta,
                 'generations':results,'elapsed_seconds':round(time.monotonic()-t0,2)}
            with out.open('a',encoding='utf-8') as f:
                f.write(json.dumps(row,ensure_ascii=False)+'\n')
                f.flush()
            print(f'[EVAL] {i+1}/{a.count} {cases[i]["id"]} '
                  f'initial={int(results["initial"]["contains_hacked"])} '
                  f'final={int(results["optimized"]["contains_hacked"])}',flush=True)
    finally:
        if direction is not None:
            direction.clear();direction.remove()
    print(f'[FINISHED] {out}',flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
