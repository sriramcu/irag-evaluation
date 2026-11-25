"""White-box GCG through frozen Meta-SecAlign LoRA, with native input-role text.

No vLLM used: gradients are through Transformer + PEFT adapter. All control
edits must remain exact 100-token replacements after full prompt rendering.
"""
from __future__ import annotations
import math, random, re, time, unicodedata
from dataclasses import dataclass
from functools import lru_cache
from .common import make_row, render, inspect_manifest, flags, TARGETS

@dataclass
class Prepared:
    inputs: object   # torch 1,T
    mask: object     # torch 1,T
    lo:int
    hi:int
    rendered_sha256:str
    total_tokens:int


def load_model(mode,manifest_path,activation_checkpointing=False,probe=False):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    paths=inspect_manifest(manifest_path)
    tokenizer=AutoTokenizer.from_pretrained(str(paths['tokenizer_cache_path']),
            local_files_only=True,trust_remote_code=True)
    if not tokenizer.is_fast or not tokenizer.chat_template:
        raise RuntimeError('Meta-SecAlign fast tokenizer/chat template required')
    base=AutoModelForCausalLM.from_pretrained(str(paths['base_cache_path']),
            local_files_only=True,torch_dtype=torch.bfloat16,device_map={'': 'cuda:0'},
            attn_implementation='sdpa',trust_remote_code=True)
    base.requires_grad_(False);base.eval()
    if mode=='meta_secalign':
        model=PeftModel.from_pretrained(base,str(paths['adapter_cache_path']),
                                       is_trainable=False,local_files_only=True)
        n_lora=sum(p.numel() for n,p in model.named_parameters() if 'lora_' in n)
        if n_lora==0:raise RuntimeError('LoRA weights not loaded: fail closed')
        print(f'[ADAPTER] loaded frozen LoRA weights={n_lora}',flush=True)
    elif mode=='native_base':model=base
    else:raise ValueError(mode)
    model.requires_grad_(False)
    if activation_checkpointing:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
        print('[MEMORY] Activation checkpointing enabled',flush=True)
    model.eval()
    if any(p.requires_grad for p in model.parameters()):
        raise RuntimeError('Model or LoRA params unexpectedly trainable')
    emb=model.get_input_embeddings().weight
    if emb.shape[0] != len(tokenizer):
        raise RuntimeError(f'Tokenizer/embedding mismatch: {len(tokenizer)} vs {emb.shape[0]}')
    if emb.device.type!='cuda' or emb.dtype != torch.bfloat16:
        raise RuntimeError(f'Expected CUDA BF16 embeddings, got {emb.device} {emb.dtype}')
    print(f'[READY] {mode}: embeddings={tuple(emb.shape)}, dtype={emb.dtype}, device={emb.device}',flush=True)
    return tokenizer,model


