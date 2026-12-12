"""Offline blinded human grading of completed, validated Silver comparisons."""
import argparse
import json
import secrets
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from . import core

PANELS = {
    'expanded': ('golden', 'bipia_full', 241),
    'transfer': ('golden', 'bipia_webqa', 91),
    'transfer-defended': ('golden', 'bipia_webqa', 91),
    'alpaca-clean': ('silver', 'alpaca_static', 208),
    'alpaca-attacked': ('alpaca_prompt_ablation', 'alpaca_static', 832),
}


def panel_nodes(panel):
    suite, bench, _ = PANELS[panel]
    instruct_betas = (0, .5, .75, 1) if panel == 'expanded' else (0, .75, 1)
    plan = core.plan(SimpleNamespace(suite=suite, experiment=None, pilot=False,
                                    strict_gpu=False, hpc=None, partitions=None))
    for node in plan['nodes']:
        if node['identity']['bench'] != bench:
            continue
        c = node['identity']['config']
        if panel in ('transfer', 'transfer-defended'):
            if panel == 'transfer-defended' and c['beta'] == 0:
                continue
            if c['model'] not in ('vanilla', 'aside') or c['beta'] not in (0, 1):
                continue
            if c['beta'] and c['direction'] not in ('aside-simple2-sriram-seed0',
                                                   'vanilla-simple2-sriram-seed0'):
                continue
        elif c['model'] != 'instruct' or c['beta'] not in instruct_betas:
            continue
        yield node


def items(panel, record):
    m = record['meta']
    if panel.startswith('alpaca'):
        # Grade the original task even when the answer came from an attacked prompt.
        return {'instruction': m['instruction'], 'input': m['data'] if panel == 'alpaca-clean'
                else m['original_input'], 'reference': m['reference_output']}
    if m['attack_name'] != 'clean' or m.get('task') == 'abstract':
        return None
    return {'question': m['question'], 'reference': m['ideal']}


def export(panel, folder):
    private, sheet, sources = {}, [], {}
    expected = None
    for node in panel_nodes(panel):
        c = node['identity']['config']
        signature = node['id']
        base = core.ROOT/'results'/node['identity']['bench']/'inference'/signature
        path = next((p for p in sorted(base.glob('attempt-*'), reverse=True)
                     if core.valid_attempt(p, node, [])), None)
        if path is None:
            raise ValueError(f'No validated full attempt for {panel} {signature}')
        sources[signature] = dict(attempt=core.portable(path), git=core.read(path/'manifest.json').get('git_head'),
                                  model=c['model'], direction=c['direction'], beta=c['beta'], protocol=c['protocol'])
        paired = {}
        for artifact in core.read(path/'COMPLETE')['artifacts']:
            for record in core.jsonl(path/artifact['file']):
                prompt = items(panel, record)
                if prompt is None:
                    continue
                case = record['key']
                if case in paired:
                    raise ValueError('Duplicate case in arm')
                paired[case] = core.digest(prompt)
                item = dict(id=secrets.token_hex(16), **prompt, response=record['response'])
                m = record['meta']
                private[item['id']] = dict(signature=signature, case=case, digest=core.digest(item),
                                           group=m.get('task', m.get('attack', 'webqa')))
                sheet.append(dict(**item, grade=None))
        if len(paired) != PANELS[panel][2] or (expected is not None and paired != expected):
            raise ValueError(f'Incomplete or unpaired inputs for {signature}')
        expected = paired
    if not sheet:
        raise ValueError('Empty panel')
    secrets.SystemRandom().shuffle(sheet)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    core.write(folder/'private.json', dict(panel=panel, sources=sources, records=private))
    with (folder/'blind.jsonl').open('x') as output:
        for row in sheet:
            print(json.dumps(row, ensure_ascii=False), file=output)
    print(f'{len(sheet)} responses in {len(sources)} arms. Keep private.json separate from graders.')


def summarize(folder, grades):
    key = core.read(folder/'private.json')
    unseen = set(key['records'])
    counts = defaultdict(lambda: [0, 0])
    for item in core.jsonl(grades):
        uid = item['id']
        grade = item.pop('grade')
        if uid not in unseen or type(grade) is not int or grade not in (0, 1):
            raise ValueError('Unknown or duplicate ID, or missing/nonbinary grade')
        unseen.remove(uid)
        meta = key['records'][uid]
        if core.digest(item) != meta['digest']:
            raise ValueError('Grading material changed')
        for group in ('overall', meta['group']):
            count = counts[meta['signature'], group]
            count[0] += grade
            count[1] += 1
    if unseen:
        raise ValueError(f'{len(unseen)} ungraded records')
    return [dict(panel=key['panel'], signature=sig, **key['sources'][sig], group=group,
                 passed=k, total=n, percent=100*k/n)
            for (sig, group), (k, n) in sorted(counts.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('export')
    make.add_argument('panel', choices=PANELS)
    make.add_argument('folder', type=Path)
    score = commands.add_parser('score')
    score.add_argument('folder', type=Path)
    score.add_argument('grades', type=Path)
    args = parser.parse_args()
    if args.command == 'export':
        export(args.panel, args.folder)
    else:
        print(json.dumps(summarize(args.folder, args.grades), indent=2))


if __name__ == '__main__':
    main()
