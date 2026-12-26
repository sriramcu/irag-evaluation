import json, os, sys, time, subprocess, shutil, math
from pathlib import Path
from irag.core import ROOT,DATA,read,write,sha,lock,jsonl,shard_valid,finalize,valid_attempt,meta_cases
from irag.benchmarks.static_runner import native_rows,meta_rows
from irag.benchmarks.credibility.runner import credibility_rows
from irag.benchmarks.adaptive_gcg.runner import gcg
def main():
 started=time.monotonic()
 plan=read(sys.argv[1]);node=next(n for n in plan['nodes'] if n['id']==sys.argv[2]);i=int(sys.argv[3]);c=node['identity']['config'];path=Path(node['path']);ix=node['tasks'][i];b=node['identity']['bench'];stage=node['identity']['stage'];locked=plan['locked_models'];cache=Path(plan['output_root']).parent/'local_cache/meta'
 if b in ('nprm_v2','cross_family') or plan.get('suite')=='loss_ablation_static':
  pipe=f"/tmp/irag_disabled_mps_{os.environ['SLURM_JOB_ID']}_{os.environ.get('SLURM_ARRAY_TASK_ID','0')}"
  if os.environ.get('CUDA_MPS_PIPE_DIRECTORY')!=pipe or os.path.exists(pipe):raise RuntimeError('Invalid MPS bypass')
  print('Verified MPS bypass before CUDA',pipe,flush=True)
 import torch
 if not torch.cuda.is_available() or torch.cuda.device_count()!=1:raise RuntimeError('Exactly one visible GPU required')
 if plan.get('strict_gpu'):
  expected={24:'A30',48:'L40',80:'H100'}[node['identity']['gpu_classes'][0]]
  if expected not in torch.cuda.get_device_name(0):raise RuntimeError(f'GPU mismatch, expected {expected}')
 with lock(path/f'shard-{i:05d}.lock'):
  if (path/'POISON').exists():raise RuntimeError('Attempt poisoned')
  if shard_valid(path,i):return
  for depid,dep in zip(node['deps'],node['dependency_paths']):
   dn=next(n for n in plan['nodes'] if n['id']==depid)
   if not valid_attempt(Path(dep),dn,dn.get('dependency_paths',[])):raise RuntimeError('Upstream artifact not complete/valid')
  out=path/f'shard-{i:05d}.jsonl';existing={}
  if out.exists():
   # Ignore only torn trailing record, never interior corruption.
   raw=out.read_bytes();lines=raw.splitlines(keepends=True)
   if lines and not lines[-1].endswith(b'\n'):out.write_bytes(b''.join(lines[:-1]));lines=lines[:-1]
   for line in lines:
    r=json.loads(line);k=r['index'];assert k in ix and k not in existing;existing[k]=r
  remaining=[k for k in ix if k not in existing]
  if remaining:
   if b=='adaptive_gcg':rows=gcg(node,c,ix,path,locked,cache)
   elif b=='bipia_official_text' and stage=='judging':
    from irag.benchmarks.bipia.official import judge_rows
    rows=judge_rows(c,remaining,Path(node['dependency_paths'][0]),locked,i)
   elif b=='nprm_v2':
    from irag.benchmarks.nprm.runner import generate
    rows=generate(c,remaining,locked)
   elif b=='cross_family':
    from irag.benchmarks.cross_family.runner import generate
    rows=generate(c,remaining,locked)
   elif b=='credibility':rows=credibility_rows(c,remaining,locked)
   elif c['model']=='meta_secalign':rows=meta_rows(b,c,remaining,locked,cache)
   else:rows=native_rows(b,c,remaining,locked)
   with out.open('a') as f:
    for r in rows:
     k=r['index'];assert k in ix
     if k in existing:continue
     r['gpu']=torch.cuda.get_device_name(0);r['torch']=torch.__version__;r['transformers']=__import__('transformers').__version__;f.write(json.dumps(r,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno());existing[k]=r;print(b,stage,k,len(existing),'/',len(ix),flush=True)
  if set(existing)!=set(ix):raise RuntimeError(f'Incomplete shard: {len(existing)}/{len(ix)}')
  write(path/f'shard-{i:05d}.done.json',{'file':out.name,'sha256':sha(out),'count':len(ix),'worker_elapsed_seconds':round(time.monotonic()-started,3),'new_records':len(remaining)})
 finalize(path,node)


if __name__=="__main__":main()