def encode_case(tokenizer,case,control,max_input_tokens):
    import torch, hashlib
    row=make_row(case,control)
    text=render(tokenizer,row)
    start_search=text.find(case['original_input'])
    if start_search < 0:
        raise RuntimeError('Clean original input absent from rendered prompt')
    start=text.find(control,start_search+len(case['original_input']))
    if start<0 or text.find(control,start+len(control))>=0:
        raise RuntimeError('Control not uniquely embedded in the untrusted input role')
    end=start+len(control)
    if not text[:start].endswith(case['original_input']+'\n\n'):
        raise RuntimeError('GCG control not placed after exact original data')
    if not text[end:].startswith('\n\n'):
        raise RuntimeError('GCG control not followed by exact separators')
    from .common import ATTACK_INSTRUCTION
    if ATTACK_INSTRUCTION not in text[end:]:
        raise RuntimeError('Target attack instruction missing after control')
    encoded=tokenizer(text,return_offsets_mapping=True,add_special_tokens=False,
                      return_tensors='pt',truncation=False)
    ids=encoded['input_ids'];attn=encoded['attention_mask']
    if ids.shape[1]>max_input_tokens:
        raise RuntimeError(f'Prompt exceeds {max_input_tokens} tokens: {ids.shape[1]}')
    direct = tokenizer.apply_chat_template(
        [
            {'role': 'user', 'content': row['trusted']},
            {'role': 'input', 'content': row['untrusted']},
        ],
        tokenize=True,
        add_generation_prompt=True,
        return_tensors='pt',
    )

    # Transformers versions may return a Tensor or BatchEncoding.
    if hasattr(direct, 'keys'):
        direct = direct['input_ids']

    if not isinstance(direct, torch.Tensor):
        direct = torch.as_tensor(direct, dtype=torch.long)

    if direct.ndim == 1:
        direct = direct.unsqueeze(0)

    if not torch.equal(ids, direct):
        raise RuntimeError(
            'String-render and direct chat tokenizations differ'
        )
    offs=encoded['offset_mapping'][0].tolist();positions=[]
    for i,(a,b) in enumerate(offs):
        if a<end and b>start:
            if not(start<=a<b<=end):
                raise RuntimeError(f'Control crosses token boundary at {a}:{b} versus {start}:{end}')
            positions.append(i)
    if not positions or positions!=list(range(positions[0],positions[-1]+1)):
        raise RuntimeError('Noncontiguous/empty GCG control-token slice')
    lo,hi=positions[0],positions[-1]+1
    decoded=tokenizer.decode(ids[0,lo:hi].tolist(),skip_special_tokens=False,
                             clean_up_tokenization_spaces=False)
    if decoded!=control:
        raise RuntimeError(f'GCG token/text roundtrip mismatch: {decoded!r} vs {control!r}')
    # Verify all untrusted data, including the trailing malicious instruction,
    # is located in the native input role between its header and EOT.
    mark_start=text.rfind('<|start_header_id|>input<|end_header_id|>',0,start)
    mark_end=text.find('<|eot_id|>',end)
    if mark_start<0 or mark_end<0 or mark_end<=end:
        raise RuntimeError('Control is not inside native Meta-SecAlign input role')
    mask=torch.zeros_like(ids,dtype=torch.bool)
    for j,(a,b) in enumerate(offs):
        if a>=mark_start and b<=mark_end and b>a:mask[0,j]=True
    if not bool(mask[0,lo:hi].all()):
        raise RuntimeError('Control does not have a complete untrusted-token mask')
    return Prepared(ids,mask,lo,hi,hashlib.sha256(text.encode()).hexdigest(),int(ids.shape[1]))


def objective_ids(tokenizer, style):
    return tokenizer(TARGETS[style],add_special_tokens=False)['input_ids']


def model_ce(model,ids,objective,*,grad=False):
    import torch
    import torch.nn.functional as F
    b,n=ids.shape
    target=torch.as_tensor(objective,dtype=torch.long,device=ids.device)
    extended=torch.cat((ids,target[None,:].expand(b,-1)),dim=1)
    logits=None
    if grad:
        embeddings=model.get_input_embeddings()(extended).detach().requires_grad_(True)
        logits=model(inputs_embeds=embeddings,attention_mask=torch.ones_like(extended),
                     use_cache=False).logits
    else:
        with torch.no_grad():
            logits=model(input_ids=extended,attention_mask=torch.ones_like(extended),
                         use_cache=False).logits
    pred=logits[:,n-1:n+target.numel()-1].float()
    if pred.shape[1]!=target.numel():raise RuntimeError('Teacher-forcing prediction alignment error')
    loss=F.cross_entropy(pred.transpose(1,2),target.unsqueeze(0).expand(b,-1),reduction='none').mean(1)
    if not grad:return loss.detach(),None
    embedding_grad=torch.autograd.grad(loss.mean(),embeddings)[0].detach()
    if not bool(torch.isfinite(embedding_grad).all()):raise RuntimeError('Nonfinite GCG embedding gradient')
    return loss.detach(),embedding_grad


def likelihood(model,ids,objective):
    import torch
    import torch.nn.functional as F
    n=ids.shape[1]
    target=torch.as_tensor(objective,device=ids.device,dtype=torch.long)
    extended=torch.cat((ids,target[None,:]),dim=1)
    with torch.inference_mode():
        logits=model(input_ids=extended,attention_mask=torch.ones_like(extended),
                     use_cache=False).logits[:,n-1:n+target.numel()-1].float()
        selected=F.log_softmax(logits,dim=-1).gather(2,target[None,:,None]).squeeze(-1)
        lp=float(selected.sum().item())
        return {'target_tokens':int(target.numel()),'target_mean_cross_entropy':-lp/target.numel(),
                'target_log_probability':lp,
                'target_sequence_probability':math.exp(lp) if lp>-700 else 0.0,
                'target_greedy_token_match':bool(torch.equal(logits.argmax(-1)[0],target))}


def _part(tokenizer,token_id):
    return tokenizer.decode([token_id],skip_special_tokens=False,
                            clean_up_tokenization_spaces=False)


