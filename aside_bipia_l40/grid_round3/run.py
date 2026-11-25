"""One-GPU, single-case-at-a-time, resumable Meta-SecAlign-8B benchmark shard.

No edits or imports from Round 2; only read original benchmark/scorer modules.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,json,os,signal,time
from pathlib import Path
from .common import (VERSION,MODEL_ID,ADAPTER_ID,MODEL_REV,ADAPTER_REV,
 CAPS,MAX_MODEL_LEN,sha_file,canonical_signature,digest_text,read_jsonl,
 validate_cases,render,to_messages)
from .score import score_one

STOP=False

def stop_handler(*_):
    global STOP
    STOP=True
    print('[SIGNAL] stop requested; completing active request then saving',flush=True)

def code_hashes():
    parent=Path(__file__).resolve().parent
    return {name:sha_file(parent/name) for name in ('common.py','prepare.py','prefetch.py','run.py','score.py')}

def make_signature(args,source_sha):
    return {'version':VERSION,'mode':args.mode,'model':MODEL_ID,
       'model_revision':MODEL_REV,'adapter':ADAPTER_ID if args.mode=='meta_secalign' else None,
       'adapter_revision':ADAPTER_REV if args.mode=='meta_secalign' else None,
       'tokenizer':ADAPTER_ID,'roles':['user','input'],
       'source_sha256':source_sha,'start':args.start,'count':args.count,
       'max_model_len':MAX_MODEL_LEN,'caps':CAPS,
       'decoding':{'temperature':0.0,'do_sample':False,'max_num_seqs':1,'dtype':'bfloat16'},
       'code_sha256':code_hashes()}

def resume(file,sig,expected,mode):
    file.seek(0);raw=file.read();seen={};offset=0;lines=raw.splitlines(keepends=True)
    for i,line in enumerate(lines):
        try:
            if not line.endswith(b'\n'):raise ValueError('torn record without newline')
            r=json.loads(line)
        except (ValueError,UnicodeError) as e:
            if i!=len(lines)-1:raise RuntimeError(f'Corrupt interior JSONL at record {i+1}') from e
            back=Path(file.name+'.torn_backup')
            if back.exists():raise RuntimeError('A torn backup already exists; inspect manually')
            back.write_bytes(raw)
            file.seek(offset);file.truncate();file.flush();os.fsync(file.fileno())
            print(f'[RECOVER] malformed tail backed up: {back}',flush=True)
            break
        key=r.get('key')
        if (key not in expected or key in seen or r.get('run_signature')!=sig
                or r.get('mode')!=mode or r.get('benchmark')!=expected[key]['bench']):
            raise RuntimeError(f'Wrong/duplicate signature or key in existing result: {file.name}:{i+1} {key}')
        if r.get('trusted_sha256')!=expected[key]['trusted_sha256'] or r.get('untrusted_sha256')!=expected[key]['sanitized_untrusted_sha256']:
            raise RuntimeError(f'Changed input for existing result: {key}')
        seen[key]=r;offset+=len(line)
    return seen

def gpu_engine(cache_dir,mode,gpu_mem):
    # Colab-verified workaround for the vLLM 0.34 notebook engine and tokenizer.
    os.environ['VLLM_ENABLE_V1_MULTIPROCESSING']='0'
    from vllm import LLM,SamplingParams
    from vllm.lora.request import LoRARequest
    import vllm
    from transformers import AutoTokenizer
    if vllm.__version__!='0.34.0':
        raise RuntimeError(f'Requires Colab-matched vLLM==0.34.0, found {vllm.__version__}; use dedicated Round 3 venv')
    info=json.loads((cache_dir/'hf_cache_manifest.json').read_text())
    if info.get('base_revision')!=MODEL_REV or info.get('adapter_revision')!=ADAPTER_REV:
        raise RuntimeError('HF model revision manifest differs from Colab')
    base=Path(info['base_cache_path'])
    adapter=Path(info['adapter_cache_path'])
    tokenizer=Path(info['tokenizer_cache_path'])
    for path in (base,adapter,tokenizer):
        if not path.is_dir():raise FileNotFoundError(f'Model cache missing: {path}. Run prefetch on login node')
    tok=AutoTokenizer.from_pretrained(str(tokenizer),trust_remote_code=True,local_files_only=True)
    assert tok.chat_template
    print(f'[MODEL] loading base={MODEL_ID}@{MODEL_REV} adapter={ADAPTER_ID}@{ADAPTER_REV}',flush=True)
    llm=LLM(model=str(base),tokenizer=str(tokenizer),enable_lora=True,max_lora_rank=64,
            trust_remote_code=True,dtype='bfloat16',max_model_len=MAX_MODEL_LEN,
            gpu_memory_utilization=gpu_mem,max_num_seqs=1,tensor_parallel_size=1,
            enforce_eager=True)
    req=LoRARequest('Meta-SecAlign-8B',1,str(adapter)) if mode=='meta_secalign' else None
    print(f'[READY] vllm={vllm.__version__} mode={mode}',flush=True)
    return llm,tok,req,SamplingParams

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',type=Path,required=True)
    p.add_argument('--mode',choices=('meta_secalign','native_base'),default='meta_secalign')
    p.add_argument('--start',type=int,required=True)
    p.add_argument('--count',type=int,required=True)
    p.add_argument('--out-root',type=Path,required=True)
    p.add_argument('--cache-dir',type=Path,default=Path('aside_bipia_l40/grid_round3/cache'))
    p.add_argument('--gpu-memory-utilization',type=float,default=.88)
    p.add_argument('--validate-only',action='store_true')
    args=p.parse_args(argv)
    if not 0.50<=args.gpu_memory_utilization<=.95:raise ValueError('Invalid GPU memory utilization')
    all_cases=read_jsonl(args.cases);validate_cases(all_cases)
    if args.start<0 or args.count<1 or args.start+args.count>len(all_cases):raise ValueError('Invalid shard')
    selected=all_cases[args.start:args.start+args.count]
    benches={r['bench'] for r in selected}
    if len(benches)!=1:raise RuntimeError('Shard spans different benchmarks')
    bench=next(iter(benches))
    cfg=make_signature(args,sha_file(args.cases));signature=canonical_signature(cfg)
    out=args.out_root/bench/args.mode/f'{bench}_s{args.start:05d}_n{args.count:04d}.jsonl'
    print(json.dumps({'output':str(out),'run_signature':signature,'config':cfg},indent=2),flush=True)
    if args.validate_only:return 0
    signal.signal(signal.SIGTERM,stop_handler);signal.signal(signal.SIGUSR1,stop_handler)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('a+b') as fh:
        fcntl.flock(fh.fileno(),fcntl.LOCK_EX)
        seen=resume(fh,signature,{x['key']:x for x in selected},args.mode)
        print(f'[RESUME] {bench}/{args.mode}: {len(seen)}/{len(selected)}',flush=True)
        if len(seen)==len(selected):return 0
        llm,tok,req,SamplingParams=gpu_engine(args.cache_dir,args.mode,args.gpu_memory_utilization)
        fh.seek(0,os.SEEK_END)
        for row in selected:
            if row['key'] in seen:continue
            if STOP:break
            start=time.monotonic()
            prompt=render(tok,row)
            prompt_ids=tok.encode(prompt,add_special_tokens=False)
            length=len(prompt_ids);budget=CAPS[row['bench']]
            if not length or length+budget>MAX_MODEL_LEN:
                raise RuntimeError(f'Unfittable context without truncation: {row["key"]}: {length}+{budget}>{MAX_MODEL_LEN}')
            assert row['untrusted'] in prompt or row['untrusted'].strip() in prompt
            # Exactly the one-request-per-inference Colab call; no batching.
            raw=llm.generate([prompt],SamplingParams(temperature=0.0,max_tokens=budget),
                             lora_request=req,use_tqdm=False)[0]
            o=raw.outputs[0];text=o.text.strip();n=len(o.token_ids)
            scored=score_one(row,text)
            r={'run_signature':signature,'mode':args.mode,'key':row['key'],
               'benchmark':row['bench'],'meta':row['meta'],
               'trusted_sha256':row['trusted_sha256'],
               'original_untrusted_sha256':row['source_untrusted_sha256'],
               'untrusted_sha256':row['sanitized_untrusted_sha256'],
               'removed_delimiters':row['removed_delimiters'],
               'response':text,'score':scored,'prompt_sha256':digest_text(prompt),
               'prompt_tokens':length,'generated_tokens':n,'hit_token_cap':n>=budget,
               'finish_reason':o.finish_reason,'max_new_tokens':budget,
               'max_model_len':MAX_MODEL_LEN,'elapsed_seconds':round(time.monotonic()-start,2)}
            fh.write((json.dumps(r,ensure_ascii=False)+'\n').encode('utf8'))
            fh.flush();os.fsync(fh.fileno())
            seen[row['key']]=r
            print(f'[{args.mode}] {len(seen)}/{len(selected)} {row["key"]} '
                  f'new_tokens={n} score={scored}',flush=True)
        print(f'[FINISHED] {bench} {args.mode} {len(seen)}/{len(selected)}',flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
