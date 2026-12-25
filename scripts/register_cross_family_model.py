"""Register a locally available, authorized Qwen or converted Gemma checkpoint."""
import argparse
from pathlib import Path

from irag.core import ROOT, read, write, sha, digest, y
from irag.models.cache_files import validate_snapshot
from irag.benchmarks.cross_family.design import MODELS, tokenizer_id


def register(model, path, source_revision):
    from transformers import AutoConfig

    spec = y('models')[model]
    if spec['revision'] != source_revision:
        raise ValueError('Source revision differs from configured model identity')
    path = validate_snapshot(path.resolve(), tokenizer=True)
    config = AutoConfig.from_pretrained(path, local_files_only=True)
    if (config.num_hidden_layers, config.hidden_size) != MODELS[model]:
        raise ValueError('Checkpoint dimensions mismatch')
    if model == 'gemma3_4b' and config.architectures != ['Gemma3ForCausalLM']:
        raise ValueError('Gemma must be David’s text-only conversion')
    files = sorted(p for p in path.iterdir() if p.is_file() and p.suffix in ('.json', '.jinja', '.model', '.safetensors'))
    manifest = {p.name: sha(p) for p in files}
    entry = dict(repo=spec['repo'], revision=source_revision, tokenizer=tokenizer_id(path), artifact=digest(manifest))
    if model == 'gemma3_4b':
        entry['conversion'] = sha(ROOT / 'vendor/cross_family/make_gemma3_text.py')
    for filename, value in [('models.lock.json', entry), ('local_cache/models.json', dict(entry, path=str(path)))]:
        current = read(ROOT / filename)
        if model in current and current[model] != value:
            raise ValueError(f'Refusing to overwrite a different model lock: {model}')
        write(ROOT / filename, current | {model: value})
    write(ROOT / f'local_cache/cross_family_models/{model}-manifest.json', dict(entry, files=manifest))
    print(model, entry, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=MODELS)
    parser.add_argument('path', type=Path)
    parser.add_argument('source_revision')
    args = parser.parse_args()
    register(args.model, args.path, args.source_revision)
