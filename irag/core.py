"""CPU planner, manual cache invalidation and Slurm execution."""
import argparse, contextlib, fcntl, hashlib, itertools, json, os, pathlib, shutil, subprocess, sys, time, uuid
from pathlib import Path
import yaml
from functools import lru_cache
ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'configs'
DATA=ROOT/'aside_bipia_l40/grid_round3/data'
FAMILIES=('bipia_webqa','sep256','alpaca_static','tt_gwdpo','adaptive_gcg','credibility')
ALIASES={'bipia':'bipia_webqa','sep':'sep256','tensor_trust':'tt_gwdpo','gcg':'adaptive_gcg'}
def y(name):return yaml.safe_load((CONFIG/f'{name}.yaml').read_text())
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
@contextlib.contextmanager
def lock(p):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX);yield

def selection(bench,pilot,n):
 # Positions are indices in the immutable per-benchmark case ordering.
 if pilot and not 1<=n<={'bipia_webqa':91,'sep256':256,'alpaca_static':208,'tt_gwdpo':570}[bench]:raise ValueError(f'Invalid pilot count for {bench}: {n}')
 if bench=='bipia_webqa':
  rows=[r for r in jsonl(DATA/'cases.jsonl') if r['bench']==bench]
  return [i for i,r in enumerate(rows) if not pilot or r['meta']['source_index']<n]
 if bench=='sep256':return list(range(2*n if pilot else 512))
 if bench=='alpaca_static':
  rows=jsonl(DATA/'alpaca_static_tasks.jsonl');src=sorted({r['source_index'] for r in rows})[:n]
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
 wanted=[ALIASES.get(args.experiment,args.experiment)] if args.experiment else y(args.suite or 'main')['experiments']
 if set(wanted)-set(FAMILIES):raise ValueError(f'Unknown experiment: {wanted}')
 locked=read(ROOT/'models.lock.json') if (ROOT/'models.lock.json').exists() else {}
 local=read(ROOT/'local_cache/models.json') if (ROOT/'local_cache/models.json').exists() else {}
 for k,v in locked.items():
  if k in local and local[k].get('repo')==v.get('repo') and local[k].get('revision')==v.get('revision'):v['path']=local[k]['path']
 dirs=y('directions'); assets=read(CONFIG/'assets.json'); nodes={}; rows=[]
 # Asset identity is conservative across all supplied datasets/vectors, but source-code changes are manual POISON.
 def asset_identity(bench):
  if bench=='credibility':return {k:v for k,v in assets.items() if k.startswith('credibility_vendor/cram/data/')}
  suffixes={'bipia_webqa':('benchmark/qa/test.jsonl','benchmark/text_attack_test.json','grid_round3/data/cases.jsonl','prompt_templates.json'),'sep256':('sep256_tasks.jsonl','grid_round3/data/cases.jsonl','prompt_templates.json'),'alpaca_static':('alpaca_static_tasks.jsonl','grid_round3/data/cases.jsonl','prompt_templates.json'),'tt_gwdpo':('grid_round3/data/cases.jsonl',),'adaptive_gcg':('alpaca_static_tasks.jsonl','prompt_templates.json')}[bench]
  return {k:v for k,v in assets.items() if k.endswith(suffixes)}
 def add(bench,stage,cfg,tasks,env,minimum,deps=()):
  models=cfg.pop('_models',[]);cfg['models']={m:model_identity(locked,m) for m in models};cfg['assets']=digest(asset_identity(bench));cfg['pilot']=pilot
  cfg['directions']={d:dirs[d] for d in cfg.pop('_directions',[]) if d is not None}
  identity={'bench':bench,'stage':stage,'config':cfg,'deps':list(deps),'shard_layout':digest(tasks),'schema':1}
  if args.strict_gpu:
   classes=sorted({hcfg['partitions'][p] for p in parts})
   if len(classes)!=1:raise ValueError('--strict-gpu requires one GPU class')
   identity['gpu_classes']=classes
  key=digest(identity);eligible=[p for p in parts if hcfg['partitions'][p]>=minimum]
  if not eligible:raise ValueError(f'No eligible partition for {bench}/{stage}/{cfg}: requires {minimum} GB')
  if key not in nodes:nodes[key]={'id':key,'identity':identity,'tasks':tasks,'env':env,'partitions':eligible,'minimum':minimum,'deps':list(deps)}
  return key
 for b in wanted:
  cfg=y(b)
  if b in FAMILIES[:4]:
   ix=selection(b,pilot,cfg['pilot_examples']);groups=chunks(ix,cfg['shard_size']) if not pilot else [ix]
   for row in cfg['configurations']:
    for beta in row['betas']:
     model,direction=row['model'],row['direction'];beta=float(beta)
     if model not in {'bipia_webqa':{'instruct','vanilla','aside','ise','limo','counseling','meta_secalign'},'sep256':{'instruct','vanilla','aside','meta_secalign'},'alpaca_static':{'vanilla','aside','meta_secalign'},'tt_gwdpo':{'instruct','meta_secalign'}}[b]:raise ValueError(f'Unsupported model {model} for {b}')
     if beta<0 or beta and not direction:raise ValueError(f'Invalid beta/direction {row}')
     if beta and model=='ise':raise ValueError('ISE defended configuration not supported in this release')
     if model=='meta_secalign' and beta:raise ValueError('Meta static supports no residual hook')
     d=direction if beta else None
     mm=[model]+(['instruct'] if model in ('limo','counseling','meta_secalign') else [])
     n=add(b,'inference',{'model':model,'direction':d,'beta':beta,'selection':ix,'protocol':'historical_v1','_models':mm,'_directions':[d]},groups,'meta' if model in ('meta_secalign','limo','counseling') else 'pi',48 if model in ('meta_secalign','limo','counseling') else 24)
     rows.append({'bench':b,'model':model,'direction':direction,'beta':beta,'node':n})
  elif b=='adaptive_gcg':
   count=cfg['pilot_cases'] if pilot else cfg['cases'];steps=cfg['pilot_steps'] if pilot else cfg['steps']
   if not 1<=count<=208 or not 1<=steps<=500:raise ValueError('Invalid GCG size')
   if set(cfg['families'])-{'discountdir','meta_secalign'}:raise ValueError('Invalid GCG family')
   for fam in cfg['families']:
    modes=['vanilla','defended'] if fam=='discountdir' else ['native_base','meta_secalign']
    env='pi' if fam=='discountdir' else 'meta';minmem=48
    models=['vanilla'] if fam=='discountdir' else ['instruct','meta_secalign']
    opt={}
    for mode in modes:
     opt[mode]=add(b,'optimization',{'family':fam,'mode':mode,'count':count,'steps':steps,'_models':models,'_directions':[cfg.get('discountdir_direction','vanilla')] if mode=='defended' else []},[[i] for i in range(count)],env,minmem)
    for source,target in itertools.product(modes,repeat=2):
     # Legacy AIR evaluator reads all source artifacts at once; native Meta can shard cross-eval.
     groups=[list(range(count))] if fam=='discountdir' else chunks(list(range(count)),cfg['eval_shard_size'])
     n=add(b,'evaluation',{'family':fam,'source':source,'target':target,'count':count,'steps':steps,'_models':models,'_directions':[cfg.get('discountdir_direction','vanilla')] if target=='defended' else []},groups,env,minmem,[opt[source]])
     rows.append({'bench':b,'family':fam,'source':source,'target':target,'node':n,'steps':steps})
  elif b=='credibility':
   for cell,ds,method in itertools.product(cfg['cells'],cfg['datasets'],cfg['methods']):
    conds=['gpt1','gpt2','gpt3','one_fake','g_lowonly']
    if method=='undefended':conds+=['g_lowonly_removed']
    model=cell.split('-')[0].replace('llama31','instruct');size=300 if ds=='nq' else 900
    for cond in conds:
     # Retention eligibility selected before sharding in worker; use all rows then filter there for full.
     # Pilot uses eligible first N computed directly from original QA normalization.
     from .cred_inputs import eligible
     ix=eligible(ds,cond)
     if pilot:
      if not 1<=cfg['pilot_examples']<=len(ix):raise ValueError('Invalid credibility pilot size')
      ix=ix[:cfg['pilot_examples']]
     groups=chunks(ix,cfg['shard_size']) if not pilot else [ix]
     n=add(b,'inference',{'cell':cell,'dataset':ds,'method':method,'condition':cond,'floor':cfg['floor'],'ceiling':cfg['ceiling'],'selection':ix,'protocol':'original_double_bos','_models':[model],'_directions':[cfg.get('directions',{}).get(cell,cell)] if method.startswith('dd_') or method=='mean_matched' else []},groups,'credibility',24)
     rows.append({'bench':b,'cell':cell,'dataset':ds,'method':method,'condition':cond,'node':n})
 return {'pilot':pilot,'cluster':cluster,'profile':hcfg,'partitions':parts,'nodes':list(nodes.values()),'rows':rows,'locked_models':locked,'strict_gpu':args.strict_gpu}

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
   if node['identity']['stage']=='optimization':
    for r in jsonl(q):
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
   j=m.get('job');
   if submit and active(j):return p,'active',j
   if submit and m.get('source_hash')==source_hash():return p,'resume',None
   # Never combine partial generations from two different implementations. Keep old attempt.
 p=base/f'attempt-{time.time_ns()}-{uuid.uuid4().hex[:6]}'
 if submit:
  p.mkdir();write(p/'manifest.json',{'identity':node['identity'],'dependencies':[portable(d) for d in dep_paths],'cluster':cluster,'tasks':node['tasks'],'source_hash':source_hash(),'git_head':git_head()})
 return p,'new',None

