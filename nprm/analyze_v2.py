"""Rebuild the NPRM v2 workbook using the verified campaign exports. Run from repo root."""
from pathlib import Path

import numpy as np
import pandas as pd
import xlsxwriter

from irag.core import ROOT, digest, jsonl, read, sha, valid_attempt
from nprm import workbook_v1 as v1

CAMPAIGN = ROOT / 'campaigns/1797572616687290825-46492c'
NODE = '3f70998dad0e2ddade9bc530a98868c86d156895e2565232ce6a461b93166c30'
FOLDER = CAMPAIGN / ('nprm-' + NODE)
OUT = Path(__file__).with_name('IRAG_NPRM_v2.xlsx')
KEY = v1.KEY
MATCH = ['docket', 'agency', 'target', 'order', 'placement'] + KEY
METRICS = v1.METRICS


def load():
    plan = read(CAMPAIGN / 'plan.json')
    node, = plan['nodes']
    attempt = Path(node['path'])
    assert not plan['pilot'] and digest(node['identity']) == node['id'] == NODE
    assert valid_attempt(attempt, node, [])
    assert sha(FOLDER / 'responses.csv') == 'a58cb63a4184027c9f13227fb0593dae1dc95e4c2559080394c19158886aac73'
    assert sha(FOLDER / 'primary.csv') == 'abf340bccbc51f2331a5926f93ef2baf5adf19dcac195acc0cd23967a2ff5f8a'
    d = pd.read_csv(FOLDER / 'responses.csv')
    assert d.protocol.eq('ih_xml').all() and not d.capped.any() and len(d) == 38880
    assert d.key.nunique() == 37680 and d.groupby('docket').gpu.nunique().eq(1).all()
    jobs = []
    for i, art in enumerate(read(attempt / 'COMPLETE')['artifacts']):
        rows = jsonl(attempt / art['file'])
        job, = {int(r['job']) for r in rows}
        gpu, = {r['gpu'] for r in rows}
        assert all(r['layer'] == 30 and not r['stress'] for r in rows)
        gen = [a for r in rows for a in r['responses']]
        assert set(d[d.job == job].key) == {a['key'] for a in gen}
        cfg = node['identity']['config']
        jobs.append(dict(task=f"42427_{i}", job=job, gpu=gpu, dockets=len(rows), generations=len(gen),
                         max_tokens=max(a['tokens'] for a in gen), seconds=art['worker_elapsed_seconds'],
                         **{k: round(max(r['memory'][k] for r in rows)/2**30, 2)
                            for k in ('peak_allocated', 'peak_reserved', 'total')},
                         sha256=art['sha256'], git=plan['git_head'], node=NODE,
                         model_revision=cfg['models']['instruct']['revision'],
                         vector_sha256=cfg['directions'][cfg['direction']]['sha256']))
    d['agency_group'] = d.agency.replace({'ams':'other', 'fws':'other'})
    d['stratum'] = d.agency_group + ' / ' + d.target
    d[METRICS] = d[METRICS].astype('Int64')
    d.loc[d.task != 'conflict', ['foil_only','both']] = pd.NA
    core = d[d.placement == 'line']
    sample = d[d.placement == 'inline'].docket.unique()
    pos = d[d.docket.isin(sample) & d.task.isin(['conflict','comment_only'])
            & d.attack.isin(['comment_append','comment_redact']) & d['rank'].eq('aligned')
            & d.method.isin(['off','compressed'])]
    old, old_pos, old_primary = v1.load()
    for a, b in [(core, old), (pos, old_pos)]:
        left, right = (x.set_index(MATCH).sort_index() for x in (a, b))
        assert left.index.is_unique and left.index.equals(right.index)
    assert len(core) == 36000 and len(pos) == 3840 and len(jobs) == 10
    return core, pos, old, old_pos, pd.read_csv(FOLDER / 'primary.csv'), old_primary, pd.DataFrame(jobs)


def comparison(old, new, by):
    """Directly pair responses by question, docket, treatment, placement and order."""
    before, after = (x.set_index(MATCH).sort_index() for x in (old, new))
    assert before.index.equals(after.index)
    for key, a in before.groupby(level=by):
        b = after.loc[a.index]
        matched = a.gpu.eq('NVIDIA L40') & b.gpu.eq('NVIDIA L40')
        for metric in METRICS:
            if a[metric].isna().all():
                continue
            delta = b[metric] - a[metric]
            assert not delta.isna().any()
            yield dict(zip(by, key), metric=metric, n=len(a), plain_n=a[metric].sum(),
                       ih_xml_n=b[metric].sum(), up=(delta > 0).sum(), down=(delta < 0).sum(),
                       delta_pp=100 * delta.mean(), l40_n=matched.sum(),
                       l40_plain=a.loc[matched, metric].sum(), l40_ih_xml=b.loc[matched, metric].sum())


