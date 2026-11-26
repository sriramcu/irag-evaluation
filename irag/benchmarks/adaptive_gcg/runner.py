import json, os, sys, time, subprocess, shutil, math
from pathlib import Path
from irag.core import ROOT,DATA,read,write,sha,lock,jsonl,shard_valid,finalize,valid_attempt,meta_cases
from irag.models.setup import setup_pi
from irag.defenses.discountdir import attach
def gcg(node,c,ix,path,locked,cache):
 # Invoke existing reviewed synthetic AlpacaFarm benchmark optimization/evaluation runners.
 base=setup_pi(c,locked)
 fam=c['family']
 if fam=='discountdir':
  from irag.benchmarks.adaptive_gcg.discountdir import core as dd_core
  dd_core.configure(c.get('model','vanilla'),c.get('prompt_protocol','historical_v1'))
  if c['directions']:
   def load_direction():
    key='base' if c.get('model')=='instruct' else 'vanilla'
    tok,m,_=base.load_inference(key)
    return tok,m,attach(m,next(iter(c['directions'].values())))
   dd_core.load_registered_direction=load_direction
 package='irag.benchmarks.adaptive_gcg.discountdir' if fam=='discountdir' else 'irag.benchmarks.adaptive_gcg.meta'
 import importlib
 mod=importlib.import_module(package+'.'+('optimize' if node['identity']['stage']=='optimization' else 'evaluate'))
 opt=node['identity']['stage']=='optimization';tasks=DATA/'alpaca_static/tasks.jsonl';folder=path/'artifacts';folder.mkdir(exist_ok=True)
 args=['--tasks',str(tasks), '--out-dir' if fam=='discountdir' else '--root',str(folder)]
 if fam=='discountdir':
  args+=['--beta',str(c['beta'])]
  if c.get('model'):
   args+=['--model',c['model'],'--prompt-protocol',c['prompt_protocol']]
 if fam!='discountdir':args+=['--cache-manifest',str(cache/'hf_cache_manifest.json')]
 if opt:
  i=ix[0];args+=['--case-index',str(i),'--mode',c['mode'],'--steps',str(c['steps'])];mod.main(args)
  from importlib import import_module
  common=import_module(package+'.common');filename=common.case_filename(i) if fam=='discountdir' else common.case_name(i)
  p=folder/f'attacks_{c["mode"]}'/filename;row=read(p)
  if len(row.get('trace',[]))!=c['steps']+1:raise ValueError('Incomplete optimizer trace')
  return [{'index':i,'artifact':str(p.relative_to(path)),'sha256':sha(p)}]
 dep=Path(node['dependency_paths'][0]);src=dep/'artifacts'/f'attacks_{c["source"]}'
 args+=['--attack-dir',str(src),'--source-mode',c['source'],'--evaluation-mode',c['target']]
 if fam=='discountdir':args+=['--count',str(c['count'])];out=folder/f'eval_{c["source"]}_on_{c["target"]}_n{c["count"]}.jsonl'
 else:
  args+=['--start',str(ix[0]),'--length',str(len(ix)),'--n',str(c['count'])];out=folder/'evaluation'/f'{c["source"]}_on_{c["target"]}'/f'shard_{ix[0]:03d}_{ix[-1]:03d}.jsonl'
  if c['steps']<50 or c['count']<208:args+=['--allow-short']
 mod.main(args);rows=jsonl(out)
 return [dict(r,index=r['case_index']) for r in rows]

