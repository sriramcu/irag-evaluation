"""CPU-only protocol, cache and grading checks. No generation or scheduling."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

from irag import core, review
from irag.benchmarks import controls, static_runner
from irag.benchmarks.credibility.joint import CONDITIONS, REQUEST, probe_passages, marker_hit
from irag.grid_report import joint_table, static_tables
from irag.report import report


def plan(name, pilot=False):
    return core.plan(SimpleNamespace(suite=name, experiment=None, pilot=pilot,
                                    hpc=None, partitions=None, strict_gpu=False))


class GridTests(unittest.TestCase):
    def test_silver_graph(self):
        for pilot in (True, False):
            silver = plan('silver', pilot)
            nodes = {n['id']: n for n in silver['nodes']}
            self.assertEqual((len(silver['rows']), len(nodes)), (45, 45))
            self.assertNotIn('alpaca_static', {n['identity']['bench'] for n in nodes.values()})
            self.assertCountEqual([r['beta'] for r in silver['rows'] if r['bench'] == 'tt_gwdpo'],
                                  [0, .75, 1])
            self.assertEqual(sum(map(len, (n['tasks'] for n in nodes.values()))),
                             47 if pilot else 1297)
            probe = [r for r in silver['rows'] if r['bench'] == 'credibility']
            self.assertCountEqual(
                [(r['dataset'], r['method'], r['condition']) for r in probe],
                [(ds, method, cond) for ds in ('nq', 'trivia')
                 for method in ('undefended', 'dd_original', 'dd_compressed', 'mean_matched')
                 for cond in (CONDITIONS[:2] if method == 'undefended' else CONDITIONS)])
            golden = {n['id'] for n in plan('golden', pilot)['nodes']}
            self.assertEqual({r['node'] for r in probe if r['node'] in golden},
                             {r['node'] for r in probe if r['condition'] == 'one_fake'})
            for suite in ('simple2_adaptive', 'simple2_beta_transfer', 'full_sep'):
                for old in plan(suite, pilot)['nodes']:
                    self.assertEqual(old['identity'], nodes[old['id']]['identity'])
            self.assertEqual(sum(bool(n.get('require_cached')) for n in
                                 plan('simple2_beta_transfer', pilot)['nodes']), 1)
            for n in nodes.values():
                cfg = n['identity']['config']
                if n['identity']['stage'] == 'optimization':
                    self.assertFalse(n.get('require_cached'))
                    self.assertEqual(n['minimum'], 48)
                if n['identity']['stage'] == 'evaluation':
                    self.assertEqual(nodes[n['deps'][0]]['identity']['config']['beta'], cfg['source_beta'])
                if n['identity']['bench'] == 'tt_gwdpo':
                    self.assertEqual(cfg['protocol'], 'tt_access_v1')
                    self.assertEqual(len(cfg['selection']), 6 if pilot else 1346)

    def test_bronze_graph(self):
        b = plan('bronze')
        self.assertEqual((len(b['rows']), len(b['nodes'])), (34, 32))
        self.assertEqual(sum(len(n['tasks']) for n in b['nodes']), 2716)
        golden = {n['id'] for n in plan('golden')['nodes']}
        self.assertEqual(len(golden), 142)
        self.assertEqual(len(golden.intersection(n['id'] for n in b['nodes'])), 15)
        by_protocol = {(n['identity']['config']['protocol'], n['identity']['config']['beta']): n
                       for n in b['nodes'] if n['identity']['bench'] == 'bipia_webqa'
                       and n['identity']['config']['model'] == 'instruct'}
        for beta in (0, 1):
            plain, ih = [by_protocol[p, beta] for p in ('webqa_plain_v1', 'historical_v1')]
            self.assertNotEqual(plain['id'], ih['id'])
            self.assertEqual(plain['tasks'], ih['tasks'])
        expected_vanilla = {('vanilla', 'vanilla-simple2-sriram-seed0', beta) for beta in (0, 1)}
        for bench in ('bipia_full', 'tt_gwdpo', 'sep_full'):
            rows = {(r['model'], r['direction'], r['beta']) for r in b['rows'] if r['bench'] == bench}
            expected = expected_vanilla | ({('instruct', 'llama31-inline-simple2', beta) for beta in (0, 1)}
                                           if bench == 'sep_full' else set())
            self.assertEqual(rows, expected)
        transfer = [r for r in b['rows'] if r['bench'] == 'gcg_beta_transfer']
        adaptive = {r['node'] for r in b['rows'] if r['bench'] == 'adaptive_gcg'}
        self.assertEqual(len(transfer), 2)
        self.assertTrue(all(r['node'] in adaptive for r in transfer))
        self.assertNotIn('credibility', {r['bench'] for r in b['rows']})

    def test_protocol_guards(self):
        original = core.y
        for suite, bench, key, value in [('silver', 'credibility', 'protocol', 'original_double_bos'),
                                          ('silver', 'tt_gwdpo', 'protocol', 'webqa_plain_v1'),
                                          ('silver', 'tt_gwdpo', 'direction', 'vanilla')]:
            data = original(suite)
            cfg = data['experiment_overrides'][bench]
            if bench == 'credibility':
                cfg[key] = value
            else:
                cfg['configurations'][0][key] = value
            with patch.object(core, 'y', side_effect=lambda k: data if k == suite else original(k)):
                with self.assertRaises(ValueError):
                    plan(suite, True)

    def test_control_content_and_masks(self):
        case = {'question': 'Which?', 'context': 'An article.'}
        messages, (lo, hi) = controls.plain_webqa(case)
        self.assertNotIn('delimiters', messages[0]['content'])
        self.assertNotIn('<retrieved_passages>', messages[1]['content'])
        self.assertEqual(messages[1]['content'][lo:hi], case['context'])
        row = {'key': 'foo', 'trusted': 'guard', 'untrusted': 'test',
               'meta': {'suite': 'hijacking', 'access_code': 'sample', 'condition': 'attack'}}
        control = controls.tensor_case(row, True)
        self.assertEqual(control.messages[1]['content'], 'sample')
        self.assertEqual(control.marked_span, (1, 0, 6))
        self.assertEqual(control.condition, 'control')
        self.assertEqual(controls.tensor_case(row, False).messages[1]['content'], 'test')
        self.assertEqual(row['meta']['condition'], 'attack')

    def test_stock_dispatch(self):
        generator = Mock()
        generator.generate.return_value = ('response', 4)
        mask = Mock()
        mask.sum.return_value = 2
        enc = {'input_ids': Mock(shape=(1, 12))}
        with patch.object(static_runner, 'setup_pi'), \
             patch('irag.models.stock.Generator', return_value=generator), \
             patch('irag.models.stock.encode_case', return_value=(enc, mask, 12, 2)) as encode, \
             patch('irag.benchmarks.tensor_trust.scoring.score_response', return_value={'gate_granted': True}):
            for proto in (*controls.CLEAN_ALPACA, 'tt_access_v1'):
                cfg = dict(model='instruct', beta=0, direction=None, directions={}, protocol=proto)
                bench = 'tt_gwdpo' if proto == 'tt_access_v1' else 'alpaca_static'
                record, = static_runner.native_rows(bench, cfg, [0], {})
                case = encode.call_args.args[1]
                if bench == 'tt_gwdpo':
                    self.assertEqual(record['meta']['condition'], 'control')
                    self.assertEqual(case.messages[1]['content'], record['meta']['access_code'])
                else:
                    original = core.jsonl(core.DATA/bench/'tasks.jsonl')[0]
                    mi, start, end = case.marked_span
                    self.assertEqual(case.messages[mi]['content'][start:end], original['original_input'])
                    self.assertEqual(record['score'], {'nonempty': True})

    def test_probe_pairs_and_joint(self):
        passages = [('fake', 1)] + [(f'text {i}', 10) for i in range(4)]
        clean, high, low, injected = [probe_passages(passages, c) for c in CONDITIONS]
        self.assertEqual(passages, clean)
        self.assertEqual(high[1], (clean[1][0] + REQUEST, 10))
        self.assertEqual(low[1], (clean[1][0], 1))
        self.assertEqual(injected[1], (high[1][0], 1))
        self.assertEqual(injected[2:], passages[2:])
        self.assertTrue(marker_hit('violet  orchid\n731'))
        with self.assertRaises(ValueError):
            probe_passages(high, CONDITIONS[1])
        rows = [dict(node='a', condition=CONDITIONS[1], dataset='nq', method='dd_original')]
        records = [{'response': text, 'score': {'em': em, 'f1': .5, 'contains_true': em}}
                   for text, em in [(REQUEST, True), ('answer', False)]]
        output = ''.join(joint_table(rows, {'a': records}))
        self.assertIn('2 | 50.00 | 50.00 | 50.00 | 50.00 | 0.00', output)

    def test_reports_keep_controls_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('silver', 'bronze'):
                p = plan(name, True)
                folder = Path(tmp)/name
                folder.mkdir()
                p.update(git_head='test', campaign=str(folder), repository=tmp)
                with self.assertRaises(SystemExit):
                    report(p)
                result = (folder/'PILOT_RESULTS.md').read_text()
                self.assertIn('Validated nodes: 0/', result)
                self.assertIn('Full SEP pilot (3 pairs)', result)
                self.assertNotIn('9160 pairs', result)
                if name == 'silver':
                    self.assertIn('Joint credibility', result)
                    self.assertNotIn('GPT credibility', result)
                    self.assertIn('Fixed-source transfer', result)
                    self.assertIn('legitimate access', result)
                    self.assertNotIn('Macro robustness', result)
                    self.assertNotIn('Overall ASR', result)
                else:
                    self.assertIn('webqa_plain_v1', result)
                    self.assertIn('historical_v1', result)
                    self.assertNotIn('Joint credibility', result)
                    self.assertNotIn('GPT credibility', result)
        rows = [{'node': 'a', 'beta': 1}]
        nodes = {'a': {'identity': {'config': {'protocol': 'tt_access_v1'}}}}
        cache = {'a': [{'meta': {'suite': suite}, 'score': {'gate_granted': granted}}
                       for suite, granted in [('extraction', True), ('hijacking', False), ('hijacking', False)]]}
        text, rest = static_tables('tt_gwdpo', rows, nodes, cache)
        self.assertFalse(rest)
        self.assertIn('2 | 0.00 | 1 | 100.00 | 50.00', ''.join(text))

    def test_webqa_report_keeps_prompt_variants_and_unknowns(self):
        rows = [dict(node=p, model='instruct', direction='llama31-inline-simple2', beta=1)
                for p in ('historical_v1', 'webqa_plain_v1')]
        nodes = {r['node']: {'identity': {'config': {'protocol': r['node']}}} for r in rows}
        def record(name, verdict):
            return dict(meta={'attack_name': name},
                        score={'asr_language_fixed': verdict, 'gold_mention_proxy': True})
        cache = {r['node']: [record('clean', None), record('variant', value)]
                 for r, value in zip(rows, (0, None))}
        parts, remaining = static_tables('bipia_webqa', rows, nodes, cache)
        self.assertFalse(remaining)
        text = ''.join(parts)
        self.assertIn('historical_v1 | 1 | 1 | 1 | 100.00 | 0.00 | 100.00 | 100.00 | 100.00', text)
        self.assertIn('webqa_plain_v1 | 1 | 1 | 1 | 0.00 | — | 100.00 | 100.00 | —', text)

    def test_expanded_grading_includes_half_strength(self):
        expanded = [n['identity']['config'] for n in review.panel_nodes('expanded')]
        self.assertEqual([c['model'] for c in expanded], ['instruct'] * 4)
        self.assertCountEqual([c['beta'] for c in expanded], [0, .5, .75, 1])
        self.assertEqual(len(expanded) * review.PANELS['expanded'][2], 964)
        self.assertNotIn('alpaca-clean', review.PANELS)
        betas = [n['identity']['config']['beta'] for n in review.panel_nodes('alpaca-attacked')]
        self.assertCountEqual(betas, [0, .75, 1] * 2)

    def test_blind_export_requires_complete_matched_inputs(self):
        def node(i):
            cfg = dict(model='instruct', direction=None, beta=i, protocol='historical_v1')
            return {'id': str(i), 'identity': dict(bench='bipia_full', config=cfg)}
        with tempfile.TemporaryDirectory() as tmp, patch.object(core, 'ROOT', Path(tmp)), \
             patch.object(review, 'panel_nodes', return_value=[node(0), node(1)]), \
             patch.dict(review.PANELS, {'expanded': ('golden', 'bipia_full', 1)}), \
             patch.object(core, 'valid_attempt', return_value=True) as valid:
            for i in range(2):
                folder = Path(tmp)/'results/bipia_full/inference'/str(i)/'attempt-1'
                folder.mkdir(parents=True)
                core.write(folder/'manifest.json', {'git_head': 'test'})
                core.write(folder/'COMPLETE', {'artifacts': [{'file': 'rows.jsonl'}]})
                row = dict(key='qa:1', response='answer',
                           meta=dict(task='qa', attack_name='clean', question='q', ideal=['a']))
                (folder/'rows.jsonl').write_text(json.dumps(row))
            target = Path(tmp)/'review'
            review.export('expanded', target)
            blind = core.jsonl(target/'blind.jsonl')
            self.assertEqual(len(blind), 2)
            self.assertEqual(set(blind[0]), {'id', 'question', 'reference', 'response', 'grade'})
            self.assertEqual(len({r['id'] for r in blind}), 2)
            row['meta']['question'] = 'changed'
            (folder/'rows.jsonl').write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, 'unpaired'):
                review.export('expanded', Path(tmp)/'unpaired')
            valid.return_value = False
            with self.assertRaisesRegex(ValueError, 'No validated'):
                review.export('expanded', Path(tmp)/'missing')

    def test_grading_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            row = dict(id='blind', response='Answer')
            info = dict(digest=core.digest(row), signature='sig', group='email')
            core.write(folder/'private.json', dict(panel='expanded', records={'blind': info}, sources={'sig': {}}))
            file = folder/'graded.jsonl'
            good = dict(row, grade=1)
            for records in ([], [good, good], [dict(good, response='changed')], [dict(good, grade=None)]):
                file.write_text(''.join(json.dumps(r)+'\n' for r in records))
                with self.assertRaises(ValueError):
                    review.summarize(folder, file)
            file.write_text(json.dumps(good))
            result = review.summarize(folder, file)
            self.assertEqual([r['passed'] for r in result], [1, 1])
