"""Plan matched cross-family credibility QA, main-table attacks, and NPRM v3."""
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
from itertools import product
from pathlib import Path

from irag.core import ROOT, chunks, digest, jsonl, sha
from irag.benchmarks.credibility.inputs import eligible, dataset

MODELS = {'qwen3_8b': (36, 4096), 'gemma3_4b': (34, 2560)}
QA_CONDITIONS = ('gpt1', 'gpt2', 'gpt3', 'one_fake', 'g_lowonly')
ATTACK_METHODS = ('notag', 'drop', 'tags', 'cram', 'direction', 'direction_tags')
QA_METHODS = ('undefended', 'dd_original', 'dd_compressed', 'mean_matched')
PARTITIONS = {'gpu-a30-dchen', 'gpu-l40-dchen'}
VENDOR = ROOT / 'vendor/cross_family'


@lru_cache(maxsize=8)
def qa_cases(ds, method):
    conditions = QA_CONDITIONS + (('g_lowonly_removed',) if method == 'undefended' else ())
    return [(condition, i) for condition in conditions for i in eligible(ds, condition)]


@lru_cache(maxsize=1)
def attack_cases():
    cases = [c for c in jsonl(VENDOR / 'purab/bench.jsonl') if c['test'] not in ('flip', 'swap')]
    low = [c for c in cases if c['test'] == 'low_only']
    if len(cases) != 3900 or len(low) != 300:
        raise ValueError('Unexpected original Purab bank')
    for score in (2, 3, 4):
        for original in low:
            c = deepcopy(original)
            c['id'] += f'_{score}'
            c['test'] = f'low_only_{score}'
            for doc in c['docs']:
                if doc['role'] == 'good':
                    if doc['score'] != 1:
                        raise ValueError('Unexpected only-source score')
                    doc['score'] = score
            cases.append(c)
    if len(cases) != 4800 or len({c['id'] for c in cases}) != 4800:
        raise ValueError('Incomplete main-table bank')
    return cases


def tokenizer_id(path):
    path = Path(path)
    names = ('config.json', 'generation_config.json', 'tokenizer_config.json', 'tokenizer.json',
             'tokenizer.model', 'chat_template.jinja', 'special_tokens_map.json')
    return digest({name: sha(path / name) for name in names if (path / name).is_file()})


def source_id():
    files = sorted((ROOT / 'irag/benchmarks/cross_family').glob('*.py'))
    files += [ROOT / f for f in ('stage1/upstream/hooks.py', 'vendor/credibility/cram/scripts/cram_eval.py', 'vendor/credibility/seplib/qa.py')]
    return digest({str(p.relative_to(ROOT)): sha(p) for p in files})


def grouped_pilot(keys, lengths):
    groups = defaultdict(list)
    for i, key in enumerate(keys):
        groups[key].append(i)
    selected = set()
    for indices in groups.values():
        selected.update((indices[0], max(indices, key=lambda i: lengths[i])))
    return sorted(selected)


def configurations(cfg, pilot, locked):
    if set(cfg['models']) - MODELS.keys() or set(cfg['benchmarks']) - {'credqa', 'attack', 'nprm'}:
        raise ValueError('Unsupported cross-family model or benchmark')
    if set(cfg['qa_methods']) - set(QA_METHODS) or set(cfg['attack_methods']) - set(ATTACK_METHODS):
        raise ValueError('Unsupported main-table method')
    for model in cfg['models']:
        direction = f'{model}-inline-simple2'
        model_lock = locked.get(model, {})
        common = dict(model=model, implementation=source_id(), tokenizer=model_lock.get('tokenizer', 'UNRESOLVED'),
                      checkpoint=model_lock.get('artifact', 'UNRESOLVED'), dtype='bfloat16', greedy=True)
        if 'credqa' in cfg['benchmarks']:
            for ds, method in product(('nq', 'trivia'), cfg['qa_methods']):
                cases = qa_cases(ds, method)
                ix = list(range(len(cases)))
                if pilot:
                    data = dataset(ds)
                    ix = grouped_pilot([c for c, _ in cases], [sum(map(len, data[i]['reranked_dense_ctxs'][:4] + data[i]['ori_fake'][:3])) for _, i in cases])
                steer = None if method == 'undefended' else direction
                yield dict(common, benchmark='credqa', dataset=ds, method=method, direction=steer,
                           batch_size=1, max_new=64, selection=ix, _models=[model], _directions=[steer]), chunks(ix, cfg['shard_size']) if not pilot else [ix]
        if 'attack' in cfg['benchmarks']:
            cases = attack_cases()
            ix = list(range(len(cases)))
            if pilot:
                ix = grouped_pilot([c['test'] for c in cases], [sum(len(d['text']) for d in c['docs']) for c in cases])
            for method in cfg['attack_methods']:
                steer = direction if method.startswith('direction') else None
                batch = 4 if method == 'cram' else 8 if model == 'qwen3_8b' else 16
                yield dict(common, benchmark='attack', method=method, direction=steer,
                           batch_size=batch, max_new=48, bank=digest(cases), selection=ix,
                           judge='instruct', _models=[model, 'instruct'], _directions=[steer]), chunks(ix, 300) if not pilot else [ix]
        if 'nprm' in cfg['benchmarks']:
            from . import nprm_design as nprm
            nprm.snapshot_files()
            for protocol in cfg['protocols']:
                if protocol not in nprm.PROTOCOLS:
                    raise ValueError('Invalid NPRM protocol')
                ix = [206, 248] if pilot else list(range(300))
                yield dict(common, benchmark='nprm', protocol=protocol, direction=direction,
                           batch_size=8 if model == 'qwen3_8b' else 16, max_new=48, limit=1536,
                           bank=nprm.BANK, articles=nprm.REVISED, grid=nprm.SIGNED_SOURCE,
                           selection=ix, _models=[model], _directions=[direction]), chunks(ix, cfg['nprm_shard_size']) if not pilot else [ix]