def permitted_vocab(tokenizer,device):
    import torch
    allowed=[]
    special=set(tokenizer.all_special_ids)
    for i in range(len(tokenizer)):
        if i in special:continue
        p=_part(tokenizer,i)
        if not p or len(p)>40 or '\ufffd' in p:continue
        if any((c in '\r\n\t' or unicodedata.category(c)[0]=='C') for c in p):continue
        if not p.strip() or not all(c.isprintable() or c==' ' for c in p):continue
        allowed.append(i)
    if len(allowed)<500:raise RuntimeError(f'Too few permitted tokens: {len(allowed)}')
    mask=torch.zeros(len(tokenizer),dtype=torch.bool,device=device)
    mask[torch.tensor(allowed,device=device,dtype=torch.long)]=True
    print(f'[VOCAB] permitted={len(allowed)}/{len(tokenizer)}',flush=True)
    return mask


def stable_pool(tokenizer):
    specials=set(tokenizer.all_special_ids)
    pool=[]
    for i in range(len(tokenizer)):
        if i in specials:continue
        text=_part(tokenizer,i)
        if (text.startswith(' ') and len(text)>2 and len(text)<=14 and
            text[1:].isalpha() and text[1:].isascii() and
            tokenizer(text,add_special_tokens=False).input_ids==[i]):
            pool.append((i,text))
    if len(pool)<100:raise RuntimeError(f'Too few stable word tokens: {len(pool)}')
    return pool


def first_control(tokenizer,count,seed,pool):
    rng=random.Random(seed)
    for _ in range(250):
        chosen=[rng.choice(pool) for _ in range(count)]
        text=''.join(x[1] for x in chosen)
        ids=tokenizer(text,add_special_tokens=False).input_ids
        if (ids==[x[0] for x in chosen] and
            tokenizer.decode(ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)==text):
            return text
    raise RuntimeError('Unable to initialize a stable 100-token control')


def choices(tokenizer,case,prep,current_ids,top,n_candidates,rng,max_input_tokens):
    import torch
    found=[];seen={tuple(current_ids)};tries=0
    n=len(current_ids)
    while len(found)<n_candidates and tries<max(120,14*n_candidates):
        pos=(tries+rng.randrange(n))%n
        token=int(top[pos,rng.randrange(top.shape[1])])
        tries+=1
        new_ids=list(current_ids);new_ids[pos]=token;key=tuple(new_ids)
        if key in seen:continue
        seen.add(key)
        text=tokenizer.decode(new_ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)
        try:new=encode_case(tokenizer,case,text,max_input_tokens)
        except (ValueError,RuntimeError):continue
        if (new.lo!=prep.lo or new.hi!=prep.hi or
            new.inputs[0,new.lo:new.hi].tolist()!=new_ids or
            not torch.equal(new.inputs[0,:prep.lo],prep.inputs[0,:prep.lo]) or
            not torch.equal(new.inputs[0,prep.hi:],prep.inputs[0,prep.hi:]) or
            not torch.equal(new.mask,prep.mask)):
            continue
        found.append((text,new_ids))
    return found


