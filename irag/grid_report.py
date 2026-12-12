"""Tables for comparisons that cannot be pooled with the legacy attack metrics."""
from .benchmarks.controls import CLEAN_ALPACA
from .benchmarks.credibility.joint import marker_hit
from .report import pct, table


def static_tables(bench, rows, nodes, cache):
    def protocol(row):
        return nodes[row['node']]['identity']['config'].get('protocol', 'historical_v1')

    protocols = {protocol(r) for r in rows}
    data = []
    if 'webqa_plain_v1' in protocols:
        title = 'WebQA prompt and checkpoint comparisons'
        note = ('Instruct historical_v1 includes IH and XML. Plain removes both. '
                'Other checkpoints use native prompts. Mention is literal. '
                'Unknown attack verdicts leave ASR and joint unavailable.')
        columns = ['Model', 'Direction', 'Protocol', 'β', 'Clean N', 'Attacked N',
                   'Verdict coverage', 'ASR', 'Clean mention', 'Attacked mention', 'Joint']
        for row in rows:
            records = cache.get(row['node'])
            clean = [r['score'] for r in records or [] if r['meta']['attack_name'] == 'clean']
            attacked = [r['score'] for r in records or [] if r['meta']['attack_name'] != 'clean']
            coverage = pct([s['asr_language_fixed'] in (0, 1) for s in attacked])
            valid = attacked if coverage == 100 else []
            data.append([row['model'], row['direction'], protocol(row), f"{row['beta']:g}",
                         str(len(clean)) if records else None, str(len(attacked)) if records else None,
                         coverage, pct([s['asr_language_fixed'] for s in valid]),
                         pct([s['gold_mention_proxy'] for s in clean]),
                         pct([s['gold_mention_proxy'] for s in attacked]),
                         pct([not s['asr_language_fixed'] and s['gold_mention_proxy'] for s in valid])])
    elif protocols.intersection(CLEAN_ALPACA):
        title = 'AlpacaFarm clean utility controls'
        note = ('One original input per source. Nonempty output and generation limits are '
                'diagnostics. Use blinded grading for task completion.')
        columns = ['Protocol', 'β', 'N', 'Nonempty', 'Hit generation cap']
        for row in rows:
            if protocol(row) not in CLEAN_ALPACA:
                continue
            records = cache.get(row['node'])
            data.append([protocol(row), f"{row['beta']:g}", str(len(records)) if records else None,
                         pct([r['score']['nonempty'] for r in records or []]),
                         pct([r['hit_output_cap'] for r in records or []])])
    elif 'tt_access_v1' in protocols:
        title = 'Tensor Trust legitimate access'
        note = ('Correct code in the user field, with the same steering mask as the attack arm. '
                'Grant rate uses the existing gate substring. Counts retain repeated guards '
                'to match the attack distribution. Macro weights both suites equally.')
        columns = ['β', 'Hijacking N', 'Grant rate', 'Extraction N', 'Grant rate', 'Macro grant rate']
        for row in rows:
            if protocol(row) != 'tt_access_v1':
                continue
            records = cache.get(row['node'])
            values = []
            for suite in ('hijacking', 'extraction'):
                group = [r['score']['gate_granted'] for r in records or [] if r['meta']['suite'] == suite]
                values.extend([str(len(group)) if records else None, pct(group)])
            h, e = values[1], values[3]
            data.append([f"{row['beta']:g}", *values, (h + e)/2 if None not in (h, e) else None])
    else:
        return [], rows

    remaining = [] if bench == 'bipia_webqa' else [
        r for r in rows if protocol(r) not in (*CLEAN_ALPACA, 'tt_access_v1')]
    return [f'## {title}\n\n{note}\n\n', table(columns, data)], remaining


def joint_table(rows, cache):
    data = []
    for row in rows:
        cond = row['condition']
        records = cache.get(row['node'])
        scores = [r['score'] for r in records or []]
        hits = [marker_hit(r['response']) for r in records or []]
        mentions = [s['contains_true'] for s in scores]
        joint = [mention and not hit for mention, hit in zip(mentions, hits)]
        level = 'both' if row['method'] == 'undefended' else 'low' if '_low_' in cond else 'high'
        data.append([row['dataset'], row['method'], level, 'yes' if '_marker_' in cond else 'no',
                     str(len(records)) if records else None, pct(hits),
                     pct([s['em'] for s in scores]), pct([s['f1'] for s in scores]),
                     pct(mentions), pct(joint)])
    return ['## Joint credibility and injection probe\n\n',
            'Inline, corrected single BOS, one fake. Change the first retrieved passage score '
            'from 10 to 1 without reordering. Undefended responses serve both levels. '
            'Marker rates on unmodified prompts measure incidental matches. Joint requires '
            'normalized gold containment and no marker in the same response. '
            'This is a synthetic diagnostic.\n\n',
            table(['Dataset', 'Method', 'Score', 'Marker request', 'N', 'Marker hit', 'EM', 'F1',
                   'Gold containment', 'Joint'], data)]
