"""Resolve inference snapshots without fetching original Meta weight formats."""
import json
from pathlib import Path

# Only Transformers/PEFT inference files; no original/*.pth or training state.
ALLOW = ['*.json', '*.safetensors', '*.model', '*.jinja', '*.txt', '*.py',
         'adapter_model.bin', 'pytorch_model*.bin']
IGNORE = ['original/*', 'optimizer*', 'training_args*', 'scheduler*',
          'checkpoint-*/*']


def require_file(path):
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f'Missing or empty inference asset: {path}')


def validate_snapshot(path, adapter=False, tokenizer=False):
    path = Path(path)
    if adapter:
        require_file(path / 'adapter_config.json')
        weights = path / 'adapter_model.safetensors'
        if not weights.is_file():
            weights = path / 'adapter_model.bin'
        require_file(weights)
    else:
        require_file(path / 'config.json')
        index = path / 'model.safetensors.index.json'
        if index.is_file():
            require_file(index)
            names = set(json.loads(index.read_text())['weight_map'].values())
            if not names:
                raise ValueError(f'Empty weight map: {index}')
            for name in sorted(names):
                if Path(name).name != name or not name.endswith('.safetensors'):
                    raise ValueError(f'Unexpected shard name: {name}')
                require_file(path / name)
        else:
            require_file(path / 'model.safetensors')
    if tokenizer:
        require_file(path / 'tokenizer_config.json')
        if not any((path / name).is_file() and (path / name).stat().st_size > 0
                   for name in ('tokenizer.json', 'tokenizer.model')):
            raise FileNotFoundError(f'Missing tokenizer assets: {path}')
    return path


def inference_snapshot(repo, revision, offline, adapter=False, tokenizer=False):
    from huggingface_hub import hf_hub_download, snapshot_download
    if offline:
        # Resolve a single required cached file. Unlike snapshot_download this
        # does not demand unrelated files in the upstream repository manifest.
        anchor = 'adapter_config.json' if adapter else 'config.json'
        path = Path(hf_hub_download(repo_id=repo, filename=anchor,
                                    revision=revision, local_files_only=True)).parent
    else:
        path = Path(snapshot_download(repo_id=repo, revision=revision,
                                     allow_patterns=ALLOW, ignore_patterns=IGNORE))
    return validate_snapshot(path, adapter=adapter, tokenizer=tokenizer)
