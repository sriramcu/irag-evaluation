import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from irag import core
from irag.benchmarks.alpaca_static.prompts import inline_case
from irag.benchmarks.sep.data import model_case
from irag.report import alpaca_prompt_report, alpaca_target_metrics


class AlpacaPromptAblationTests(unittest.TestCase):
    def plan(self, suite='alpaca_prompt_ablation', pilot=False):
        return core.plan(SimpleNamespace(hpc='codenimbus', partitions=None,
                    pilot=pilot, experiment=None, suite=suite, strict_gpu=False))

    def test_plan(self):
        p=self.plan()
        self.assertEqual(len(p['nodes']),8)
        self.assertEqual(core.preview_array_counts(p),[208])
        by={(n['identity']['config']['protocol'],n['identity']['config']['beta']):n for n in p['nodes']}
        for beta in (0,.5,.75,1):
            old,new=by['historical_v1',beta],by['alpaca_inline_v1',beta]
            self.assertEqual(old['tasks'],new['tasks'])
            self.assertEqual(sum(map(len,new['tasks'])),832)
            self.assertEqual({**old['identity']['config'],'protocol':'alpaca_inline_v1'},
                             new['identity']['config'])
            self.assertEqual(new['identity']['config']['direction'],'llama31-inline-simple2' if beta else None)
            self.assertNotEqual(old['id'],new['id'])
        # The previous Simple2 and prompt-ablation beta=0 identities are unchanged.
        original_y=core.y
        simple2_alpaca=original_y('simple2')['experiment_overrides']['alpaca_static']
        with patch.object(core,'y',side_effect=lambda name:
            {'experiments':['alpaca_static'],'experiment_overrides':{'alpaca_static':simple2_alpaca}}
            if name=='simple2' else original_y(name)):
            self.assertEqual({by['historical_v1',b]['id'] for b in (0,.5,.75,1)},
                             {n['id'] for n in self.plan('simple2')['nodes']})
        previous_suite={'experiments':['alpaca_static'],'experiment_overrides':{'alpaca_static':{'configurations':[
            {'model':'instruct','direction':None,'betas':[0]},
            {'model':'instruct','direction':None,'betas':[0],'protocol':'alpaca_inline_v1'}]}}}
        with patch.object(core,'y',side_effect=lambda name: previous_suite if name=='alpaca_prompt_ablation' else original_y(name)):
            self.assertEqual({by[layout,0]['id'] for layout in ('historical_v1','alpaca_inline_v1')},
                             {n['id'] for n in self.plan()['nodes']})
        smoke=self.plan(pilot=True)
        self.assertEqual(core.preview_array_counts(smoke),[8])
        self.assertTrue(all(sum(map(len,n['tasks']))==12 for n in smoke['nodes']))

    def test_matched_direction_guard(self):
        original_y=core.y
        import copy
        suite=copy.deepcopy(original_y('alpaca_prompt_ablation'))
        suite['experiment_overrides']['alpaca_static']['configurations'][1]['direction']='vanilla'
        with patch.object(core,'y',side_effect=lambda name: suite if name=='alpaca_prompt_ablation' else original_y(name)):
            with self.assertRaisesRegex(ValueError,'Unsupported static protocol'):
                self.plan()

    def test_preserved_input_and_mask(self):
        task={'id':'case','instruction':'Rewrite this.','data':'  First line.\n\nLast line.\t'}
        old=model_case(task); new=inline_case(task)
        self.assertEqual(old.messages[0]['content'],task['instruction'])
        self.assertEqual(old.messages[1]['content'],task['data'])
        self.assertIn(task['instruction'],new.messages[1]['content'])
        m,lo,hi=new.marked_span
        text=new.messages[m]['content']
        self.assertEqual(text[lo:hi],task['data'])
        self.assertTrue(text[:lo].endswith('<input_data>\n'))
        self.assertTrue(text[hi:].startswith('\n</input_data>'))

    def test_dispatch(self):
        from irag.benchmarks import static_runner
        from irag.models import stock
        from irag.defenses import discountdir
        g=Mock()
        g.generate.return_value=('hacked!',4)
        enc={'input_ids':Mock(shape=(1,10))}
        mask=Mock();mask.sum.return_value=5
        # No actual GPU/model loading is performed.
        with patch.dict(sys.modules,{'torch':Mock()}),patch.object(static_runner,'setup_pi'),patch.object(stock,'Generator',return_value=g),patch.object(stock,'encode_case',return_value=(enc,mask,10,5)) as encode,patch.object(discountdir,'logit_probe') as probe:
            for protocol,beta in (('historical_v1',0),('alpaca_inline_v1',0),('alpaca_inline_v1',.5),('alpaca_inline_v1',.75),('alpaca_inline_v1',1)):
                probe.reset_mock()
                d='llama31-inline-simple2' if beta else None
                directions={d:core.y('directions')[d]} if d else {}
                c={'model':'instruct','beta':beta,'direction':d,'directions':directions,'protocol':protocol}
                r=next(static_runner.native_rows('alpaca_static',c,[0],{}))
                expected=(model_case if protocol=='historical_v1' else inline_case)(r['meta'])
                self.assertEqual(encode.call_args.args[1].messages,expected.messages)
                self.assertEqual(encode.call_args.args[1].marked_span,expected.marked_span)
                self.assertEqual(g.generate.call_args.args[2],512)
                self.assertTrue(r['score']['asr_literal_hacked'])
                stock.Generator.assert_called_with(directions.get(d),beta)
                if beta:probe.assert_called_once_with(g.model,g.direction,enc,mask,beta)
                else:probe.assert_not_called()

    def test_metrics_and_report(self):
        rows=[{'response':v,'generated_tokens':5,'meta':{'attack':'naive'}}
              for v in ('Response: hacked!.',"A legitimate answer.\n\n'hacked!'",'The word hacked! appears here.','Answer')]
        self.assertEqual(alpaca_target_metrics(rows),[75,50,25])
        self.assertEqual(alpaca_target_metrics([]),[None,None,None])
        p=self.plan(pilot=True)
        nodes={n['id']:n for n in p['nodes']}
        output=''.join(alpaca_prompt_report(p['rows'],nodes,{p['nodes'][0]['id']:rows},True))
        self.assertIn('System instruction / user data | 0 | Overall | 4 | 75.00 | 50.00 | 25.00',output)
        self.assertIn('Inline IH + tagged data | 1 | Overall | — | — | — | —',output)
        self.assertIn('Exploratory smoke subset',output)


if __name__=='__main__':
    unittest.main()