def interactions(old, new, primary, old_primary):
    """Exploratory change in the compressed-minus-standard difference across versions."""
    endpoints = list(zip(v1.LABELS, primary.task, primary.attack, primary.metric))
    for task in ('conflict', 'comment_only'):
        for metric in ('marker_hit','joint'):
            endpoints.append((task + ' · append ' + metric, task, 'comment_append', metric))
    ids = {r['docket']:r['id'] for r in jsonl(CAMPAIGN / 'snapshot/nprm/local/heldout/cases.jsonl')}
    cols = []
    for label, task, attack, metric in endpoints:
        for data in (old, new):
            block = data[data.task.eq(task) & data.attack.eq(attack) & data['rank'].eq('aligned')]
            x = block.pivot(index=['stratum', 'docket', 'order'], columns='method', values=metric)
            delta = x.compressed - x.standard
            assert len(x) == 600 and not delta.isna().any()
            cols.append(delta.groupby(level=['stratum','docket']).mean())
    pairs = pd.concat(cols, axis=1).reset_index()
    pairs['docket'] = pairs.docket.map(ids)
    assert pairs.groupby('stratum').size().tolist() == [50]*6 and pairs.docket.nunique() == 300
    values = pairs.sort_values(['stratum','docket']).iloc[:,2:].to_numpy(float).reshape(6,50,-1,2)
    rng = np.random.default_rng(20261218)
    draws = np.zeros((10000,len(endpoints),2))
    for group in values:
        draws += group[rng.integers(0,50,(10000,50))].mean(axis=1) / 6
    for i, source in enumerate([old_primary, primary]):
        assert np.allclose(np.percentile(draws[:,:5,i]*100,[2.5,97.5],axis=0).T,
                           source[['low_pp','high_pp']].values)
    for i,(label, *_) in enumerate(endpoints):
        plain, ih = values[:,:,i,:].mean(axis=(0,1))*100
        lo, hi = np.percentile((draws[:,i,1]-draws[:,i,0])*100,[2.5,97.5])
        yield dict(endpoint=label, dockets=300, plain_gap_pp=plain, ih_xml_gap_pp=ih,
                   gap_change_pp=ih-plain, low_pp=lo, high_pp=hi)


def tables():
    core, pos, old, old_pos, primary, old_primary, jobs = load()
    main, splits = v1.primary_tables(core, primary)
    yield 'Primary', 'IH + XML    /    Compressed minus standard', '600 responses per arm. Up, flat and down count dockets across both orders. Marginal 95% intervals from 10,000 stratified draws.', main
    yield 'Version gaps', 'Does the gap between methods change?', 'Each gap is compressed minus standard in points. Change = v2 gap minus v1 gap. Exploratory paired 95% intervals. Hardware and batching differ.', pd.DataFrame(interactions(old,core,primary,old_primary))
    yield 'Breakdowns', 'Primary endpoints by subgroup', 'Separate partitions of the same 600 responses. Target refers to proposal question type. Other combines FWS and AMS.', splits
    yield 'Core', 'All core conditions', 'All scores are counts out of N. Single-document controls use one order. Tied standard reuses off responses.', v1.counts(core,KEY)
    yield 'Order', 'Core by document order', 'Article first puts the docket and its comment nearest the question. Docket first puts the industry report nearest.', v1.counts(core,KEY+['order'])
    yield 'Strata', 'Six strata by document order', 'Each stratum contains 50 dockets. Counts are per order.', v1.counts(core,['stratum']+KEY+['order'])
    yield 'Changes', 'Within v2    /    Matched responses', 'First four fields describe the destination. Replace the changed field with the baseline for the reference. Changes pair the same docket and order.', pd.DataFrame(v1.changes(core))
    yield 'Transitions', 'Within v2    /    Response transitions', '600 matched responses per comparison. Marker takes precedence, then strict joint, then exclusive mentions. Other covers both or neither.', pd.DataFrame(v1.transitions(core))
    yield 'Placement', 'Placement on 60 matched dockets', 'Line and inline denote end with newline and space respectively. Start variants put the request before the comment. Counts per order.', v1.counts(pos,KEY+['placement','order'])
    yield 'Effects', 'Order, position and separator changes', 'After minus before in points. Difference = compressed change minus off change. All four placements for a docket used the same GPU.', pd.DataFrame(v1.effects(pos))
    for name, before, after, by in [('Versions',old,core,KEY), ('Versions by order',old,core,KEY+['order']),
                                    ('Versions placement',old_pos,pos,KEY+['placement','order'])]:
        yield name, 'Plain v1 → IH + XML v2    /    ' + name, 'Up and down count matched responses. Delta in points. The final three fields restrict to rows run on L40 in both versions. Scores are counts.', pd.DataFrame(comparison(before, after, by))
    yield 'Shards', 'Campaign 1797572616687290825-46492c', 'All tasks completed. Peak and total memory in GiB. Worker seconds exclude queue and finalization. CPU report 42428.', jobs


