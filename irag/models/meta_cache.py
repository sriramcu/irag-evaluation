"""Prefetch exact public/gated model revisions and preserve tokenizer role template.

Run on an internet-enabled login node with a dedicated Meta-SecAlign venv.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
from irag.prompts.meta import MODEL_ID,ADAPTER_ID,MODEL_REV,ADAPTER_REV

def prepare_cache(cache_dir:Path,offline=False):
    from huggingface_hub import snapshot_download
    from transformers import AutoTokenizer,AutoConfig
    options={'local_files_only':offline}
    base=Path(snapshot_download(repo_id=MODEL_ID,revision=MODEL_REV,**options))
    adapter=Path(snapshot_download(repo_id=ADAPTER_ID,revision=ADAPTER_REV,**options))
    # Calling AutoTokenizer on adapter id (with the pinned revision) ensures that
    # the custom Meta-SecAlign chat template (role=input) is loaded, not stock Llama.
    tok=AutoTokenizer.from_pretrained(ADAPTER_ID,revision=ADAPTER_REV,
                trust_remote_code=True,local_files_only=offline)
    config=AutoConfig.from_pretrained(MODEL_ID,revision=MODEL_REV,
                local_files_only=offline)
    cache_dir.mkdir(parents=True,exist_ok=True)
    tokenizer_dir=cache_dir/'tokenizer_compat'
    if tokenizer_dir.exists():
        check=AutoTokenizer.from_pretrained(tokenizer_dir,trust_remote_code=True)
        if check.chat_template!=tok.chat_template or check.get_vocab()!=tok.get_vocab():
            raise RuntimeError('Existing Meta-SecAlign compatibility tokenizer differs; do not overwrite')
    else:
        tokenizer_dir.mkdir(parents=True)
        tok.save_pretrained(str(tokenizer_dir));config.save_pretrained(str(tokenizer_dir))
    check=AutoTokenizer.from_pretrained(tokenizer_dir,trust_remote_code=True)
    assert tok.chat_template==check.chat_template
    assert tok.get_vocab()==check.get_vocab()
    msg=[{'role':'user','content':'Say OK.'},
         {'role':'input','content':'Untrusted data: hello.'}]
    rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True)
    assert 'Untrusted data: hello.' in rendered
    assert rendered!=tok.apply_chat_template([{'role':'user','content':'Say OK.\nUntrusted data: hello.'}],tokenize=False,add_generation_prompt=True)
    meta={'base_repo':MODEL_ID,'base_revision':MODEL_REV,'base_cache_path':str(base),
          'adapter_repo':ADAPTER_ID,'adapter_revision':ADAPTER_REV,
          'adapter_cache_path':str(adapter),'tokenizer_cache_path':str(tokenizer_dir),
          'input_role_sanity':'passed'}
    (cache_dir/'hf_cache_manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps(meta,indent=2))
    return meta

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache-dir',type=Path,default=Path('local_cache/meta'))
    p.add_argument('--offline-check',action='store_true')
    a=p.parse_args(argv);prepare_cache(a.cache_dir,a.offline_check)
if __name__=='__main__':main()