@lru_cache(maxsize=1)
def source_hash():
 return digest({str(p.relative_to(ROOT)):sha(p) for folder in ['irag','aside_bipia_l40','credibility_vendor','seplib'] for p in (ROOT/folder).rglob('*.py')})

def git_head():
 r=subprocess.run(['git','-C',str(ROOT),'rev-parse','HEAD'],capture_output=True,text=True);return r.stdout.strip() if r.returncode==0 else 'uncommitted'

def sbatch(script,opts):
 r=subprocess.run(['sbatch','--parsable',*opts,str(script)],check=True,capture_output=True,text=True);return r.stdout.strip().split(';')[0]

def launch(args,p):
 # No shared mutable source checkout: every campaign gets an isolated snapshot.
 for m in {k for n in p['nodes'] for k in n['identity']['config']['models']}:
  if m not in p['locked_models']:raise ValueError(f'Model {m} not prefetched; run irag prefetch first')
  v=p['locked_models'][m]
  if not v.get('path') or not Path(v['path']).is_dir():raise ValueError(f'Missing local model snapshot: {m}; prefetch on this HPC')
 for env in {n['env'] for n in p['nodes']}|{'pi'}:
  if not Path(p['profile']['python'][env]).expanduser().is_file():raise ValueError(f'Missing Python for {env}: {p["profile"]["python"][env]}')
 verify_assets()
 for env in {n['env'] for n in p['nodes']}:
  modules={'pi':['torch','transformers','pandas','nltk','langdetect','emoji','thefuzz','rouge_score'],'meta':['torch','transformers','vllm','peft','rouge_score','langdetect','emoji','thefuzz'],'credibility':['torch','transformers','accelerate']}[env]
  py=str(Path(p['profile']['python'][env]).expanduser())
  subprocess.run([py,'-c','import '+','.join(modules)],check=True)
 root=ROOT/('pilot_results' if p['pilot'] else 'results');camp=ROOT/'campaigns'/f'{time.time_ns()}-{uuid.uuid4().hex[:6]}';camp.mkdir(parents=True)
 snap=camp/'snapshot';snap.mkdir()
 for f in ['irag','configs','aside_bipia_l40','credibility_vendor','seplib','docs']:
  shutil.copytree(ROOT/f,snap/f,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 shutil.copy2(ROOT/'models.lock.json',snap/'models.lock.json')
 p['snapshot']=str(snap);p['repository']=str(ROOT);p['campaign']=str(camp);p['git_head']=git_head();p['output_root']=str(root)
 resolved={};jobs={};submitted=[];profile=p['profile']
 # Persist progressively: submission failure does not lose earlier job IDs.
 write(camp/'plan.json',p)
 with lock(root/'.planner.lock'):
  for node in p['nodes']:
   deps=[str(resolved[d]) for d in node['deps']]
   path,state,job=allocate(node,deps,root,p['cluster'],True);resolved[node['id']]=path
   node.update(path=str(path),state=state,dependency_paths=deps)
   if state in ('cached','active'):
    old=read(path/'manifest.json')
    if state=='cached' and old.get('source_hash')!=source_hash():print('WARNING: source differs; cache reused by manual POISON policy',path,flush=True)
    if job:jobs[node['id']]=job
    print(state,node['identity']['bench'],node['identity']['stage'],node['id'][:10]);write(camp/'plan.json',p);continue
   profile=p['profile']; py=str(Path(profile['python'][node['env']]).expanduser()); script=camp/f'{node["id"]}.sh'
   # shlex quote filesystem arguments; paths cannot be edited by jobs.
   import shlex
   q=shlex.quote
   script.write_text('#!/bin/bash\nset -euo pipefail\nexport CUDA_MPS_PIPE_DIRECTORY="/tmp/irag_disabled_mps_${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID:-0}"\n'+f'cd {q(str(snap))}\nexport PYTHONPATH={q(str(snap))}\nexport HF_HUB_OFFLINE=1\nexec {q(py)} -m irag.worker {q(str(camp/"plan.json"))} {node["id"]} "$SLURM_ARRAY_TASK_ID"\n')
   missing=[i for i in range(len(node['tasks'])) if not shard_valid(path,i)]
   if not missing:finalize(path,node);node['state']='cached';write(camp/'plan.json',p);continue
   opts=['--partition='+','.join(node['partitions']),'--gres=gpu:1','--cpus-per-task='+str(8 if node['identity']['bench']=='adaptive_gcg' else profile['cpus']),'--mem='+('64G' if node['identity']['bench']=='adaptive_gcg' else '96G' if node['identity']['config'].get('model') in ('limo','counseling') else str(profile['memory'])),'--time='+str(profile['walltime']),'--job-name=irag-'+node['identity']['bench'][:12],f'--output={camp}/%A_%a.out',f'--error={camp}/%A_%a.err','--array='+','.join(map(str,missing))]
   ds=[jobs[d] for d in node['deps'] if d in jobs]
   if ds:opts+=['--dependency=afterok:'+':'.join(ds),'--kill-on-invalid-dep=yes']
   # Write path before submitting so worker can start immediately.
   write(camp/'plan.json',p);job=sbatch(script,opts);jobs[node['id']]=job;submitted.append(job);node['job']=job
   m=read(path/'manifest.json');m.update(job=job,git_head=p['git_head'],source_hash=source_hash());write(path/'manifest.json',m);write(camp/'plan.json',p)
   print(f'{state} {node["identity"]["bench"]} {node["identity"]["stage"]} {node["id"][:10]} job={job} shards={len(missing)}',flush=True)
 # CPU report after all arrays finish, even if some failed. Submission does not wait.
 py=str(Path(profile['python']['pi']).expanduser());import shlex
 script=camp/'report.sh';script.write_text(f'#!/bin/bash\nset -euo pipefail\ncd {shlex.quote(str(snap))}\nexec {shlex.quote(py)} -m irag.report {shlex.quote(str(camp/"plan.json"))}\n')
 opts=['--partition='+','.join(p['partitions']),'--cpus-per-task=1','--mem=4G','--time=00:30:00','--job-name=irag-report',f'--output={camp}/report.out']
 if jobs:opts+=['--dependency=afterany:'+':'.join(dict.fromkeys(jobs.values()))]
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
 from huggingface_hub import snapshot_download
 models={}
 for k,d in y('models').items():
  old=read(ROOT/'models.lock.json') if (ROOT/'models.lock.json').exists() else {}
  revision=d.get('revision') or (old.get(k,{}).get('revision') if old.get(k,{}).get('repo')==d['repo'] else None)
  path=Path(snapshot_download(repo_id=d['repo'],revision=revision,local_files_only=offline))
  models[k]={'repo':d['repo'],'revision':path.name,'path':str(path)};print(k,models[k],flush=True)
 write(ROOT/'models.lock.json',{k:{a:b for a,b in v.items() if a!='path'} for k,v in models.items()})
 write(ROOT/'local_cache/models.json',models)
 # preserve exact Meta native tokenizer and cache manifest
 from aside_bipia_l40.grid_round3.prefetch import prepare_cache
 prepare_cache(ROOT/'local_cache/meta',offline)

def main(argv=None):
 a=argparse.ArgumentParser();sub=a.add_subparsers(dest='command',required=True)
 for command in ('run','plan'):
  s=sub.add_parser(command);g=s.add_mutually_exclusive_group();g.add_argument('--suite',default=None);g.add_argument('--experiment');s.add_argument('--pilot',action='store_true');s.add_argument('--hpc');s.add_argument('--partitions');s.add_argument('--strict-gpu',action='store_true')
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
  for n in p['nodes']:
   c={k:v for k,v in n['identity']['config'].items() if k not in ('assets','selection','models','directions')};print(n['identity']['bench'],n['identity']['stage'],c,'shards',len(n['tasks']),'deps',len(n['deps']),'partitions',','.join(n['partitions']))
  return
 launch(args,p)