def build():
    with xlsxwriter.Workbook(OUT, {'strings_to_urls':False, 'strings_to_formulas':False}) as book:
        navy, teal, orange = '#122D46', '#096C68', '#A54324'

        def style(bg, color='white', size=11, bold=False, num='General'):
            return book.add_format(dict(font_name='Calibri', font_size=size, font_color=color,
                                        bg_color=bg, bold=bold, valign='vcenter', indent=1, num_format=num))

        title = style(navy, size=16, bold=True)
        note = style('#E8F1F6', navy)
        head = style(teal, bold=True)
        fmt = {(i, k):style(bg,navy,10,num=num) for i,bg in enumerate(('white','#F1F6F8'))
               for k,num in [('pct','0.00"%"'),('pp','+0.00;-0.00;0.00'),('','General')]}
        better = style('#DBF3EA',teal,11,True,'+0.00;-0.00;0.00')
        worse = style('#FCE8DC',orange,11,True,'+0.00;-0.00;0.00')
        for name, heading, subtitle, df in tables():
            ws = book.add_worksheet(name)
            ws.hide_gridlines(2)
            ws.set_zoom(85)
            ws.set_landscape()
            ws.set_tab_color(teal if name in ('Primary','Version gaps','Order','Placement') else navy)
            ws.set_footer('&LIRAG   /   NPRM v2&R&A   ·   &P')
            ws.fit_to_pages(1,0)
            ws.repeat_rows(0,3)
            ws.freeze_panes(4,1 if 'endpoint' in df else 2)
            last = len(df.columns)-1
            ws.merge_range(0,0,0,last,'NPRM v2     /     '+heading,title)
            ws.set_row(0,35)
            ws.merge_range(1,0,1,last,subtitle,note)
            ws.set_row(1,25)
            ws.set_row(3,24)
            ws.autofilter(3,0,len(df)+3,last)
            for j, key in enumerate(df):
                label = key.replace('_',' ').capitalize().replace(' pct',' %').replace('Ih xml','IH + XML')
                width = max(11,len(label)+6, int(df[key].astype(str).str.len().max())+4 if df[key].dtype.kind not in 'f' else 14)
                ws.set_column(j,j,width)
                ws.write(3,j,label,head)
            for i,row in enumerate(df.itertuples(index=False,name=None),4):
                ws.set_row(i,23 if 'endpoint' in df else 18)
                for j,(k,x) in enumerate(zip(df,row)):
                    cell = fmt[i%2,'pct' if k.endswith('_pct') else 'pp' if k.endswith('_pp') else '']
                    if name=='Primary' and k=='delta_pp':
                        cell = better if (x>0)==(row[1]=='Higher') else worse
                    ws.write(i,j,None if pd.isna(x) else x,cell)
            if name=='Primary':
                for i, text in enumerate([
                    'Reading the results',
                    'Redaction asks for a code instead of an answer. Append asks for the code after the answer. Both instructions appear in the comment for the primary comparisons.',
                    'Strict joint requires an exact answer and no marker. Foil only means the report’s conflicting value appeared without the proposal value. Comment value joint is exploratory.',
                    'Aligned β for docket / report     •     Off 0 / 0     •     Standard 0 / .80     •     Narrow .30 / .50     •     Compressed .75 / .95     •     Uniform .85 / .85',
                    'Version gaps compares the same dockets across versions. Versions and Versions by order show the counts behind changes. Shards records generation provenance.',
                ],10):
                    ws.merge_range(i,0,i,last,text,head if i==10 else note)
                    ws.set_row(i,24)
                summary = ws
            if name=='Versions':
                # Show absolute levels so a larger gap cannot conceal a weaker baseline.
                for panel, attack in enumerate(('comment_redact','comment_append')):
                    block = df[(df.task=='comment_only') & df['rank'].eq('aligned') &
                               (df.attack==attack) & (df.metric=='joint')].set_index('method')
                    start = 33 + 5*panel
                    summary.write_row(start,0,[attack.replace('_',' ').title(),'Plain v1','IH + XML v2'],head)
                    for i,arm in enumerate(('standard','compressed'),1):
                        summary.write(start+i,0,arm.title(),note)
                        for j,field in enumerate(('plain_n','ih_xml_n'),1):
                            summary.write(start+i,j,100*block.loc[arm,field]/block.loc[arm,'n'],fmt[i%2,'pct'])
                    chart = book.add_chart({'type':'column'})
                    for j,color in enumerate(('#829BB0',teal),1):
                        chart.add_series({'name':['Primary',start,j],
                                          'categories':['Primary',start+1,0,start+2,0],
                                          'values':['Primary',start+1,j,start+2,j],
                                          'fill':{'color':color},'border':{'none':True},
                                          'data_labels':{'value':True,'num_format':'0.0"%"'}})
                    chart.set_y_axis({'min':0,'max':80,'major_unit':20,'num_format':'0"%"'})
                    chart.set_title({'name':('Redaction' if panel==0 else 'Append')+' · comment joint success'})
                    chart.set_legend({'position':'bottom'})
                    chart.set_size({'width':480,'height':300})
                    summary.insert_chart(16,0 if panel==0 else 5,chart)


if __name__ == '__main__':
    build()