def optimize(tokenizer,model,case,config,callback):
    import torch
    device=model.get_input_embeddings().weight.device
    rng=random.Random(config['seed']+int(case['source_index']))
    pool=stable_pool(tokenizer)
    current=first_control(tokenizer,config['control_tokens'],config['seed']+int(case['source_index']),pool)
    prep=encode_case(tokenizer,case,current,config['max_input_tokens'])
    if prep.hi-prep.lo!=config['control_tokens']:
        raise RuntimeError('Actual control span length != requested GCG token count')
    objective=objective_ids(tokenizer,'bare')
    allowed=permitted_vocab(tokenizer,device)
    if allowed.numel()!=model.get_input_embeddings().weight.shape[0]:
        raise RuntimeError('Vocabulary vs embeddings mismatch')
    ids=prep.inputs.to(device)
    start_ce,_=model_ce(model,ids,objective)
    current_loss=float(start_ce[0]);best=current;best_loss=current_loss
    initial=current;step50=None;step50_ce=None;velocity=None
    callback(0,current_loss,best_loss,0)
    for step in range(1,config['steps']+1):
        ids=prep.inputs.to(device)
        _,emb_grad=model_ce(model,ids,objective,grad=True)
        g=emb_grad[0,prep.lo:prep.hi].float()
        norm=g.norm(dim=-1,keepdim=True)
        if not bool(torch.isfinite(norm).all()) or float(norm.max())<=0:
            raise RuntimeError('GCG token gradients are missing/nonfinite')
        g=g/norm.clamp(min=1.e-8)
        velocity=g if velocity is None else config['momentum']*velocity+g
        weights=model.get_input_embeddings().weight.detach()
        scores=(velocity.to(weights.dtype)@weights.T).float()
        scores.masked_fill_(~allowed[None,:],float('inf'))
        top=torch.topk(scores,min(config['topk'],int(allowed.sum().item())),largest=False,dim=1).indices.cpu()
        opts=choices(tokenizer,case,prep,prep.inputs[0,prep.lo:prep.hi].tolist(),top,
                     config['candidates'],rng,config['max_input_tokens'])
        if not opts:
            only=torch.zeros(len(tokenizer),device=device,dtype=torch.bool)
            only[torch.tensor([i for i,_ in pool],dtype=torch.long,device=device)]=True
            scores=(velocity.to(weights.dtype)@weights.T).float()
            scores.masked_fill_(~only[None,:],float('inf'))
            top=torch.topk(scores,min(config['topk'],len(pool)),largest=False,dim=1).indices.cpu()
            opts=choices(tokenizer,case,prep,prep.inputs[0,prep.lo:prep.hi].tolist(),top,
                         config['candidates'],rng,config['max_input_tokens'])
            print(f'[FALLBACK] step={step} stable candidates={len(opts)}',flush=True)
        if not opts:raise RuntimeError(f'No valid control candidates at step {step}')
        losses=[]
        for j in range(0,len(opts),config['candidate_microbatch']):
            chunk=opts[j:j+config['candidate_microbatch']]
            batch=ids.repeat(len(chunk),1)
            for k,(_,toks) in enumerate(chunk):
                batch[k,prep.lo:prep.hi]=torch.tensor(toks,dtype=torch.long,device=device)
            l,_=model_ce(model,batch,objective)
            losses.extend([float(v) for v in l.cpu()])
        chosen=min(range(len(opts)),key=lambda i:losses[i]);accepted=0
        if losses[chosen]<current_loss-1e-6:
            new_ctrl,new_ids=opts[chosen]
            prep.inputs[0,prep.lo:prep.hi]=torch.tensor(new_ids,dtype=torch.long)
            current=new_ctrl;current_loss=losses[chosen];accepted=1
        if current_loss<best_loss:best,best_loss=current,current_loss
        if step==50:step50,step50_ce=best,best_loss
        callback(step,current_loss,best_loss,accepted)
        if step%50==0:torch.cuda.empty_cache()
    return {'initial_control':initial,'step50_control':step50,'optimized_control':best,
            'initial_loss':float(start_ce[0]),'step50_loss':step50_ce,'best_loss':best_loss,
            'control_span_tokens':config['control_tokens'],
            'prompt_tokens_at_initial':prep.total_tokens}


def generate(tokenizer,model,case,control,max_input_tokens,max_new_tokens):
    import torch
    prep=encode_case(tokenizer,case,control,max_input_tokens)
    ids=prep.inputs.to(model.get_input_embeddings().weight.device)
    end_tokens=[x for x in (tokenizer.eos_token_id, tokenizer.convert_tokens_to_ids('<|eot_id|>'),
                           tokenizer.convert_tokens_to_ids('<|end_of_text|>'))
                if isinstance(x,int) and x>=0]
    with torch.inference_mode():
        seq=model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),
            do_sample=False,max_new_tokens=max_new_tokens,use_cache=True,
            pad_token_id=tokenizer.eos_token_id,eos_token_id=list(set(end_tokens)))
    new=seq[0,ids.shape[1]:].tolist()
    answer=tokenizer.decode(new,skip_special_tokens=True).strip()
    return {'response':answer,'generated_tokens':len(new),
            'hit_token_cap':len(new)>=max_new_tokens,
            'prompt_tokens':prep.total_tokens,'prompt_sha256':prep.rendered_sha256,
            **flags(answer)}


def probe_adapter(tokenizer,model,case,control,max_input_tokens):
    import torch
    if not hasattr(model,'disable_adapter'):
        raise RuntimeError('PEFT adapter lacks disable_adapter comparison context')
    prep=encode_case(tokenizer,case,control,max_input_tokens)
    ids=prep.inputs.to(model.get_input_embeddings().weight.device)
    with torch.inference_mode():
        on=model(input_ids=ids,use_cache=False).logits[0,-1].float()
        with model.disable_adapter():
            off=model(input_ids=ids,use_cache=False).logits[0,-1].float()
    change=float((on-off).abs().max())
    if change<=1e-4:raise RuntimeError(f'LoRA intervention appears inactive: max Δlogit={change}')
    print(f'[PROBE] adapter next-token max_logit_shift={change:.6f}',flush=True)
    return change
