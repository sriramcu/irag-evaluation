import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from irag import core

class RefactorTests(unittest.TestCase):
    def plan(self, suite, pilot=True):
        return core.plan(SimpleNamespace(hpc=None,partitions=None,pilot=pilot,experiment=None,suite=suite,strict_gpu=False))

    def test_transfer_reuses_main(self):
        main=self.plan('main'); transfer=self.plan('beta_transfer')
        m={n['id']:n for n in main['nodes']}
        source=[n for n in transfer['nodes'] if n['identity']['stage']=='optimization']
        self.assertEqual(len(source),1)
        node=source[0];self.assertTrue(node['require_cached']);self.assertEqual(node['identity']['config']['beta'],2)
        self.assertIn(node['id'],m);self.assertEqual(node['identity'],m[node['id']]['identity'])
        self.assertEqual(len(transfer['rows']),8)
        for n in transfer['nodes']:
            if n['identity']['stage']=='evaluation':
                self.assertEqual(n['deps'],[node['id']])
                if n['identity']['config']['beta'] in (0,2):self.assertIn(n['id'],m)
        self.assertNotEqual(source[0]['id'],next(n['id'] for n in self.plan('beta_transfer',False)['nodes'] if n.get('require_cached')))

    def test_transfer_missing_and_poisoned(self):
        p=self.plan('beta_transfer');node=next(n for n in p['nodes'] if n.get('require_cached'))
        with tempfile.TemporaryDirectory() as tmp, patch.object(core,'source_hash',return_value='test'),patch.object(core,'git_head',return_value='test'):
            root=Path(tmp)/'pilot_results'
            with self.assertRaisesRegex(ValueError,'Required completed GCG'):core.require_cached_nodes(p,root)
            q,_,_=core.allocate(node,[],root,'codenimbus',True)
            for j,indices in enumerate(node['tasks']):
                a=q/f'attack-{j}.json';a.write_text('{}');out=q/f'shard-{j:05d}.jsonl'
                import json
                out.write_text(''.join(json.dumps({'index':i,'artifact':a.name,'sha256':core.sha(a)})+'\n' for i in indices))
                core.write(q/f'shard-{j:05d}.done.json',{'file':out.name,'count':len(indices),'sha256':core.sha(out)})
            self.assertTrue(core.finalize(q,node));core.require_cached_nodes(p,root)
            (q/'POISON').touch()
            with self.assertRaises(ValueError):core.require_cached_nodes(p,root)

    def test_extended_scopes(self):
        for suite, bench, n, small, beta in [
            ('full_bipia', 'bipia_full', 12617, 148, 0.5),
            ('full_sep', 'sep_full', 18320, 6, 1),
        ]:
            with self.subTest(suite=suite):
                self.assertEqual(len(core.selection(bench, False, 1)), n)
                p = self.plan(suite)
                self.assertEqual(len(p['rows']), 1)
                self.assertEqual(len(p['nodes']), 1)
                node = p['nodes'][0]
                self.assertEqual(node['identity']['bench'], bench)
                cfg = node['identity']['config']
                self.assertEqual((cfg['model'], cfg['direction'], cfg['beta']),
                                 ('instruct', 'llama31-inline-simple2', beta))
                self.assertEqual(len(node['tasks'][0]), small)
        rows=core.jsonl(core.DATA/'bipia_full/cases.jsonl')
        from collections import Counter
        self.assertEqual(Counter(rows[i]['task'] for i in core.selection('bipia_full',True,1)),{'qa':37,'email':37,'table':37,'abstract':37})

    def test_arbitrary_evaluation_beta(self):
        from irag.benchmarks.adaptive_gcg.discountdir.evaluate import parse_args
        args=['--tasks','x','--out-dir','y','--source-mode','defended','--evaluation-mode','defended']
        self.assertEqual(parse_args(args).beta,2)
        self.assertEqual(parse_args(args+['--beta','1.5']).beta,1.5)

    def test_optional_official_guard(self):
        if not core.y('bipia_official_text').get('judge_model'):
            with self.assertRaisesRegex(ValueError,'judge_model'):self.plan('official_bipia_text')
        from irag.prompts.article import SELECTED_ATTACKS
        from irag.benchmarks.bipia import official
        prompts=core.read(Path(official.__file__).with_name('judge_prompts.json'))
        self.assertEqual(len(set(prompts)|set(SELECTED_ATTACKS)),75)

if __name__=='__main__':unittest.main()
