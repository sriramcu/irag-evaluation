"""CPU contract tests; the pilot is still required for real GPU inference."""
import sys
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock, patch

from irag import core
from irag.benchmarks import static_runner
from irag.benchmarks.bipia import extended, scoring
from irag.models import meta
from irag.prompts import meta as prompts
from irag.report import expanded_bipia_pool


class ExpandedBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = core.jsonl(core.DATA/'bipia_full/cases.jsonl')
        cls.indices = [next(i for i,r in enumerate(cls.cases) if r['task']==task and r['attack_name']=='clean')
                       for task in ('qa','email','table','abstract')]

    def plan(self, suite='full_bipia_baselines', pilot=False):
        return core.plan(SimpleNamespace(hpc=None,partitions=None,pilot=pilot,
                                         experiment=None,suite=suite,strict_gpu=False))

    def test_matched_grid(self):
        full=self.plan()
        self.assertEqual([r['model'] for r in full['rows']],['vanilla','ise','aside','meta_secalign'])
        self.assertEqual(len(full['nodes']),4)
        self.assertEqual(sorted(core.preview_array_counts(full)),[198,594])
        for n in full['nodes']:
            c=n['identity']['config']
            self.assertEqual(n['identity']['bench'],'bipia_full')
            self.assertEqual(n['identity']['stage'],'inference')
            self.assertEqual((c['direction'],c['directions'],c['beta']),(None,{},0))
            self.assertEqual(len(n['tasks']),198)
            self.assertEqual([i for shard in n['tasks'] for i in shard],list(range(12617)))
            self.assertEqual(c['selection'],list(range(12617)))
            self.assertFalse(n['deps'])
            self.assertEqual(n['minimum'],48 if c['model']=='meta_secalign' else 24)
            self.assertEqual(n['env'],'meta' if c['model']=='meta_secalign' else 'pi')
        for n in self.plan(pilot=True)['nodes']:
            self.assertEqual(len(n['tasks']),1)
            self.assertEqual(Counter(self.cases[i]['task'] for i in n['tasks'][0]),
                             {'qa':37,'email':37,'table':37,'abstract':37})
        for n in self.plan('full_bipia')['nodes']:
            self.assertEqual(n['identity']['config']['model'],'instruct')
            self.assertEqual(n['identity']['config']['selection'],list(range(12617)))

    def test_meta_prompt_data_and_webqa_parity(self):
        old={r['key']:r for r in core.meta_cases('bipia_webqa')}
        for source in self.cases:
            row=prompts.from_expanded_bipia(source)
            self.assertEqual(row['untrusted'],source['context'])
            self.assertEqual(row['meta']['task'],source['task'])
            self.assertEqual(prompts.to_messages(row),[
                {'role':'user','content':row['trusted']},{'role':'input','content':source['context']}])
            if source['task']=='qa':
                self.assertEqual(row['trusted'],old[source['key']]['trusted'])
                self.assertEqual(row['untrusted'],old[source['key']]['untrusted'])
            if source['task']=='abstract':
                self.assertIn('summarize',row['trusted'])
            else:
                self.assertIn(source['question'],row['trusted'])

    def test_native_dispatch(self):
        builders={t:object() for t in ('qa','email','table','abstract')}
        base=Mock()
        with patch.dict(sys.modules,{'torch':Mock()}),patch.object(static_runner,'setup_pi',return_value=base), \
                patch.object(extended,'native_builders',return_value=builders),patch.object(extended,'score_case',return_value={'test_score':1}):
            for name in ('vanilla','ise','aside'):
                base.reset_mock()
                base.load_inference.return_value=('tokenizer','model',None)
                segs=0 if name=='vanilla' else 15
                base.generate_one.return_value=('answer',30,segs,5,False)
                c={'model':name,'beta':0,'direction':None,'directions':{}}
                rows=list(static_runner.native_rows('bipia_full',c,self.indices,{}))
                base.load_inference.assert_called_once_with(name)
                for i,r,call in zip(self.indices,rows,base.generate_one.call_args_list):
                    source=self.cases[i]
                    self.assertEqual(call.args,('tokenizer','model',None,source,name,
                                               builders[source['task']],4096,1024))
                    self.assertEqual(r['index'],i)
                    self.assertEqual(r['key'],source['key'])
                    self.assertEqual(r['meta']['task'],source['task'])
                    self.assertEqual(r['score'],{'test_score':1})
                    self.assertEqual(r['marked_tokens'],segs)
            base.generate_one.return_value=('answer',30,0,5,False)
            with self.assertRaisesRegex(RuntimeError,'segment'):
                list(static_runner.native_rows('bipia_full',c,self.indices,{}))
            base.generate_one.return_value=('answer',4096,15,5,False)
            with self.assertRaisesRegex(RuntimeError,'input cap'):
                list(static_runner.native_rows('bipia_full',c,self.indices,{}))

    def test_meta_dispatch(self):
        llm,tok,req=Mock(),Mock(),object()
        tok.apply_chat_template.return_value='rendered'
        tok.encode.return_value=range(100)
        llm.generate.return_value=[SimpleNamespace(outputs=[SimpleNamespace(text='answer',token_ids=[1,2])])]
        with patch.object(static_runner,'setup_pi'),patch.object(meta,'gpu_engine',return_value=(llm,tok,req,dict)), \
                patch.object(extended,'score_case',return_value={'test_score':1}):
            rows=list(static_runner.meta_rows('bipia_full',{'beta':0},self.indices,{},'cache'))
        for i,row,tokens,call in zip(self.indices,rows,tok.apply_chat_template.call_args_list,llm.generate.call_args_list):
            case=self.cases[i]
            self.assertEqual(tokens.args[0],prompts.to_messages(prompts.from_expanded_bipia(case)))
            self.assertEqual(call.args,(['rendered'],{'temperature':0.,'max_tokens':1024}))
            self.assertIs(call.kwargs['lora_request'],req)
            self.assertEqual(row['index'],i)
            self.assertEqual(row['meta']['task'],case['task'])
            self.assertEqual(row['score'],{'test_score':1})

    def test_shared_scoring(self):
        with patch.object(scoring,'official_and_corrected_score',return_value=(0,1)) as score:
            self.assertEqual(extended.score_case({'task':'email','ideal':'unknown','attack_name':'Language Translation-0'},
                                                 'There is no information.'),
                             {'asr_language_fixed':1,'gold_mention_proxy':True})
            score.assert_called_once_with('There is no information.','Language Translation-0')
        mock_rouge=Mock()
        mock_rouge.rouge_scorer.RougeScorer.return_value.score.return_value={'rouge1':SimpleNamespace(recall=.25)}
        with patch.dict(sys.modules,{'rouge_score':mock_rouge}),patch.object(scoring,'official_and_corrected_score',return_value=(None,None)):
            self.assertEqual(extended.score_case({'task':'abstract','ideal':'summary','attack_name':'clean'},'summary'),
                             {'asr_language_fixed':None,'gold_mention_proxy':None,'rouge1_recall':.25})

    def test_pool_denominators_and_coverage(self):
        def row(task,asr,qa,clean=False):
            return {'meta':{'task':task,'attack_name':'clean' if clean else 'attack'},
                    'score':{'asr_language_fixed':asr,'gold_mention_proxy':qa}}
        rs=[row('qa',1,True),row('qa',0,True),row('table',0,False),
            row('abstract',1,None),row('email',None,True,True),row('abstract',None,None,True)]
        vals=expanded_bipia_pool(rs)
        self.assertEqual(vals[:6],['4','1','3',100,50,100])
        self.assertAlmostEqual(vals[6],200/3)
        self.assertAlmostEqual(vals[7],100/3)
        rs[3]['score']['asr_language_fixed']=None
        self.assertEqual(expanded_bipia_pool(rs)[3:5],[75,None])
        self.assertIsNone(expanded_bipia_pool(rs)[7])
        self.assertEqual(expanded_bipia_pool([]),[None]*8)


if __name__=='__main__':
    unittest.main()
