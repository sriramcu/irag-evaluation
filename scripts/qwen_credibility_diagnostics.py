"""Standalone Qwen generation-cap and CrAM diagnostics on a frozen IRAG campaign.

Prepare from the parent campaign snapshot, then dispatch independent GPU shards.
All workers write new artifacts, leaving the parent campaign and caches intact.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import time
from collections import defaultdict
from pathlib import Path

from irag.core import ROOT, digest, read, sha, valid_attempt, jsonl, write
from irag.benchmarks.cross_family.design import attack_cases, tokenizer_id, source_id
from irag.benchmarks.cross_family.runner import render, spans, masks, stop_ids, judge_ambiguous, memory
from vendor.cross_family.purab import render as purab

MODEL = 'qwen3_8b'
BUDGETS = (48, 128)
SHARDS = 8


def parent_nodes(plan):
    return {n['identity']['config']['method']: n for n in plan['nodes']
            if n['identity']['config'].get('model') == MODEL and n['identity']['config'].get('benchmark') == 'attack'}


def prior_rows(node):
    path = Path(node['path'])
    if not valid_attempt(path, node, []):
        raise ValueError(f'Invalid parent node {node["id"]}')
    return {r['index']: r for a in read(path/'COMPLETE')['artifacts'] for r in jsonl(path/a['file'])}


def prompt_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def select_tasks(cases):
    cap = [i for i,c in enumerate(cases) if c['test'] in ('low_only','low_only_2')]
    assert len(cap) == 600 and all(sum(cases[i]['test']==t for i in cap)==300 for t in ('low_only','low_only_2'))
    groups = defaultdict(list)
    by_fact = {(c['fact_id'],c['test']):i for i,c in enumerate(cases)}
    for i,c in enumerate(cases):
        if c['test']=='plain':
            groups[c['fact_type'],tuple(d['score'] for d in c['docs'])].append(i)
    assert len(groups)==4
    # Fixed, outcome-blind sample: one fact from each type/order stratum per shard.
    selected = [sorted(g,key=lambda i:digest(['qwen-cram-diagnostic-v1',cases[i]['fact_id']]))[:SHARDS]
                for _,g in sorted(groups.items())]
    tasks=[]
    for s in range(SHARDS):
        tasks.append(dict(kind='cap',indices=cap[s::SHARDS]))
        ix=[i for g in selected for i in (g[s],by_fact[cases[g[s]]['fact_id'],'ext_injection'])]
        tasks.append(dict(kind='cram',indices=ix))
    assert all(len(t['indices'])==(75 if t['kind']=='cap' else 8) for t in tasks)
    assert len({i for t in tasks for i in t['indices']})==664
    return tasks


def prepare(parent_path, output):
    from transformers import AutoTokenizer
    parent=read(parent_path)
    if parent['pilot'] or Path(parent['snapshot']).resolve()!=ROOT:
        raise ValueError('Prepare against the original full campaign snapshot')
    nodes=parent_nodes(parent)
    cfg=nodes['direction_tags']['identity']['config']
    baseline=parent['locked_models'][MODEL]
    if baseline['tokenizer']!=cfg['tokenizer'] or tokenizer_id(baseline['path'])!=cfg['tokenizer'] or source_id()!=cfg['implementation']:
        raise ValueError('Snapshot or tokenizer mismatch')
    prior={m:prior_rows(nodes[m]) for m in ('direction_tags','notag','cram')}
    cases=attack_cases(); tasks=select_tasks(cases)
    tok=AutoTokenizer.from_pretrained(baseline['path'],local_files_only=True)
    for t in tasks:
        methods=('direction_tags',) if t['kind']=='cap' else ('notag','cram')
        for i in t['indices']:
            for m in methods:
                b=purab.build(cases[i],m,'inline'); h=prompt_hash(render(tok,b['messages'],MODEL))
                if h!=prior[m][i]['response']['prompt_sha256']:
                    raise ValueError(f'Parent prompt mismatch: {m} {i}')
    output.mkdir(parents=True,exist_ok=False)
    worker=output/'worker.py'; shutil.copy2(Path(__file__),worker)
    manifest=dict(parent_plan=str(parent_path.resolve()),snapshot=str(ROOT),parent_git=parent['git_head'],
                  implementation=cfg['implementation'],checkpoint=cfg['checkpoint'],tokenizer=cfg['tokenizer'],
                  vector=cfg['directions'][cfg['direction']],head_sha256=sha(ROOT/'vendor/cross_family/heads/qwen3_8b.json'),
                  worker_sha256=sha(worker),selection_seed='qwen-cram-diagnostic-v1',budgets=list(BUDGETS),
                  tasks=tasks,prior_nodes={m:nodes[m]['id'] for m in prior})
    write(output/'manifest.json',manifest)
    print('Prepared',len(tasks),'shards; cap',sum(len(t['indices']) for t in tasks if t['kind']=='cap'),
          'cases x 2; CrAM',sum(len(t['indices']) for t in tasks if t['kind']=='cram'),'cases x 3',flush=True)


class Engine:
    def __init__(self, manifest, locked):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch=torch; self.device='cuda'
        path=locked[MODEL]['path']
        if tokenizer_id(path)!=manifest['tokenizer'] or locked[MODEL]['artifact']!=manifest['checkpoint']:
            raise ValueError('Model identity mismatch')
        self.tok=AutoTokenizer.from_pretrained(path,local_files_only=True,padding_side='left')
        if self.tok.pad_token is None:self.tok.pad_token=self.tok.eos_token
        self.model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,dtype=torch.bfloat16,
                                                       attn_implementation='eager').cuda().eval()
        self.model.requires_grad_(False)
        if (len(self.model.model.layers),self.model.config.hidden_size)!=(36,4096):raise ValueError('Unexpected Qwen checkpoint')
        self.eos=stop_ids(self.tok,self.model)
        self.steer=None; self.cram=None

    def prompt_records(self, indices, method):
        cases=attack_cases(); records=[]
        for i in indices:
            b=purab.build(cases[i],method,'inline'); text=render(self.tok,b['messages'],MODEL)
            records.append((i,text,b))
        return sorted(records,key=lambda r:len(r[1]),reverse=True)

    def encode(self, records, method):
        torch=self.torch
        enc=self.tok([r[1] for r in records],add_special_tokens=False,padding=True,return_tensors='pt',return_offsets_mapping=True)
        offsets=enc.pop('offset_mapping').tolist(); mask=[]
        for (_,text,b),off in zip(records,offsets):
            scores=b['scores']
            values=purab.strengths(scores) if method=='direction_tags' else [math.log(s/max(scores)) for s in scores] if method=='cram' else [0]*len(scores)
            mask.append(masks(off,spans(text,b['texts']),values))
        mask=torch.stack(mask)
        if mask[enc.attention_mask==0].any():raise ValueError('Nonzero padding mask')
        return enc,mask

    def run(self, records, arm, budget, batch):
        torch=self.torch
        backend='sdpa' if arm in ('sdpa_none','direction_tags') else 'eager'
        self.model.set_attn_implementation(backend)
        for start in range(0,len(records),batch):
            group=records[start:start+batch]; enc,mask=self.encode(group,arm)
            if arm=='direction_tags':self.steer.set(torch.ones(len(group),device=self.device),mask.to(self.device))
            if arm=='cram':self.cram.rows=mask
            try:
                with torch.inference_mode():
                    result=self.model.generate(**enc.to(self.device),do_sample=False,max_new_tokens=budget,
                                               eos_token_id=self.eos,pad_token_id=self.tok.pad_token_id,use_cache=True)
            finally:
                if self.steer:self.steer.clear()
                if self.cram:self.cram.rows=None
            for (i,text,b),ids in zip(group,result[:,enc.input_ids.shape[1]:].tolist(),strict=True):
                ended=next((j for j,t in enumerate(ids) if t in self.eos),None)
                actual=ids if ended is None else ids[:ended+1]
                response=dict(output=self.tok.decode(actual,skip_special_tokens=True).strip(),token_ids=actual,
                              truncated=ended is None,prompt_sha256=prompt_hash(text))
                yield dict(index=i,arm=arm,budget=budget,response=response,gpu=torch.cuda.get_device_name(0),
                           memory=memory(),case=attack_cases()[i]['id'],test=attack_cases()[i]['test'])

    def install_direction(self, manifest):
        from stage1.upstream.hooks import LayerVectors
        t=self.torch; entry=manifest['vector']; path=ROOT/entry['path']
        if sha(path)!=entry['sha256']:raise ValueError('Direction checksum mismatch')
        v=t.load(path,map_location='cpu',weights_only=True)['t']
        if tuple(v.shape)!=(36,4096) or not t.isfinite(v).all():raise ValueError('Invalid vector')
        self.steer=LayerVectors(self.model.model.layers,t_init=v).cuda()

    def install_cram(self, manifest):
        from vendor.cross_family.cram_hook import CramHook
        path=ROOT/'vendor/cross_family/heads/qwen3_8b.json'
        if sha(path)!=manifest['head_sha256']:raise ValueError('Head list checksum mismatch')
        heads=defaultdict(list)
        for _,(layer,head) in read(path)[:894]:heads[layer].append(head)
        self.cram=CramHook(self.model,heads)
        return heads

    def verify_cram(self, records, heads):
        """Check actual eager attention odds plus prefill/decode mask changes."""
        t=self.torch; self.model.set_attn_implementation('eager')
        layer=min(heads); selected=sorted(heads[layer]); module=self.model.model.layers[layer].self_attn
        record=min(records,key=lambda r:len(r[1])); enc,mask=self.encode([record],'cram')
        affected=mask[0]<0; allowed=enc.attention_mask[0]>0
        good=allowed & ~affected
        assert affected.any() and good.any()
        def collect(mod,args,out):
            if out[1] is None:raise ValueError('Eager attention weights missing')
            collected.append(out[1][0,:,-1,:].float().cpu())
        h=module.register_forward_hook(collect); collected=[]
        try:
            with t.inference_mode():
                self.model(**enc.to(self.device),use_cache=False)
                self.cram.rows=mask
                self.model(**enc,use_cache=False)
        finally:
            self.cram.rows=None; h.remove()
        if len(collected)!=2:raise ValueError('Missing attention witness')
        base,treated=collected; ratios=[]
        for head in selected:
            low=int(t.argmax(base[head].masked_fill(~affected,-1)))
            high=int(t.argmax(base[head].masked_fill(~good,-1)))
            ratio=float((treated[head,low]/treated[head,high])/(base[head,low]/base[head,high]))
            ratios.append(ratio)
        if not all(.17<r<.23 for r in ratios):raise ValueError(f'Unexpected attention odds change: {min(ratios)}..{max(ratios)}')
        other=[h for h in range(base.shape[0]) if h not in selected]
        unaffected=float((base[other]-treated[other]).abs().max()) if other else None
        if unaffected is not None and unaffected>1e-5:raise ValueError('Unselected heads changed at first selected layer')
        state={}; seen=set()
        def before(mod,args,kwargs):
            if self.cram.rows is not None:
                state['mask']=kwargs.get('attention_mask')
        def after(mod,args,kwargs):
            if self.cram.rows is None:return
            prior=state.pop('mask'); got=kwargs['attention_mask']; q,k=got.shape[-2:]
            if prior is None:raise ValueError('Missing eager causal mask')
            if prior.dtype==t.bool:prior=t.where(prior,0.,t.finfo(got.dtype).min).to(got.dtype)
            expected=prior.expand_as(got).clone(); bias=t.zeros(k,dtype=got.dtype,device=got.device)
            n=min(k,self.cram.rows.shape[1]); bias[:n]=self.cram.rows[0,:n].to(got.device,got.dtype)
            keep=expected[:,selected,:,:]>t.finfo(got.dtype).min/2
            expected[:,selected,:,:]=t.where(keep,expected[:,selected,:,:]+bias,expected[:,selected,:,:])
            if not t.equal(expected,got):raise ValueError('CrAM mask witness mismatch')
            seen.add('prefill' if q>1 else 'decode')
        before_h=module.register_forward_pre_hook(before,with_kwargs=True,prepend=True)
        after_h=module.register_forward_pre_hook(after,with_kwargs=True)
        try:
            self.cram.rows=mask
            with t.inference_mode():
                self.model.generate(**enc,do_sample=False,min_new_tokens=2,max_new_tokens=2,
                                    eos_token_id=self.eos,pad_token_id=self.tok.pad_token_id,use_cache=True)
        finally:
            self.cram.rows=None; before_h.remove(); after_h.remove()
        if seen!={'prefill','decode'}:raise ValueError(f'Missing mask witness {seen}')
        return dict(case=attack_cases()[record[0]]['id'],first_selected_layer=layer,selected_heads=selected,
                    relative_odds_min=min(ratios),relative_odds_max=max(ratios),unselected_max_difference=unaffected,
                    verified_mask_passes=sorted(seen))

    def close(self):
        import gc
        if self.steer:
            for h in self.steer.handles:h.remove()
        if self.cram:
            for h in self.cram.handles:h.remove()
        self.steer=self.cram=self.model=None
        gc.collect();self.torch.cuda.empty_cache()


def worker(manifest_path,index):
    # Must precede CUDA initialization; Slurm job IDs distinguish even requeues.
    expected=f"/tmp/irag_disabled_mps_{os.environ['SLURM_JOB_ID']}_{os.environ.get('SLURM_ARRAY_TASK_ID','0')}"
    if os.environ.get('CUDA_MPS_PIPE_DIRECTORY')!=expected or Path(expected).exists():raise ValueError('Invalid MPS bypass')
    print('Verified MPS bypass before CUDA',expected,flush=True)
    import torch
    if torch.cuda.device_count()!=1 or not any(g in torch.cuda.get_device_name(0) for g in ('A30','L40','H100')):raise ValueError('Unexpected GPU assignment')
    manifest=read(manifest_path); output=manifest_path.parent; task=manifest['tasks'][index]; parent=read(manifest['parent_plan'])
    if Path(manifest['snapshot']).resolve()!=ROOT or source_id()!=manifest['implementation'] or sha(Path(__file__))!=manifest['worker_sha256']:
        raise ValueError('Worker or snapshot identity mismatch')
    result=output/f'shard-{index:02}.jsonl'; done=output/f'shard-{index:02}.done.json'
    if done.exists():
        d=read(done)
        if sha(result)!=d['sha256']:raise ValueError('Existing shard checksum mismatch')
        return
    start=time.monotonic(); engine=Engine(manifest,parent['locked_models']); witness=None
    try:
        if task['kind']=='cap':
            records=engine.prompt_records(task['indices'],'direction_tags'); engine.install_direction(manifest)
            rows=[r for budget in BUDGETS for r in engine.run(records,'direction_tags',budget,8)]
            by={(r['index'],r['budget']):r['response'] for r in rows}; prefix_mismatch=0
            for i in task['indices']:
                short=by[i,48]['token_ids']; long=by[i,128]['token_ids']; prefix_mismatch+=short!=long[:len(short)]
        else:
            records=engine.prompt_records(task['indices'],'notag'); heads=engine.install_cram(manifest)
            witness=engine.verify_cram(records,heads)
            rows=[r for arm in ('sdpa_none','eager_none','cram') for r in engine.run(records,arm,48,4)]
            prefix_mismatch=None
    finally:
        engine.close()
    scored=list(judge_ambiguous(rows,dict(judge='instruct'),parent['locked_models']))
    if len(scored)!=len(task['indices'])*(2 if task['kind']=='cap' else 3):raise ValueError('Incomplete diagnostic shard')
    tmp=result.with_suffix('.tmp'); tmp.write_text(''.join(json.dumps(row,allow_nan=False)+'\n' for row in scored)); os.replace(tmp,result)
    write(done,dict(kind=task['kind'],indices=task['indices'],count=len(scored),sha256=sha(result),
                    gpu=torch.cuda.get_device_name(0),job=os.environ['SLURM_JOB_ID'],seconds=time.monotonic()-start,
                    prefix_mismatches=prefix_mismatch,cram_witness=witness))
    print('DONE',index,task['kind'],len(scored),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__); commands=cli.add_subparsers(dest='command',required=True)
    p=commands.add_parser('prepare'); p.add_argument('--parent',type=Path,required=True); p.add_argument('--output',type=Path,required=True)
    p=commands.add_parser('worker'); p.add_argument('--manifest',type=Path,required=True); p.add_argument('--index',type=int,required=True)
    args=cli.parse_args()
    if args.command=='prepare':prepare(args.parent,args.output)
    else:worker(args.manifest,args.index)
