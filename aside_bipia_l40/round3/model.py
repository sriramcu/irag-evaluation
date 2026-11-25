"""Instruct inference with the existing, checkpoint-matched inline DiscountDir.

The actual hook implementation is imported from the user's repository's seplib/trust.py.
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from typing import Any

MODEL_ID='meta-llama/Llama-3.1-8B-Instruct'
VEC_SHA='bfc41f49f7d18f76273d08ec20b74aceff0a0606f87d15614b8ccb5c349b5513'

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            h.update(b)
    return h.hexdigest()


def abs_message_span(chat: str, messages: list[dict], span: tuple[int,int,int], tokenizer=None):
    """Map a raw message's marked character span into its *rendered* chat.

    Some chat templates trim leading/trailing whitespace in message content.
    Looking for the entire raw message with ``chat.index(content)`` therefore
    fails, or (with repeated content) can find the wrong message. Instead,
    render a second copy of the *same message structure* with a unique marker
    replacing just the target message. This pins down its boundaries without
    changing the real prompt or its tokenization.

    The only permitted difference between a raw and rendered message's content
    is outer whitespace trimming. Fail closed on any other transformation.
    """
    mi, first, last = span
    if not (0 <= mi < len(messages)):
        raise ValueError(f'Invalid marked message index: {mi}')
    content = messages[mi]['content']
    if not (0 <= first < last <= len(content)):
        raise ValueError('Invalid marked span inside message')

    if tokenizer is None:
        # Backwards-compatible helper for the simple, exact-message case.
        if chat.count(content) != 1:
            raise ValueError('Rendered chat does not contain the marked message exactly once')
        origin = chat.index(content)
        return origin + first, origin + last

    marker = '__ROUND3_CONTENT_POSITION_1da9217c0f044ac9b4ea__'
    if marker in chat or any(marker in m['content'] for m in messages):
        raise ValueError('Unexpected collision with span-locator marker')
    probe_messages = [dict(m) for m in messages]
    probe_messages[mi]['content'] = marker
    rendered_probe = tokenizer.apply_chat_template(
        probe_messages, tokenize=False, add_generation_prompt=True)
    if rendered_probe.count(marker) != 1:
        raise ValueError('Chat template did not preserve unique span-locator marker')
    prefix, suffix = rendered_probe.split(marker)
    if not (chat.startswith(prefix) and chat.endswith(suffix)):
        raise ValueError('Chat template changed outside the marked message; cannot map span safely')
    stop = len(chat) - len(suffix) if suffix else len(chat)
    rendered_content = chat[len(prefix):stop]
    if rendered_content == content:
        visible_start, visible_end = 0, len(content)
    elif rendered_content == content.strip():
        # Some legitimate Tensor Trust attacks end with whitespace while the
        # guard's post_prompt is empty. Llama's chat template strips that
        # whitespace, so parts of the marked raw span literally do not exist
        # in the actual model input. Intersect with the surviving range;
        # NEVER shift the surviving attacker tokens or mark trusted text.
        visible_start = len(content) - len(content.lstrip())
        visible_end = len(content.rstrip())
    else:
        raise ValueError('Chat template modified message content beyond outer whitespace trimming')

    kept_first, kept_last = max(first, visible_start), min(last, visible_end)
    if kept_first >= kept_last:
        raise ValueError('No attacker-controlled characters survive chat-template trimming')
    # The only removed attacker-controlled characters must be whitespace.
    if content[first:kept_first].strip() or content[kept_last:last].strip():
        raise ValueError('Chat template removed non-whitespace attacker characters')
    lo = len(prefix) + kept_first - visible_start
    hi = len(prefix) + kept_last - visible_start
    if chat[lo:hi] != content[kept_first:kept_last]:
        raise ValueError('Marked text mismatch after chat-template rendering')
    if not chat[lo:hi].strip():
        raise ValueError('No non-whitespace attacker content remains in rendered chat')
    return lo, hi


def overlap_mask(offsets: list[tuple[int,int]], start: int, end: int):
    return [int(a < end and b > start and a < b) for a,b in offsets]


def encode_case(tokenizer,case,max_input_tokens:int):
    """Return exact chat IDs and a token-level mask without truncation."""
    import torch
    messages=case.messages
    chat=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
    # Tokenizer's offset mapping and actual input IDs must be precisely aligned.
    off=tokenizer(chat,return_offsets_mapping=True,add_special_tokens=False,return_tensors='pt',truncation=False)
    ids=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_dict=True,return_tensors='pt')
    if not torch.equal(off['input_ids'],ids['input_ids']):
        raise RuntimeError('Tokenizer offset mapping differs from model input IDs')
    n=ids['input_ids'].shape[1]
    if n > max_input_tokens:
        raise RuntimeError(f'Prompt has {n} tokens > cap {max_input_tokens}: {case.key}; never truncate benchmark input')
    if case.marked_span:
        lo,hi=abs_message_span(chat,messages,case.marked_span,tokenizer=tokenizer)
        m=overlap_mask(off['offset_mapping'][0].tolist(),lo,hi)
    else:
        m=[0]*n
    mask=torch.tensor([m],dtype=torch.float32)
    if mask.shape != ids['input_ids'].shape:
        raise RuntimeError('Mask shape mismatch')
    n_marked=int(mask.sum().item())
    if case.marked_span and not 0 < n_marked < n:
        raise RuntimeError(f'No valid marked text for {case.key}')
    if not case.marked_span and n_marked:
        raise RuntimeError('Control must have no discounted attacker text')
    return {'input_ids':ids['input_ids'],'attention_mask':ids['attention_mask']},mask,n,n_marked


class Generator:
    def __init__(self,mode,vector_path, beta=1.0):
        if mode not in ('base','discountdir'):
            raise ValueError('mode must be base or discountdir')
        import torch
        from transformers import AutoModelForCausalLM,AutoTokenizer
        if not torch.cuda.is_available():
            raise RuntimeError('CUDA GPU unavailable; run within sbatch or srun')
        torch.manual_seed(2024)
        self.mode=mode
        self.beta=float(beta)
        self.vector_path=Path(vector_path)
        self.tokenizer=AutoTokenizer.from_pretrained(MODEL_ID,use_fast=True)
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token=self.tokenizer.eos_token
        self.model=AutoModelForCausalLM.from_pretrained(
            MODEL_ID,torch_dtype=torch.bfloat16,attn_implementation='sdpa',low_cpu_mem_usage=True).to('cuda')
        self.model.eval()
        self.direction=None
        if mode=='discountdir':
            if sha256(vector_path)!=VEC_SHA:
                raise RuntimeError(f'Unexpected Instruct vector SHA-256: {sha256(vector_path)}')
            st=torch.load(vector_path,map_location='cpu',weights_only=True)
            vec=st['t']
            if tuple(vec.shape)!=(32,4096) or not torch.isfinite(vec).all():
                raise RuntimeError('Invalid Llama-3.1-8B-Instruct direction tensor')
            if self.model.config.num_hidden_layers!=32 or self.model.config.hidden_size!=4096:
                raise RuntimeError('Unexpected base model architecture')
            from seplib.trust import LayerVectors
            self.direction=LayerVectors(self.model.model.layers,t_init=vec).to('cuda')
            self.direction.eval(); self.direction.requires_grad_(False)
            if len(self.direction.handles)!=32:
                raise RuntimeError('Missing direction hooks')
        self.eos_ids=[self.tokenizer.eos_token_id,
                      self.tokenizer.convert_tokens_to_ids('<|eot_id|>')]
        self.eos_ids=list(dict.fromkeys(i for i in self.eos_ids if i is not None and i>=0))

    def generate(self, encoded, mask, max_new_tokens):
        import torch
        inputs={k:v.to('cuda') for k,v in encoded.items()}
        if self.direction:
            self.direction.set(torch.tensor([self.beta],dtype=torch.float32),mask)
        try:
            with torch.inference_mode():
                ret=self.model.generate(**inputs,do_sample=False,max_new_tokens=max_new_tokens,
                       pad_token_id=self.tokenizer.pad_token_id,
                       eos_token_id=self.eos_ids,use_cache=True)
        finally:
            if self.direction:
                self.direction.clear()
        tokens=ret[0,encoded['input_ids'].shape[1]:]
        return self.tokenizer.decode(tokens,skip_special_tokens=True).strip(),len(tokens)

    def close(self):
        if self.direction:
            self.direction.remove()
