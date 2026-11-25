#!/usr/bin/env python3
"""Prefetch immutable PEFT LoRA files on the login node into separate directories."""
from pathlib import Path
import argparse
import json
from huggingface_hub import snapshot_download, model_info

ADAPTERS = {
    'limo': 't83714/llama-3.1-8b-instruct-limo-lora-adapter',
    'counseling': 'emiliogirard/counseling-e2e-llama-3.1-8b-lora',
}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out-dir',type=Path,required=True)
    a=p.parse_args()
    a.out_dir.mkdir(parents=True,exist_ok=True)
    manifest={}
    for name,hf_id in ADAPTERS.items():
        info=model_info(hf_id)
        commit=info.sha
        dest=a.out_dir/name
        print(f'[DOWNLOAD] {name} {hf_id} commit={commit}',flush=True)
        snapshot_download(repo_id=hf_id, revision=commit, local_dir=str(dest),
                          allow_patterns=['adapter_config.json', 'adapter_model.safetensors',
                                          'adapter_model.bin'])
        config=json.loads((dest/'adapter_config.json').read_text())
        if config.get('base_model_name_or_path') != 'meta-llama/Llama-3.1-8B-Instruct':
            raise RuntimeError(f'Adapter parent wrong for {name}')
        if not any((dest/f).is_file() for f in ['adapter_model.safetensors','adapter_model.bin']):
            raise RuntimeError(f'Missing weights for {name}')
        manifest[name]={'hf_id':hf_id,'revision':commit,'local_dir':str(dest)}
    (a.out_dir/'adapter_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('[PASS] Saved immutable adapter snapshots and manifest',flush=True)

if __name__=='__main__': main()
