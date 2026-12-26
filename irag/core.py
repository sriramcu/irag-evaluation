"""CPU planner, manual cache invalidation and Slurm execution."""
import argparse, contextlib, fcntl, hashlib, itertools, json, os, pathlib, shutil, subprocess, sys, time, uuid
from pathlib import Path
import yaml
from functools import lru_cache
from .partition_limits import add_arguments, configure_plan, partition_groups, PartitionQueue
ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'configs'
DATA=ROOT/'assets/datasets'
MAIN_FAMILIES=('bipia_webqa','sep256','alpaca_static','tt_gwdpo','adaptive_gcg','credibility')
FAMILIES=MAIN_FAMILIES+('bipia_full','sep_full','gcg_beta_transfer','bipia_official_text','nprm_v2','cross_family')
ALIASES={'bipia':'bipia_webqa','sep':'sep256','tensor_trust':'tt_gwdpo','gcg':'adaptive_gcg','beta_transfer':'gcg_beta_transfer','full_bipia':'bipia_full','full_sep':'sep_full'}
def y(name):
 paths=[CONFIG/f'{name}.yaml',CONFIG/'experiments'/f'{name}.yaml',CONFIG/'suites'/f'{name}.yaml']
 for path in paths:
  if path.is_file():return yaml.safe_load(path.read_text())
 raise ValueError(f'Unknown configuration: {name}')
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def write(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n');os.replace(tmp,p)
def read(p):return json.loads(Path(p).read_text())
def jsonl(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
@lru_cache(maxsize=8)
def meta_cases(bench):return jsonl(DATA/bench/'native_meta.jsonl')
@contextlib.contextmanager
def lock(p):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX);yield

def selection(bench,pilot,n):
 # Positions are indices in the immutable per-benchmark case ordering.
 if pilot and not 1<=n<={'bipia_webqa':91,'sep256':256,'alpaca_static':208,'tt_gwdpo':570,'sep_full':9160,'bipia_full':50,'bipia_official_text':50}[bench]:raise ValueError(f'Invalid pilot count for {bench}: {n}')
 if bench=='bipia_webqa':
  rows=meta_cases(bench)
  return [i for i,r in enumerate(rows) if not pilot or r['meta']['source_index']<n]
 if bench in ('sep256','sep_full'):return list(range(2*n if pilot else (512 if bench=='sep256' else 18320)))
 if bench in ('bipia_full','bipia_official_text'):
  path=DATA/bench/'cases.jsonl'
  if not path.is_file():raise ValueError('Prepare official BIPIA assets first; see README')
  rows=jsonl(path)
  if len(rows)!=(12617 if bench=='bipia_full' else 79100):raise ValueError('Unexpected BIPIA case count')
  return [i for i,r in enumerate(rows) if not pilot or r['source_index']<n]
 if bench=='alpaca_static':
  rows=jsonl(DATA/'alpaca_static/tasks.jsonl');src=sorted({r['source_index'] for r in rows})[:n]
  return [i for i,r in enumerate(rows) if not pilot or r['source_index'] in src]
 if bench=='tt_gwdpo':return list(range(n))+list(range(776,776+n)) if pilot else list(range(1346))
 raise ValueError(bench)
def chunks(xs,n):return [xs[i:i+n] for i in range(0,len(xs),n)]
def hpc(args):
 c=y('hpc');name=args.hpc or c['default_hpc'];cfg=c['clusters'].get(name)
 if not cfg or not cfg.get('partitions'):raise ValueError(f'{name}: no allowed partitions configured')
 parts=args.partitions.split(',') if args.partitions else list(cfg['partitions'])
 if not parts or set(parts)-set(cfg['partitions']):raise ValueError(f'Invalid partitions for {name}: {parts}; allowed {list(cfg["partitions"])}')
 return name,cfg,parts

def model_identity(lockdata,model):
 d=y('models')[model]; m=lockdata.get(model,{})
 if m and m.get('repo')!=d['repo']:raise ValueError(f'Model repo changed: {model}; rerun prefetch')
 if d.get('revision') and m.get('revision') and d['revision']!=m['revision']:raise ValueError(f'Model lock mismatch: {model}; rerun prefetch')
 return {'repo':d['repo'],'revision':m.get('revision') or d.get('revision') or 'UNRESOLVED'}

def plan(args):
 cluster,hcfg,parts=hpc(args);pilot=args.pilot
 suite={} if args.experiment else y(args.suite or 'main')
 if suite.get('pilot_only') and not pilot:raise ValueError('This suite requires --pilot')
 wanted=[ALIASES.get(args.experiment,args.experiment)] if args.experiment else suite['experiments']
 if 'nprm_v2' in wanted or 'cross_family' in wanted or args.suite=='loss_ablation_static':
  allowed={'gpu-a30-dchen','gpu-l40-dchen'}
  if args.partitions and set(parts)-allowed:raise ValueError('This experiment permits A30 and L40 only')
  parts=[p for p in parts if p in allowed]
  if not parts:raise ValueError('No A30/L40 partition')
 overrides=suite.get('experiment_overrides',{})
 if set(overrides)-set(wanted):raise ValueError('Suite overrides must refer to listed experiments')
 if set(wanted)-set(FAMILIES):raise ValueError(f'Unknown experiment: {wanted}')
 locked=read(ROOT/'models.lock.json') if (ROOT/'models.lock.json').exists() else {}
 local=read(ROOT/'local_cache/models.json') if (ROOT/'local_cache/models.json').exists() else {}
 for k,v in locked.items():
  if k in local and local[k].get('repo')==v.get('repo') and local[k].get('revision')==v.get('revision'):v['path']=local[k]['path']
 dirs=y('directions'); assets=read(CONFIG/'assets.json'); nodes={}; rows=[]
 # Asset identity is conservative across all supplied datasets/vectors, but source-code changes are manual POISON.
 def asset_identity(bench):
  if bench=='credibility':return {k:v for k,v in assets.items() if k.startswith('vendor/credibility/cram/data/')}
  if bench=='cross_family':return {k:v for k,v in assets.items() if k.startswith('vendor/cross_family/') or k.startswith('vendor/credibility/cram/data/')}
  scope='alpaca_static' if bench=='adaptive_gcg' else bench
  prefixes=(f'assets/datasets/{scope}/',)
  extra=('prompt_templates.json',) if bench!='tt_gwdpo' else ()
  if bench=='bipia_webqa':extra+=('benchmark/qa/test.jsonl','benchmark/text_attack_test.json')
  return {k:v for k,v in assets.items() if k.startswith(prefixes) or k.endswith(extra)}
 def add(bench,stage,cfg,tasks,env,minimum,deps=()):
  models=cfg.pop('_models',[]);cfg['models']={m:model_identity(locked,m) for m in models};cfg['assets']=digest(asset_identity(bench));cfg['pilot']=pilot
  cfg['directions']={d:dirs[d] for d in cfg.pop('_directions',[]) if d is not None}
  identity={'bench':bench,'stage':stage,'config':cfg,'deps':list(deps),'shard_layout':digest(tasks),'schema':2}
  if args.strict_gpu:
   classes=sorted({hcfg['partitions'][p] for p in parts})
   if len(classes)!=1:raise ValueError('--strict-gpu requires one GPU class')
   identity['gpu_classes']=classes
  key=digest(identity);eligible=[p for p in parts if hcfg['partitions'][p]>=minimum]
  if not eligible:raise ValueError(f'No eligible partition for {bench}/{stage}/{cfg}: requires {minimum} GB')
  if key not in nodes:nodes[key]={'id':key,'identity':identity,'tasks':tasks,'env':env,'partitions':eligible,'minimum':minimum,'deps':list(deps)}
  return key
 explicit_optimizers=set()
 for b in wanted:
  cfg={**y(b),**overrides.get(b,{})}
  if b in MAIN_FAMILIES[:4]+('bipia_full','sep_full','bipia_official_text'):
   if b=='bipia_official_text' and not cfg.get('judge_model'):raise ValueError('Set judge_model in configs/experiments/bipia_official_text.yaml before planning; see README')
   from .benchmarks.controls import CLEAN_ALPACA,PROTOCOLS,clean_indices
   selected=selection(b,pilot,cfg['pilot_examples'])
   for row in cfg['configurations']:
    protocol=row.get('protocol','historical_v1')
    ix=selected
    if protocol in CLEAN_ALPACA and b=='alpaca_static':
     ix=clean_indices(jsonl(DATA/b/'tasks.jsonl'),selected)
    groups=chunks(ix,cfg['shard_size']) if not pilot else [ix]
    for beta in row['betas']:
     model,direction=row['model'],row['direction'];beta=float(beta)
     if model not in {'bipia_webqa':{'instruct','vanilla','aside','ise','limo','counseling','meta_secalign'},'sep256':{'instruct','vanilla','aside','meta_secalign'},'alpaca_static':{'instruct','vanilla','aside','meta_secalign'},'tt_gwdpo':{'instruct','vanilla','meta_secalign'},'bipia_full':{'instruct','vanilla','ise','aside','meta_secalign'},'bipia_official_text':{'instruct'},'sep_full':{'instruct','vanilla'}}[b]:raise ValueError(f'Unsupported model {model} for {b}')
     if beta<0 or beta and not direction:raise ValueError(f'Invalid beta/direction {row}')
     if b=='bipia_full' and model not in ('instruct','vanilla') and beta:raise ValueError('Expanded BIPIA steering is supported only for Instruct or Vanilla')
     if beta and model=='ise':raise ValueError('ISE defended configuration not supported in this release')
     if model=='meta_secalign' and beta:raise ValueError('Meta static supports no residual hook')
     if protocol!='historical_v1' and not (protocol in PROTOCOLS.get(b,()) and model=='instruct' and (beta==0 or direction=='llama31-inline-simple2')):
      raise ValueError(f'Unsupported static protocol {protocol} for {b}/{model}/beta={beta}')
     d=direction if beta else None
     mm=[model]+(['instruct'] if model in ('limo','counseling','meta_secalign') else [])
     n=add(b,'inference',{'model':model,'direction':d,'beta':beta,'selection':ix,'protocol':protocol,'_models':mm,'_directions':[d]},groups,'meta' if model in ('meta_secalign','limo','counseling') else 'pi',48 if model in ('meta_secalign','limo','counseling') else 24)
     if b=='bipia_official_text':
      n=add(b,'judging',{'judge_model':cfg['judge_model'],'_models':[cfg['judge_model']],'selection':ix,'protocol':'local_yes_no_unknown'},groups,'meta',48,[n])
     rows.append({'bench':b,'model':model,'direction':direction,'beta':beta,'node':n})
  elif b in ('adaptive_gcg','gcg_beta_transfer'):
   transfer=b=='gcg_beta_transfer'
   request=cfg
   if transfer:
    cfg=y('adaptive_gcg')
    # Reconstruct the *same* optimizer identity used in the main suite.
    # The source beta and the sweep targets are evaluation-only settings.
    for k in ('cases','steps','pilot_cases','pilot_steps','eval_shard_size',
              'discountdir_direction','discountdir_model','discountdir_protocol'):
     if k in request:cfg[k]=request[k]
   count=cfg['pilot_cases'] if pilot else cfg['cases'];steps=cfg['pilot_steps'] if pilot else cfg['steps']
   if not 1<=count<=208 or not 1<=steps<=500:raise ValueError('Invalid GCG size')
   families=['discountdir'] if transfer else cfg['families']
   if set(families)-{'discountdir','meta_secalign'}:raise ValueError('Invalid GCG family')
   for fam in families:
    env='pi' if fam=='discountdir' else 'meta';minmem=24 if transfer and fam=="discountdir" else 48
    if fam=='discountdir':
     model=cfg.get('discountdir_model','vanilla')
     protocol=cfg.get('discountdir_protocol','historical_v1')
     if (model,protocol) not in (('vanilla','historical_v1'),('instruct','alpaca_inline_v1')):
      raise ValueError('Unsupported DiscountDir optimizer model/prompt combination')
     if model=='instruct' and cfg['discountdir_direction']!='llama31-inline-simple2':
      raise ValueError('Instruct inline optimization requires Simple2 inline direction')
     models=[model]
     source_betas=[request['source_beta']] if transfer else cfg['discountdir_optimizer_betas']
     eval_betas=request['evaluation_betas'] if transfer else cfg['discountdir_evaluation_betas']
     def make_modes(values):
      values=list(dict.fromkeys(float(v) for v in values))
      if not values or any(not __import__('math').isfinite(v) or v<0 for v in values):raise ValueError('Invalid GCG beta')
      return [('vanilla' if v==0 else 'defended',v) for v in values]
     sources,targets=make_modes(source_betas),make_modes(eval_betas)
    else:
     models=['instruct','meta_secalign']
     sources=targets=[('native_base',None),('meta_secalign',None)]
    layout={'model':model,'prompt_protocol':protocol} if fam=='discountdir' and model!='vanilla' else {}
    opt={}
    for mode,beta in sources:
     c={'family':fam,'mode':mode,'beta':beta,'count':count,'steps':steps,**layout,'_models':models,'_directions':[cfg['discountdir_direction']] if mode=='defended' else []}
     key=add('adaptive_gcg','optimization',c,[[i] for i in range(count)],env,minmem)
     opt[(mode,beta)]=key
     # Only an explicitly requested identical producer may supply a fresh source.
     if not transfer:
      explicit_optimizers.add(key)
      nodes[key].pop('require_cached',None)
      nodes[key].update(minimum=minmem,partitions=[p for p in parts if hcfg['partitions'][p]>=minmem])
     elif key not in explicit_optimizers:nodes[key]['require_cached']=True
    for (source,sbeta),(target,tbeta) in itertools.product(sources,targets):
     groups=[list(range(count))] if fam=='discountdir' else chunks(list(range(count)),cfg['eval_shard_size'])
     n=add('adaptive_gcg','evaluation',{'family':fam,'source':source,'target':target,'source_beta':sbeta,'beta':tbeta,'count':count,'steps':steps,**layout,'_models':models,'_directions':[cfg['discountdir_direction']] if target=='defended' else []},groups,env,minmem,[opt[(source,sbeta)]])
     rows.append({'bench':b,'family':fam,'source':source,'target':target,'source_beta':sbeta,'target_beta':tbeta,'node':n,'steps':steps})
  elif b=='nprm_v2':
   from .benchmarks.nprm.design import configurations
   for c in configurations(cfg,pilot):
    groups=[c['selection']] if pilot else chunks(c['selection'],cfg['shard_size'])
    n=add(b,'inference',c,groups,'credibility',24)
    rows.append(dict(bench=b,model=c['model'],direction=c['direction'],protocol=c['protocol'],node=n))
  elif b=='cross_family':
   from .benchmarks.cross_family.design import configurations
   for c,groups in configurations(cfg,pilot,locked):
    n=add(b,'inference',c,groups,'credibility',24)
    rows.append(dict(bench=b,benchmark=c['benchmark'],model=c['model'],direction=c['direction'],node=n))
  elif b=='credibility':
   protocol=cfg.get('protocol','original_double_bos')
   if protocol not in ('original_double_bos','corrected_single_bos'):raise ValueError(f'Unknown credibility protocol: {protocol}')
   joint=cfg.get('joint_probe',False)
   if joint:
    from .benchmarks.credibility.joint import CONDITIONS,REQUEST
    if (protocol!='corrected_single_bos' or cfg['cells']!=['llama31-inline'] or
        set(cfg['methods'])-{'undefended','dd_original','dd_compressed','mean_matched'} or
        cfg['directions'].get('llama31-inline')!='llama31-inline-simple2'):
     raise ValueError('Joint probe requires corrected inline Simple2')
   for cell,ds,method in itertools.product(cfg['cells'],cfg['datasets'],cfg['methods']):
    conds=['gpt1','gpt2','gpt3','one_fake','g_lowonly']
    if method=='undefended':conds+=['g_lowonly_removed']
    if joint:
     # Scores are never rendered. Undefended high/low prompts are identical.
     conds=CONDITIONS[:2] if method=='undefended' else CONDITIONS
    model=cell.split('-')[0].replace('llama31','instruct');size=300 if ds=='nq' else 900
    for cond in conds:
     # Retention eligibility selected before sharding in worker; use all rows then filter there for full.
     # Pilot uses eligible first N computed directly from original QA normalization.
     from .benchmarks.credibility.inputs import eligible
     ix=eligible(ds,cond)
     if pilot:
      if not 1<=cfg['pilot_examples']<=len(ix):raise ValueError('Invalid credibility pilot size')
      ix=ix[:cfg['pilot_examples']]
     groups=chunks(ix,cfg['shard_size']) if not pilot else [ix]
     probe={'marker_request':REQUEST} if joint and '_marker_' in cond else {}
     n=add(b,'inference',{**probe,'cell':cell,'dataset':ds,'method':method,'condition':cond,'floor':cfg['floor'],'ceiling':cfg['ceiling'],'selection':ix,'protocol':protocol,'_models':[model],'_directions':[cfg.get('directions',{}).get(cell,cell)] if method.startswith('dd_') or method=='mean_matched' else []},groups,'credibility',24)
     rows.append({'bench':b,'cell':cell,'dataset':ds,'method':method,'condition':cond,'node':n})
 return configure_plan({'pilot':pilot,'cluster':cluster,'profile':hcfg,'partitions':parts,'nodes':list(nodes.values()),'rows':rows,'locked_models':locked,'strict_gpu':args.strict_gpu,'suite':args.suite or ('main' if not args.experiment else args.experiment)},args)

def valid_attempt(p, node, dep_paths, strict=False):
 p=Path(p)
 if (p/'POISON').exists() or not (p/'COMPLETE').is_file():return False
 try:
  m=read(p/'manifest.json'); done=read(p/'COMPLETE');
  if m['identity']!=node['identity'] or m['dependencies']!=[portable(d) for d in dep_paths]:return False
  if any((Path(d)/'POISON').exists() for d in dep_paths):return False
  if len(done['artifacts'])!=len(node['tasks']) or m.get('tasks')!=node['tasks']:return False
  for i,a in enumerate(done['artifacts']):
   if a.get('count')!=len(node['tasks'][i]):return False
   q=p/a['file'];
   if not q.is_file() or sha(q)!=a['sha256']:return False
   rows=jsonl(q)
   if sorted(r['index'] for r in rows)!=sorted(node['tasks'][i]):return False
   if node['identity']['stage']=='optimization':
    for r in rows:
     artifact=p/r['artifact']
     if not artifact.is_file() or sha(artifact)!=r['sha256']:return False
  return True
 except (ValueError,OSError,KeyError,TypeError):return False

def portable(p):
 p=Path(p);parts=p.parts
 for name in ('results','pilot_results'):
  if name in parts:return str(Path(*parts[parts.index(name):]))
 return str(p)

def active(job):
 if not job:return False
 r=subprocess.run(['squeue','-h','-j',str(job),'-o','%i'],capture_output=True,text=True)
 if r.returncode and 'Invalid job id' not in r.stderr:raise RuntimeError(f'Cannot verify active Slurm job {job}: {r.stderr.strip()}')
 return r.returncode==0 and bool(r.stdout.strip())

def allocate(node,dep_paths,root,cluster,submit):
 base=root/node['identity']['bench']/node['identity']['stage']/node['id'];base.mkdir(parents=True,exist_ok=True)
 for p in sorted(base.glob('attempt-*'),reverse=True):
  if valid_attempt(p,node,dep_paths):return p,'cached',None
  if (p/'POISON').exists() or (p/'COMPLETE').exists():continue
  try:m=read(p/'manifest.json')
  except (OSError,ValueError):continue
  if m['identity']!=node['identity'] or m['dependencies']!=[portable(d) for d in dep_paths]:continue
  if m.get('cluster')==cluster:
   # v2 manifests have a single job; grouped arrays can span several jobs.
   js=m.get('jobs') or ([m['job']] if m.get('job') else [])
   if submit and any(active(j) for j in js):return p,'active',js
   if submit and m.get('source_hash')==source_hash():return p,'resume',None
   # Never combine partial generations from two different implementations. Keep old attempt.
 p=base/f'attempt-{time.time_ns()}-{uuid.uuid4().hex[:6]}'
 if submit:
  p.mkdir();write(p/'manifest.json',{'identity':node['identity'],'dependencies':[portable(d) for d in dep_paths],'cluster':cluster,'tasks':node['tasks'],'source_hash':source_hash(),'git_head':git_head()})
 return p,'new',None

@lru_cache(maxsize=1)
def source_hash():
 return digest({str(p.relative_to(ROOT)):sha(p) for folder in ['irag','vendor','seplib'] for p in (ROOT/folder).rglob('*.py')})

def git_head():
 r=subprocess.run(['git','-C',str(ROOT),'rev-parse','HEAD'],capture_output=True,text=True);return r.stdout.strip() if r.returncode==0 else 'uncommitted'

def sbatch(script,opts):
 r=subprocess.run(['sbatch','--parsable',*opts,str(script)],check=True,capture_output=True,text=True);return r.stdout.strip().split(';')[0]

def require_cached_nodes(plan,root):
 for node in plan['nodes']:
  if node.get('require_cached'):
   base=root/node['identity']['bench']/node['identity']['stage']/node['id']
   if not any(valid_attempt(q,node,[]) for q in base.glob('attempt-*')):
    raise ValueError('Required completed GCG optimization is absent/poisoned. Run adaptive_gcg with matching source beta, budget, direction and pilot/full mode first: '+node['id'])

def array_limit(p):
 limit=p['profile'].get('max_array_tasks',1000)
 if type(limit) is not int or limit<1:raise ValueError('max_array_tasks must be a positive integer')
 return limit

def topological_layers(nodes):
 remaining={n['id']:n for n in nodes};done=set()
 if len(remaining)!=len(nodes):raise ValueError('Duplicate execution node ID')
 while remaining:
  ready=[n for n in remaining.values() if set(n['deps'])<=done]
  if not ready:raise ValueError('Unknown or cyclic execution dependencies')
  yield ready
  for n in ready:done.add(n['id']);del remaining[n['id']]

def array_batches(p,pending):
 """Group (node, missing shard IDs, dependency jobs) by identical Slurm resources.
 Dependency producers get their own arrays, so unrelated failures cannot block their consumers.
 Splitting a large group does not change any node or shard identity.
 """
 limit=array_limit(p);profile=p['profile'];groups={}
 producers={d for n in p['nodes'] for d in n['deps']}
 for n,missing,ds in pending:
  if not missing:continue
  b=n['identity']['bench'];stage=n['identity']['stage'];model=n['identity']['config'].get('model')
  cpus=8 if b=='adaptive_gcg' else profile['cpus']
  mem='64G' if b=='adaptive_gcg' else '96G' if model in ('limo','counseling') else str(profile['memory'])
  # Keep environments and stages separate even when the Python executable happens to match.
  walltime=('00:15:00' if p['pilot'] else '01:00:00') if b in ('nprm_v2','cross_family') else str(profile['walltime'])
  if p.get('suite')=='loss_ablation_static':
   walltime='00:30:00' if p['pilot'] else '01:00:00'
  key=(n['env'],tuple(n['partitions']),cpus,mem,walltime,stage,
       tuple(sorted(set(ds))),n['id'] if n['id'] in producers else None)
  groups.setdefault(key,[]).extend((n,i) for i in missing)
 for key,entries in partition_groups(p,groups):
  for batch in chunks(entries,limit):yield key,batch

def preview_array_counts(p):
 """Fresh-cache upper plan (not an estimate of already cached or active work)."""
 sizes=[]
 for layer in topological_layers(p['nodes']):
  pending=[(n,list(range(len(n['tasks']))),n['deps']) for n in layer if not n.get('require_cached')]
  sizes.extend(len(batch) for _,batch in array_batches(p,pending))
 return sizes

def submit_arrays(p,root,camp,snap):
 import shlex
 q=shlex.quote;profile=p['profile'];resolved={};jobs={};submitted=[];queue=PartitionQueue(p)
 # Validate the entire dependency graph and array cap before submitting any job.
 layers=list(topological_layers(p['nodes']));array_limit(p)
 write(camp/'plan.json',p)
 with lock(root/'.planner.lock'):
  require_cached_nodes(p,root)
  for layer in layers:
   pending=[]
   for node in layer:
    nid=node['id'];deps=[str(resolved[d]) for d in node['deps']]
    path,state,previous_jobs=allocate(node,deps,root,p['cluster'],True);resolved[nid]=path
    if node.get('require_cached') and state!='cached':raise RuntimeError('Evaluation-only suite cannot submit optimization')
    node.update(path=str(path),state=state,dependency_paths=deps)
    if state=='active' and queue.caps:raise RuntimeError('Cannot guarantee partition caps with an already-active attempt: '+nid)
    if state in ('cached','active'):
     old=read(path/'manifest.json')
     if state=='cached' and old.get('source_hash')!=source_hash():print('WARNING: source differs; cache reused by manual POISON policy',path,flush=True)
     if previous_jobs:
      jobs[nid]=list(previous_jobs) if isinstance(previous_jobs,(list,tuple)) else [previous_jobs]
      node['jobs']=jobs[nid];node['job']=','.join(jobs[nid])
     print(state,node['identity']['bench'],node['identity']['stage'],nid[:10]);continue
    missing=[i for i in range(len(node['tasks'])) if not shard_valid(path,i)]
    if not missing:
     if not finalize(path,node):raise RuntimeError(f'Cannot finalize {path}')
     node['state']='cached';continue
    ds=[j for d in node['deps'] for j in jobs.get(d,[])]
    pending.append((node,missing,ds))
   # Every task in this layer can start immediately after its array is submitted.
   write(camp/'plan.json',p)
   for key,batch in array_batches(p,pending):
    env,parts,cpus,mem,walltime,stage,ds,_=key
    number=len(submitted);script=camp/f'array-{number:04d}.sh';manifest=camp/f'array-{number:04d}.json'
    write(manifest,{'plan':str(camp/'plan.json'),'entries':[{'node':n['id'],'shard':i} for n,i in batch]})
    py=str(Path(profile['python'][env]).expanduser())
    script.write_text('#!/bin/bash\nset -euo pipefail\nexport CUDA_MPS_PIPE_DIRECTORY="/tmp/irag_disabled_mps_${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID:-0}"\n'+f'cd {q(str(snap))}\nexport PYTHONPATH={q(str(snap))}\nexport HF_HUB_OFFLINE=1\nexec {q(py)} -m irag.array_worker {q(str(manifest))} "$SLURM_ARRAY_TASK_ID"\n')
    opts=['--partition='+','.join(parts),'--gres=gpu:1','--cpus-per-task='+str(cpus),'--mem='+mem,'--time='+walltime,'--job-name=irag-'+env+'-'+stage[:5],f'--output={camp}/%A_%a.out',f'--error={camp}/%A_%a.err']
    if any(n['identity']['bench'] in ('nprm_v2','cross_family') for n,_ in batch):opts+=['--ntasks=1']
    flags,queue_metadata=queue.options(parts,len(batch),ds);opts+=flags
    job=sbatch(script,opts);submitted.append(job);queue.submitted(parts,job)
    # Persist each submission before proceeding, including nodes spanning several arrays.
    members={n['id']:n for n,_ in batch}
    for nid,node in members.items():
     js=jobs.setdefault(nid,[]);js.append(job);node['jobs']=list(js);node['job']=','.join(js)
     path=resolved[nid];m=read(path/'manifest.json');m.update(job=node['job'],jobs=list(js),git_head=p['git_head'],source_hash=source_hash());write(path/'manifest.json',m)
    p.setdefault('arrays',[]).append({'job':job,'manifest':str(manifest),'tasks':len(batch),'dependencies':list(ds),'env':env,'stage':stage,'partitions':list(parts),**queue_metadata})
    write(camp/'plan.json',p)
    print(f'array={job} env={env} stage={stage} tasks={len(batch)} configurations={len(members)} dependencies={len(ds)}',flush=True)
   write(camp/'plan.json',p)
 return list(dict.fromkeys(j for js in jobs.values() for j in js)),submitted

def launch(args,p):
 # No shared mutable source checkout: every campaign gets an isolated snapshot.
 root=ROOT/('pilot_results' if p['pilot'] else 'results');require_cached_nodes(p,root)
 for m in {k for n in p['nodes'] for k in n['identity']['config']['models']}:
  if m not in p['locked_models']:raise ValueError(f'Model {m} not prefetched; run irag prefetch first')
  v=p['locked_models'][m]
  if not v.get('path') or not Path(v['path']).is_dir():raise ValueError(f'Missing local model snapshot: {m}; prefetch on this HPC')
 for env in {n['env'] for n in p['nodes']}|{'pi'}:
  if not Path(p['profile']['python'][env]).expanduser().is_file():raise ValueError(f'Missing Python for {env}: {p["profile"]["python"][env]}')
 verify_assets()
 for env in {n['env'] for n in p['nodes']}:
  modules={'pi':['torch','transformers','pandas','jsonlines','nltk','langdetect','emoji','thefuzz','rouge_score','einops','yaml'],'meta':['torch','transformers','vllm','peft','rouge_score','langdetect','emoji','thefuzz','pandas','jsonlines','nltk','yaml'],'credibility':['torch','transformers','accelerate','yaml']}[env]
  py=str(Path(p['profile']['python'][env]).expanduser())
  subprocess.run([py,'-c','import '+','.join(modules)],check=True)
 root=ROOT/('pilot_results' if p['pilot'] else 'results');camp=ROOT/'campaigns'/f'{time.time_ns()}-{uuid.uuid4().hex[:6]}';camp.mkdir(parents=True)
 snap=camp/'snapshot';snap.mkdir()
 for f in ['irag','configs','assets','vendor','seplib','docs']:
  shutil.copytree(ROOT/f,snap/f,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 if any(n['identity']['bench']=='nprm_v2' for n in p['nodes']):
  from .benchmarks.nprm.design import INPUTS,SOURCES,bank,tokenizer_id
  bank()
  for n in p['nodes']:
   if n['identity']['bench']=='nprm_v2':
    c=n['identity']['config']
    if tokenizer_id(p['locked_models'][c['model']]['path'])!=c['tokenizer']:raise ValueError('NPRM tokenizer mismatch')
  for f in SOURCES+INPUTS:
   (snap/f).parent.mkdir(parents=True,exist_ok=True)
   shutil.copy2(ROOT/f,snap/f)
 if any(n['identity']['bench']=='cross_family' for n in p['nodes']):
  from .benchmarks.cross_family.design import tokenizer_id
  files=['stage1/upstream/hooks.py']
  for n in p['nodes']:
   if n['identity']['bench']!='cross_family':continue
   c=n['identity']['config'];entry=p['locked_models'][c['model']]
   if tokenizer_id(entry['path'])!=c['tokenizer'] or entry.get('artifact')!=c['checkpoint'] or c['checkpoint']=='UNRESOLVED':
    raise ValueError('Cross-family checkpoint identity mismatch')
   if c['benchmark']=='nprm':
    from .benchmarks.cross_family.nprm_design import snapshot_files
    files.extend(snapshot_files())
  for f in set(files):
   (snap/f).parent.mkdir(parents=True,exist_ok=True)
   shutil.copy2(ROOT/f,snap/f)
 shutil.copy2(ROOT/'models.lock.json',snap/'models.lock.json')
 p['snapshot']=str(snap);p['repository']=str(ROOT);p['campaign']=str(camp);p['git_head']=git_head();p['output_root']=str(root)
 profile=p['profile']
 jobs,submitted=submit_arrays(p,root,camp,snap)
 print(f'Submitted {len(submitted)} GPU arrays; {len(jobs)} GPU arrays tracked (including existing active jobs)',flush=True)
 # CPU report after all arrays finish, even if some failed. Submission does not wait.
 report_env='credibility' if all(n['identity']['bench'] in ('nprm_v2','cross_family') for n in p['nodes']) else 'pi'
 py=str(Path(profile['python'][report_env]).expanduser());import shlex
 script=camp/'report.sh';script.write_text(f'#!/bin/bash\nset -euo pipefail\ncd {shlex.quote(str(snap))}\nexec {shlex.quote(py)} -m irag.report {shlex.quote(str(camp/"plan.json"))}\n')
 opts=['--partition='+','.join(p['partitions']),'--cpus-per-task=1','--mem=4G','--time=00:30:00','--job-name=irag-report',f'--output={camp}/report.out']
 if jobs:opts+=['--dependency=afterany:'+':'.join(jobs)]
 p['report_job']=sbatch(script,opts);write(camp/'plan.json',p);print('Campaign:',camp,'report job:',p['report_job'])

def shard_valid(path,i):
 try:
  a=read(Path(path)/f'shard-{i:05d}.done.json');q=Path(path)/a['file']
  if not q.is_file() or sha(q)!=a['sha256']:return False
  rows=jsonl(q)
  return len(rows)==a['count'] and all('artifact' not in r or ((Path(path)/r['artifact']).is_file() and sha(Path(path)/r['artifact'])==r['sha256']) for r in rows)
 except (OSError,ValueError,KeyError,TypeError):return False

def finalize(path,node):
 with lock(Path(path)/'.finalize.lock'):
  if (Path(path)/'POISON').exists():return False
  if not all(shard_valid(path,i) for i in range(len(node['tasks']))):return False
  write(Path(path)/'COMPLETE',{'artifacts':[read(Path(path)/f'shard-{i:05d}.done.json') for i in range(len(node['tasks']))]});return True

def verify_assets():
 for name,expected in read(CONFIG/'assets.json').items():
  if sha(ROOT/name)!=expected:raise ValueError(f'Asset hash mismatch: {name}')
 for name,d in y('directions').items():
  if sha(ROOT/d['path'])!=d['sha256']:raise ValueError(f'Direction hash mismatch: {name}')

def prefetch(offline):
 from irag.models.cache_files import inference_snapshot
 models={}
 old=read(ROOT/'models.lock.json') if (ROOT/'models.lock.json').exists() else {}
 local=read(ROOT/'local_cache/models.json') if (ROOT/'local_cache/models.json').exists() else {}
 for k,d in y('models').items():
  if d.get('manual'):
   if k in old:
    if k not in local or any(local[k].get(a)!=v for a,v in old[k].items()):raise ValueError(f'Manual checkpoint lock mismatch: {k}')
    models[k]=local[k]
   continue
  revision=d.get('revision') or (old.get(k,{}).get('revision') if old.get(k,{}).get('repo')==d['repo'] else None)
  adapter=k in ('limo','counseling','meta_secalign')
  path=inference_snapshot(d['repo'],revision,offline,adapter=adapter,tokenizer=not adapter or k=='meta_secalign')
  models[k]={'repo':d['repo'],'revision':path.name,'path':str(path)};print(k,models[k],flush=True)
 write(ROOT/'models.lock.json',{k:{a:b for a,b in v.items() if a!='path'} for k,v in models.items()})
 write(ROOT/'local_cache/models.json',models)
 # preserve exact Meta native tokenizer and cache manifest
 from irag.models.meta_cache import prepare_cache
 prepare_cache(ROOT/'local_cache/meta',offline)

def main(argv=None):
 a=argparse.ArgumentParser();sub=a.add_subparsers(dest='command',required=True)
 for command in ('run','plan'):
  s=sub.add_parser(command);g=s.add_mutually_exclusive_group();g.add_argument('--suite',default=None);g.add_argument('--experiment');s.add_argument('--pilot',action='store_true');s.add_argument('--hpc');s.add_argument('--partitions');s.add_argument('--strict-gpu',action='store_true');add_arguments(s)
 s=sub.add_parser('prefetch');s.add_argument('--offline',action='store_true')
 s=sub.add_parser('poison');s.add_argument('--experiment',required=True);s.add_argument('--stage');s.add_argument('--model');s.add_argument('--direction');s.add_argument('--beta',type=float);s.add_argument('--pilot',action='store_true');s.add_argument('--reason',default='manual invalidation');s.add_argument('--yes',action='store_true')
 s=sub.add_parser('report');s.add_argument('campaign',type=Path)
 s=sub.add_parser('status');s.add_argument('campaign',type=Path)
 args=a.parse_args(argv)
 if args.command=='prefetch':prefetch(args.offline);return
 if args.command=='poison':
  base=ROOT/('pilot_results' if args.pilot else 'results')/ALIASES.get(args.experiment,args.experiment);hits=[]
  for f in base.glob('*/*/attempt-*/manifest.json'):
   m=read(f);i=m['identity'];c=i['config']
   if args.stage and args.stage!=i['stage']:continue
   if any(getattr(args,k) is not None and getattr(args,k)!=c.get(k) for k in ('model','direction','beta')):continue
   if not (f.parent/'POISON').exists():hits.append(f.parent)
  for p in hits:print(p)
  if not args.yes:print(f'{len(hits)} matches; use --yes to poison');return
  for p in hits:write(p/'POISON',{'reason':args.reason,'time':time.time(),'git':git_head()})
  return
 if args.command in ('report','status'):
  path=args.campaign/'plan.json' if args.campaign.is_dir() else args.campaign
  if args.command=='report':from .report import report;report(read(path));return
  for n in read(path)['nodes']:print(n['identity']['bench'],n['identity']['stage'],n.get('job','-'),'COMPLETE' if Path(n.get('path','/nonexistent'),'COMPLETE').exists() else 'pending/failed',n.get('path'))
  return
 p=plan(args)
 print(f'{p["cluster"]} partitions={p["partitions"]} pilot={p["pilot"]} rows={len(p["rows"])} unique nodes={len(p["nodes"])} tasks={sum(len(n["tasks"]) for n in p["nodes"])}')
 if args.command=='plan':
  if p.get('partition_caps'):print('Partition caps:',p['partition_caps'],'Predecessors:',p.get('partition_predecessors',{}))
  sizes=preview_array_counts(p)
  print(f'Fresh-cache GPU arrays={len(sizes)} (tasks={sum(sizes)}, max_array_tasks={array_limit(p)}); plus one CPU report job. Cache-required nodes excluded; actual submissions depend on cache and active jobs.')
  for n in p['nodes']:
   c={k:v for k,v in n['identity']['config'].items() if k not in ('assets','selection','models','directions')};print(n['identity']['bench'],n['identity']['stage'],c,'shards',len(n['tasks']),'deps',len(n['deps']),'REQUIRES CACHE' if n.get('require_cached') else 'scheduled if needed','partitions',','.join(n['partitions']))
  return
 launch(args,p)
