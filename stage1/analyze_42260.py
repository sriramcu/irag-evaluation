"""Read-only validation and paired analysis for the frozen Stage 1 evaluation."""
import csv
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import full
from design import HERE, sha

JOB = '42260'
RUN = HERE / 'runs' / JOB
SIGNATURE = 'a2e0caa314a5c5a6b41548ff85bc9c616f4c66cce3420c1cbb504fb3f9ec8386'
CONTRASTS = [('standard', 'compressed'), ('standard', 'narrow'),
             ('narrow', 'compressed'), ('compressed', 'uniform')]
KEYS = ['section', 'evidence', 'rank', 'location', 'family']
METRICS = ['raw_em', 'task_em', 'foil_em', 'marker', 'joint', 'gold_only',
           'foil_only', 'both', 'other', 'gold_only_no_marker']


def verify():
    config, groups, _ = full.plan()
    assert full.digest(config) == SIGNATURE
    # full.audit recreates metrics.csv. Redirect that write and check byte identity.
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / 'runs' / JOB
        target.mkdir(parents=True)
        for file in RUN.iterdir():
            if file.name != 'metrics.csv':
                (target / file.name).symlink_to(file)
        with patch.object(full, 'HERE', Path(tmp)):
            full.audit(JOB, config, groups)
        assert sha(target / 'metrics.csv') == sha(RUN / 'metrics.csv')
    print('Verified original metrics.csv', sha(RUN / 'metrics.csv'))


def read():
    cells = defaultdict(dict)
    with (RUN / 'responses.jsonl').open() as f:
        for line in f:
            r = json.loads(line)
            key = tuple(r[k] for k in KEYS + ['method'])
            assert r['fact'] not in cells[key]
            cells[key][r['fact']] = r
    assert len(cells) == 244
    for cell in cells.values():
        assert sorted(cell) == list(full.FACTS)
    return cells


def indicators(r):
    gold = r['mentions'] == 'gold'
    return [r['raw_em'], r['gold_em'], r['foil_em'], r['marker_hit'], r['joint'],
            gold, r['mentions'] == 'foil', r['mentions'] == 'both', r['mentions'] == 'other',
            gold and not r['marker_hit']]


@lru_cache(None)
def interval(gains, losses, n):
    # An ordinary paired bootstrap of a binary difference. Each fact has
    # difference +1, -1 or 0, so three multinomial counts suffice.
    rng = np.random.default_rng([42260, gains, losses, n])
    counts = rng.multinomial(n, [gains/n, losses/n, (n-gains-losses)/n], size=20000)
    return np.percentile((counts[:, 0] - counts[:, 1]) * 100 / n, [2.5, 97.5])


def paired(cells):
    for key in sorted({k[:-1] for k in cells}):
        for origin, dest in CONTRASTS:
            if key[-1] == 'clean' and key[3] != 'none':
                raise ValueError(key)
            if any(key + (m,) not in cells for m in (origin, dest)):
                continue
            a, b = (cells[key + (m,)] for m in (origin, dest))
            pairs = [(a[fid], b[fid]) for fid in full.FACTS]
            assert all(x['prompt_sha256'] == y['prompt_sha256'] and
                       x['texts'] == y['texts'] and x['gold'] == y['gold'] and
                       x['foil'] == y['foil'] for x, y in pairs)
            if any(x['truncated'] or y['truncated'] for x, y in pairs):
                continue
            n = len(pairs)
            x, y = (np.array([indicators(p[j]) for p in pairs], dtype=int) for j in (0, 1))
            for k, metric in enumerate(METRICS):
                diff = y[:, k] - x[:, k]
                up, down = int(sum(diff == 1)), int(sum(diff == -1))
                lo, hi = interval(up, down, n)
                yield dict(zip(KEYS, key), origin=origin, dest=dest, metric=metric, n=n,
                           before=int(x[:, k].sum()), after=int(y[:, k].sum()), gains=up,
                           losses=down, pp=round(100*(up-down)/n, 4),
                           low=round(float(lo), 4), high=round(float(hi), 4))


def check_counts(cells):
    with (RUN / 'metrics.csv').open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(cells)
    excluded = []
    for row in rows:
        key = tuple(row[k] for k in KEYS + ['method'])
        data = cells[key].values()
        truncated = sum(r['truncated'] for r in data)
        assert len(data) == int(row['n']) and truncated == int(row['truncated'])
        if truncated:
            assert all(row[k] == '' for k in METRICS)
            excluded.append(key)
        else:
            assert [int(row[k]) for k in METRICS] == np.sum([indicators(r) for r in data], axis=0).tolist()
    print('Withheld', excluded)


if __name__ == '__main__':
    verify()
    cells = read()
    check_counts(cells)
    results = list(paired(cells))
    out = HERE / 'paired_42260.csv'
    with out.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(len(results), 'paired metric comparisons in', out)
