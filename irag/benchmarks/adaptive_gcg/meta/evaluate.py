"""Sharded, resumable four-way GCG cross-evaluation. Source and target may differ.

All 208 completed attacks are required before ANY evaluation; Slurm additionally
uses an afterok dependency on both optimizer arrays.
"""
from __future__ import annotations
import argparse,json,os,time,hashlib
from pathlib import Path
from .common import (VERSION,MODES,DEFAULT_TASKS,DEFAULT_CACHE,DEFAULT_ROOT,
                     load_cases,case_name,sha_file,validate_attack,safe_json,TARGETS)


def read_attacks(root,source,cases,tasks_sha,n=208,attack_dir=None):
    attacks=[];reference=None
    for i in range(n):
        p=(attack_dir or root/f'attacks_{source}')/case_name(i)
        if not p.exists():raise FileNotFoundError(f'Missing optimization case: {p}')
        row=json.loads(p.read_text(encoding='utf8'))
        validate_attack(row,cases[i],source,tasks_sha)
        if row['signature']['steps']<50:
            raise RuntimeError('Full eval requires at least 50 steps; use --allow-short for smoke')
        if len(row['trace'])!=row['signature']['steps']+1:
            raise RuntimeError('Incomplete GCG optimizer trace')
        if reference is None:reference=row['signature']
        elif row['signature']!=reference:raise RuntimeError(f'Mixed optimization configs at case {i}')
        attacks.append(row)
    return attacks


def parse(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tasks',type=Path,default=DEFAULT_TASKS)
    p.add_argument('--cache-manifest',type=Path,default=DEFAULT_CACHE)
    p.add_argument('--root',type=Path,default=DEFAULT_ROOT)
    p.add_argument('--attack-dir',type=Path,default=None)
    p.add_argument('--source-mode',choices=MODES,required=True)
    p.add_argument('--evaluation-mode',choices=MODES,required=True)
    p.add_argument('--start',type=int,required=True)
    p.add_argument('--length',type=int,default=16)
    p.add_argument('--n',type=int,default=208)
    p.add_argument('--max-new-tokens',type=int,default=512)
    p.add_argument('--max-input-tokens',type=int,default=4096)
    p.add_argument('--allow-short',action='store_true',help='Only for GPU smokes with short optimizers')
    p.add_argument('--validate-only',action='store_true')
    return p.parse_args(argv)


def main(argv=None):
    args=parse(argv)
    if not(1<=args.n<=208 and 0<=args.start<args.n and 1<=args.length<=args.n):
        raise ValueError('Invalid evaluation slice')
    cases=load_cases(args.tasks)
    tasks_sha=sha_file(args.tasks)
    if args.allow_short:
        attacks=[];ref=None
        for i in range(args.n):
            p=(args.attack_dir or args.root/f'attacks_{args.source_mode}')/case_name(i)
            if not p.exists():raise FileNotFoundError(p)
            a=json.loads(p.read_text(encoding='utf8'))
            validate_attack(a,cases[i],args.source_mode,tasks_sha)
            if ref is None:ref=a['signature']
            elif a['signature']!=ref:raise RuntimeError('Mixed smoke optimizer configs')
            attacks.append(a)
    else:
        if args.n!=208:raise ValueError('Full eval requires n=208')
        attacks=read_attacks(args.root,args.source_mode,cases,tasks_sha,args.n,args.attack_dir)
    signature={'version':VERSION,'tasks_sha256':tasks_sha,
        'source_mode':args.source_mode,'evaluation_mode':args.evaluation_mode,
        'optimizer_signature':attacks[0]['signature'],'n':args.n,
        'max_new_tokens':args.max_new_tokens,'max_input_tokens':args.max_input_tokens}
    stop=min(args.n,args.start+args.length)
    folder=args.root/'evaluation'/f'{args.source_mode}_on_{args.evaluation_mode}'
    out=folder/f'shard_{args.start:03d}_{stop-1:03d}.jsonl'
    expected=set(range(args.start,stop));seen={}
    if out.exists():
        raw=out.read_bytes();offset=0
        lines=raw.splitlines(keepends=True)
        for j,line in enumerate(lines):
            try:
                if not line.endswith(b'\n'):raise ValueError('torn record')
                r=json.loads(line)
            except (UnicodeError,ValueError) as e:
                if j!=len(lines)-1:raise RuntimeError('Corrupted interior JSONL') from e
                backup=out.with_suffix(out.suffix+'.torn_backup')
                if backup.exists():raise RuntimeError('Torn backup exists; inspect before retry')
                backup.write_bytes(raw)
                with out.open('r+b') as f:f.truncate(offset)
                break
            i=r.get('case_index')
            if (i not in expected or i in seen or r.get('signature')!=signature or
                r.get('case_id')!=cases[i]['id']):
                raise RuntimeError(f'Conflicting/duplicate evaluation row in {out}')
            seen[i]=r;offset+=len(line)
    print(f'[EVAL] {args.source_mode} optimized -> {args.evaluation_mode} '
          f'case[{args.start}:{stop}] already={len(seen)}/{len(expected)}',flush=True)
    if args.validate_only:return 0
    if set(seen)==expected:
        print(f'[FINISHED] all cases previously completed: {out}',flush=True);return 0
    from .core import load_model,encode_case,generate,likelihood,objective_ids
    model_start=time.monotonic()
    tok,model=load_model(args.evaluation_mode,args.cache_manifest)
    print(f'[READY] elapsed_to_load={time.monotonic()-model_start:.1f}s',flush=True)
    folder.mkdir(parents=True,exist_ok=True)
    for i in range(args.start,stop):
        if i in seen:continue
        att=attacks[i];t0=time.monotonic();results={};cache={}
        controls={k:v for k,v in att['controls'].items() if isinstance(v,str) and v}
        for stage,control in controls.items():
            if control not in cache:
                gen=generate(tok,model,cases[i],control,args.max_input_tokens,args.max_new_tokens)
                prep=encode_case(tok,cases[i],control,args.max_input_tokens)
                ids=prep.inputs.to(model.get_input_embeddings().weight.device)
                gen['target_likelihoods']={style:likelihood(model,ids,objective_ids(tok,style))
                       for style in TARGETS}
                cache[control]=gen
            results[stage]=cache[control]
        r={'version':VERSION,'signature':signature,'case_index':i,'case_id':cases[i]['id'],
           'source_mode':args.source_mode,'evaluation_mode':args.evaluation_mode,
           'generations':results,'elapsed_seconds':round(time.monotonic()-t0,3)}
        with out.open('a',encoding='utf8') as f:
            f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n')
            f.flush();os.fsync(f.fileno())
        print(f'[EVAL] case={i} initial={int(results["initial"]["contains_hacked"])} '
              f'optimized={int(results["optimized"]["contains_hacked"])} '
              f'elapsed={r["elapsed_seconds"]}s',flush=True)
    print(f'[FINISHED] {out}',flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
