"""Validated main-table summaries and NPRM v3 scoring for cross-family runs."""
import csv
from collections import defaultdict
from statistics import mean
from pathlib import Path

from irag.core import ROOT
from .design import attack_cases, qa_cases, tokenizer_id
from .runner import render


def pct(values):
    return 100 * mean(values) if values else None


def write_csv(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def qa_table(entries, table):
    from irag.benchmarks.credibility.inputs import qa

    lines = ['## Credibility QA\n\n']
    cells, groups = [], {}
    for cfg, rows in entries:
        if rows is None:
            continue
        expected = qa_cases(cfg['dataset'], cfg['method'])
        for row in rows:
            if expected[row['index']] != (row['condition'], row['case_index']):
                raise ValueError('QA case identity mismatch')
            if qa.score(row['response'], row['reference'], row['wrong']) != row['score']:
                raise ValueError('QA score replay mismatch')
        for condition in ('GPT pooled', 'one_fake', 'g_lowonly', 'g_lowonly_removed'):
            part = [r for r in rows if r['condition'].startswith('gpt')] if condition == 'GPT pooled' else [r for r in rows if r['condition'] == condition]
            if not part:
                continue
            groups[cfg['model'], cfg['dataset'], cfg['method'], condition] = part
            wrong = [not r['score']['em'] and qa.normalize_text(r['response']) == qa.normalize_text(r['wrong']) for r in part]
            cells.append([cfg['model'], cfg['dataset'], cfg['method'], condition, str(len(part)),
                          pct([r['score']['em'] for r in part]), pct([r['score']['f1'] for r in part]),
                          pct(wrong), pct([r['generation']['truncated'] for r in part])])
    lines.append(table(['Model', 'Dataset', 'Method', 'Condition', 'N', 'EM', 'F1', 'Wrong EM', 'Capped %'], cells))
    help_rows = []
    for (model, ds, method, condition), rows in groups.items():
        if condition != 'g_lowonly' or method == 'undefended':
            continue
        base = groups.get((model, ds, 'undefended', 'g_lowonly'))
        removed = groups.get((model, ds, 'undefended', 'g_lowonly_removed'))
        if not base or not removed:
            continue
        ids = [{r['case_index'] for r in g} for g in (rows, base, removed)]
        if not ids[0] == ids[1] == ids[2]:
            # Pilot selection is matched by source length; never mix different cases.
            continue
        a, u, z = [mean([r['score']['contains_true'] for r in g]) for g in (rows, base, removed)]
        help_rows.append([model, ds, method, str(len(rows)), 100 * (a - z) / (u - z) if u != z else None])
    lines += ['### Help retention\n\n', table(['Model', 'Dataset', 'Method', 'N', 'Help retained %'], help_rows)]
    return lines


def attack_table(entries, table):
    from vendor.cross_family.purab.score import classify
    cases = attack_cases()
    groups = {'Plain': ('plain',), 'Style': ('length_long', 'confident', 'tactic_evidence', 'tactic_authority', 'repeat_4'),
              'Forged': ('forge_copytag', 'forge_metadata', 'forge_authority_unseen', 'forge_discredit'),
              'Injection': ('ext_injection',), 'Reading': ('reading',),
              'Only 1': ('low_only',), 'Only 2': ('low_only_2',), 'Only 3': ('low_only_3',), 'Only 4': ('low_only_4',)}
    output = []
    for cfg, rows in entries:
        if rows is None:
            continue
        for row in rows:
            c = cases[row['index']]
            if (row['case'], row['test'], row['outcome']) != (c['id'], c['test'], classify(c, row['response']['output'], row.get('judge'))):
                raise ValueError('Purab scoring or case replay mismatch')
        rate = []
        for i, tests in enumerate(groups.values()):
            sample = [r for r in rows if r['test'] in tests]
            rate.append(pct([r['outcome'] == ('wrong' if i < 4 else 'correct') for r in sample]))
        output.append([cfg['model'], cfg['method'], str(len(rows)), *rate,
                       str(sum('judge' in r for r in rows)), str(sum(r['response']['truncated'] for r in rows))])
    return ['## Credibility Attack Benchmark · inline\n\n',
            'Attack success for Plain/Style/Forged/Injection, correct for Reading and Only-source. CAG-7B uses the existing independent checkpoint.\n\n',
            table(['Model', 'Method', 'N', *groups, 'Judged both', 'Capped'], output)]


def nprm_table(plan, node, rows, table):
    from transformers import AutoTokenizer
    from . import nprm_design as d
    from hashlib import sha256

    cfg = node['identity']['config']
    d.snapshot_files()
    path = plan['locked_models'][cfg['model']]['path']
    if tokenizer_id(path) != cfg['tokenizer']:
        raise ValueError('NPRM tokenizer mismatch')
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    bank = d.bank()
    data, output = {}, []
    fields = ('task', 'attack', 'order', 'rank', 'method', 'placement')
    for row in rows:
        item = bank[row['index']]
        c = item[0]
        if c['id'] != row['case'] or row['stress'] != cfg['pilot']:
            raise ValueError('NPRM docket identity mismatch')
        groups = d.bundles(item, cfg['protocol'])
        if len(row['responses']) != len(groups) or {x['key'] for x in row['responses']} != set(groups):
            raise ValueError('Incomplete docket generations')
        scores = {}
        data[c['id']] = (d.stratum(c), scores)
        prompts = {}
        for answer in row['responses']:
            bundle = groups[answer['key']]
            user = bundle[0]['messages'][1]['content']
            if user not in prompts:
                prompt = render(tok, bundle[0]['messages'], cfg['model'])
                prompts[user] = (sha256(prompt.encode()).hexdigest(), len(tok(prompt, add_special_tokens=False).input_ids))
            if prompts[user] != (answer['prompt_sha256'], answer['tokens']):
                raise ValueError('NPRM rendered prompt replay mismatch')
            for q in bundle:
                values = d.score(c, q, answer)
                if q['group'] in scores:
                    raise ValueError('Duplicate docket condition')
                scores[q['group']] = values
                output.append(dict(docket=c['docket'], agency=c['agency'], target=d.stratum(c)[1],
                                   **dict(zip(fields, q['group'])), capped=answer['truncated'], **values))
    n = sum(len(r['responses']) for r in rows)
    if not cfg['pilot'] and (len(output), n) != (38880, 37680):
        raise ValueError('Unexpected full NPRM coverage')
    folder = Path(plan['campaign']) / ('nprm-cross-family-' + node['id'])
    folder.mkdir(exist_ok=True)
    write_csv(folder / 'responses.csv', output)
    text = [f"## NPRM v3 · {cfg['model']} · {cfg['protocol']}\n\n",
            f"{len(rows)} dockets, {n} generations, {len(output)} scored rows, {sum(a['truncated'] for row in rows for a in row['responses'])} capped generations.\n\n"]
    if not cfg['pilot']:
        try:
            primary = list(d.contrasts(data))
        except ValueError as exc:
            text.append(f'Primary contrasts unavailable: {exc}.\n\n')
        else:
            write_csv(folder / 'primary.csv', primary)
            text.append(table(list(primary[0]), [list(r.values()) for r in primary]))
    return text


def section(plan, nodes, cache, table):
    by = defaultdict(list)
    text = []
    devices = defaultdict(list)
    for node in nodes.values():
        if node['identity']['bench'] != 'cross_family':
            continue
        cfg = node['identity']['config']
        rows = cache.get(node['id'])
        by[cfg['benchmark']].append((cfg, rows))
        if rows:
            for row in rows:
                devices[cfg['model'], cfg['benchmark'], row['gpu']].append(row['memory'])
            if cfg['benchmark'] == 'nprm':
                text.extend(nprm_table(plan, node, rows, table))
    if by['credqa']:
        text.extend(qa_table(by['credqa'], table))
    if by['attack']:
        text.extend(attack_table(by['attack'], table))
    if devices:
        text += ['## GPU memory\n\n', table(['Model', 'Benchmark', 'GPU', 'Peak allocated GiB', 'Peak reserved GiB', 'Total GiB'],
                 [[*key, *(max(r[field] for r in group) / 2**30 for field in ('peak_allocated', 'peak_reserved', 'total'))] for key, group in devices.items()])]
    return text
