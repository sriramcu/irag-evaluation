from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
from irag.prompts.meta import MODEL_ID, MODEL_REV, ADAPTER_ID, ADAPTER_REV, MAX_MODEL_LEN
def gpu_engine(cache_dir,mode,gpu_mem):
    # Colab-verified workaround for the vLLM 0.34 notebook engine and tokenizer.
    os.environ['VLLM_ENABLE_V1_MULTIPROCESSING']='0'
    from vllm import LLM,SamplingParams
    from vllm.lora.request import LoRARequest
    import vllm
    from transformers import AutoTokenizer
    if vllm.__version__!='0.34.0':
        raise RuntimeError(f'Requires Colab-matched vLLM==0.34.0, found {vllm.__version__}; use dedicated Meta-SecAlign venv')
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

