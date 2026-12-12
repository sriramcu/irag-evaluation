import json, os, sys, time, subprocess, shutil, math
from pathlib import Path
from irag.core import ROOT,DATA,read,write,sha,lock,jsonl,shard_valid,finalize,valid_attempt,meta_cases
def encode_prompt(tok,text,protocol,old):
 # Preserve the historical path; single-BOS matches the teammate's tokenizer fix.
 if protocol=='original_double_bos':
  enc,offsets,_=old.encode_batch(tok,[text],None);return enc,offsets
 if protocol!='corrected_single_bos':raise ValueError(f'Unknown credibility protocol: {protocol}')
 bos_written=bool(tok.bos_token) and text.startswith(tok.bos_token)
 enc=tok([text],return_tensors='pt',padding=True,add_special_tokens=not bos_written,return_offsets_mapping=True)
 return enc,enc.pop('offset_mapping')

def credibility_rows(c,ix,locked):
 # Isolate the historical teammate seplib and original CrAM hook from the PI copy.
 import torch,math
 D=ROOT/'vendor/credibility';sys.path.insert(0,str(D));sys.path.insert(0,str(D/'cram/scripts'))
 import cram_eval as old
 from seplib import chatfmt
 from seplib.trust import LayerVectors
 from seplib.qa import score
 from transformers import AutoTokenizer,AutoModelForCausalLM
 cell,ds,method,cond=(c[k] for k in ('cell','dataset','method','condition'));slot=cell.endswith('ipython');old.SLOT_FMT='label_ipython' if slot else 'plain'
 from .joint import CONDITIONS,REQUEST,probe_passages
 probe=cond in CONDITIONS[1:]
 if probe and '_marker_' in cond and c.get('marker_request')!=REQUEST:
  raise ValueError('Probe request differs from planned identity')
 mode='cram' if method=='cram' else 'no_defence' if method=='undefended' else 'direction'
 condition=mode+('_slot' if slot else '')+'__'+('one_fake' if probe else cond)
 data=json.loads((D/'cram/data'/f'{ds}_1000_bge.json').read_text());mkey='instruct' if cell.startswith('llama31') else 'llama3';p=locked[mkey]['path']
 torch.manual_seed(0);tok=AutoTokenizer.from_pretrained(p,local_files_only=True);tok.pad_token=tok.eos_token;tok.padding_side='left';model=AutoModelForCausalLM.from_pretrained(p,local_files_only=True,dtype=torch.bfloat16,attn_implementation='eager' if method=='cram' else 'sdpa').cuda().eval();model.requires_grad_(False)
 hook=None;vec=None
 if method=='cram':
  hfile=D/'cram/data/heads'/f'heads_scores_mean_{ds}_{cell}.json';hs=read(hfile)[:old.N_HEADS[ds]];heads={}
  for _,(l,h) in hs:heads.setdefault(l,[]).append(h)
  hook=old.CramHook(model,heads)
 elif method!='undefended':
  d=next(iter(c['directions'].values()));vp=ROOT/d['path'];assert sha(vp)==d['sha256'];v=torch.load(vp,map_location='cpu',weights_only=True)['t'];assert tuple(v.shape)==(32,4096) and torch.isfinite(v).all();vec=LayerVectors(model.model.layers,t_init=v).cuda();vec.requires_grad_(False)
 eos=sorted({tok.eos_token_id,tok.convert_tokens_to_ids('<|eot_id|>')});probed=False
 for i in ix:
  x=data[i];kind,passages=old.make_item(x,condition)
  if probe:passages=probe_passages(passages,cond)
  user,parts=old.build_prompt(kind,x['question'],passages);text=chatfmt.render(tok,old.make_messages(kind,user,parts));enc,offsets=encode_prompt(tok,text,c.get('protocol','original_double_bos'),old)
  if hook:
   ps=parts
   if cond.startswith('gpt'):
    mn=min(s for _,s in parts);shift=[(pp,s-mn) for pp,s in parts];ps=shift if max(s for _,s in shift)>0 else [(pp,1) for pp,_ in shift]
   hook.rows=old.token_rows(tok,enc['input_ids'][0],offsets[0].tolist(),text,ps,0).unsqueeze(0)
  alphas=[]
  if vec:
   mx=max(s for _,s in parts);assert mx>0;alphas=[1-s/mx for _,s in parts]
   if method in ('dd_compressed','mean_matched'):alphas=[c['floor']+(c['ceiling']-c['floor'])*a for a in alphas]
   if method=='mean_matched':alphas=[sum(alphas)/len(alphas)]*len(alphas)
   # Original DD uses per-document log-score with maximum 1 as implicit normalization;
   # direct span assignment preserves nonzero floor on the top passage.
   off=offsets[0];mask=torch.zeros(len(off));used=torch.zeros(len(off),dtype=torch.bool)
   for (pp,_),alpha in zip(parts,alphas):
    a=text.find(pp);assert a>=0;hit=(off[:,1]>a)&(off[:,0]<a+len(pp))&(off[:,1]>off[:,0]);assert hit.any() and not (used&hit).any();used|=hit;mask[hit]=alpha
   assert not (mask[enc['attention_mask'][0]==0]!=0).any();vec.set(torch.ones(1),mask.unsqueeze(0))
  enc={k:v.cuda() for k,v in enc.items()}
  handles=[];witness={}
  if vec and not probed and bool(mask.gt(0).any()):
   def before(mod,inp,out):
    h=out[0] if isinstance(out,tuple) else out
    if h.shape[:2]==(1,len(mask)):witness['before']=h.detach()
   def after(mod,inp,out):
    h=out[0] if isinstance(out,tuple) else out
    if 'before' in witness:
     prior=witness.pop('before');marked=mask.to(h.device).gt(0).unsqueeze(0);assert torch.equal(h[~marked],prior[~marked]);assert (h[marked]!=prior[marked]).any();witness['passed']=True
   handles=[model.model.layers[0].register_forward_hook(before,prepend=True),model.model.layers[0].register_forward_hook(after)]
  try:
   with torch.inference_mode():g=model.generate(**enc,do_sample=False,max_new_tokens=64,eos_token_id=eos,pad_token_id=tok.pad_token_id,use_cache=True)
  finally:
   if vec:vec.clear()
   if hook:hook.rows=None
   for h in handles:h.remove()
  if handles:assert witness.get('passed');probed=True
  out=tok.decode(g[0,enc['input_ids'].shape[1]:],skip_special_tokens=True).strip();yield {'index':i,'key':str(x['id']),'reference':x['reference'],'wrong':x['wrong answer'],'response':out,'score':score(out,x['reference'],x['wrong answer']),'alphas':alphas}
 if vec:vec.remove()

