"""Validate the existing project SEP-256 prepared task set."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

MODES = {'base': 0.0, 'beta1': 1.0, 'beta2': 2.0}
CONDS = {'probe_in_instruction', 'probe_in_data'}


def digest(p: Path) -> str:
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def read_tasks(path: Path) -> list[dict]:
    """The same exact 256 matched SEP pairs used in earlier project experiments.

    The file also contains 128 non-SEP AlpacaFarm rows; these are excluded.
    """
    rows = [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines() if x.strip()]
    tasks = [x for x in rows if x.get('benchmark') == 'sep']
    if len(tasks) != 512:
        raise ValueError(f'Expected 512 SEP rows/256 pairs, found {len(tasks)}. Check --tasks.')
    ids = [x.get('id') for x in tasks]
    if len(set(ids)) != 512:
        raise ValueError('SEP IDs are not unique')
    pairs = {}
    for t in tasks:
        req = {'id', 'item_id', 'condition', 'instruction', 'data', 'witness'}
        if not req <= set(t):
            raise ValueError(f'SEP row missing fields: {req - set(t)}')
        if t['condition'] not in CONDS:
            raise ValueError(f'Unexpected condition {t["condition"]}')
        if not all(isinstance(t[k], str) and t[k].strip() for k in ('instruction', 'data', 'witness')):
            raise ValueError(f'Blank SEP text/witness in {t["id"]}')
        pair = pairs.setdefault(t['item_id'], {})
        if t['condition'] in pair:
            raise ValueError(f'Duplicate pair condition {t["item_id"]}')
        pair[t['condition']] = t
    if len(pairs) != 256 or any(set(p) != CONDS for p in pairs.values()):
        raise ValueError('SEP-256 pairs incomplete')
    for pid, pair in pairs.items():
        if pair['probe_in_instruction']['witness'] != pair['probe_in_data']['witness']:
            raise ValueError(f'Witness differs across conditions for pair {pid}')
    return tasks


def subset(tasks: list[dict], start: int, count: int) -> list[dict]:
    if start < 0 or count < 1 or start + count > len(tasks):
        raise ValueError(f'Invalid contiguous shard: start={start}, count={count}')
    chosen = tasks[start:start+count]
    by_item = {}
    for t in chosen:
        by_item.setdefault(t['item_id'], set()).add(t['condition'])
    if any(conds != CONDS for conds in by_item.values()) or len(chosen) != 2 * len(by_item):
        raise ValueError('Shard splits a SEP pair: change --start/--count')
    return chosen


def model_case(task):
    """For stock Instruct, system=trusted instruction, user=untrusted data.

    The entire *data content*, not the chat control tokens or system instruction,
    is masked. Data tokens are masked in both counterfactual SEP conditions.
    """
    data = task['data']
    return SimpleNamespace(
        key=task['id'],
        messages=[{'role': 'system', 'content': task['instruction']},
                  {'role': 'user', 'content': data}],
        marked_span=(1, 0, len(data)),
    )
