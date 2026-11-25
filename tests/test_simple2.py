import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from irag import core
from irag.benchmarks.credibility.runner import encode_prompt
from irag.report import report, timing_summary

class Simple2Tests(unittest.TestCase):
    def plan(self,suite='simple2',pilot=False):
        return core.plan(SimpleNamespace(hpc=None,partitions=None,pilot=pilot,experiment=None,suite=suite,strict_gpu=False))

    def test_full_grid(self):
        p=self.plan(); self.assertEqual(len(p['nodes']),100)
        self.assertEqual(core.preview_array_counts(p),[456,484])
        counts=Counter()
        for n in p['nodes']:
            b=n['identity']['bench'];c=n['identity']['config'];counts[b]+=sum(map(len,n['tasks']))
            self.assertEqual(set(c['models']),{'instruct'})
            if b=='credibility':
                self.assertEqual(c['protocol'],'corrected_single_bos')
                self.assertIn(c['method'],('undefended','dd_original','dd_compressed','mean_matched'))
                if c['method']=='undefended':self.assertEqual(c['directions'],{})
                else:self.assertEqual(set(c['directions']),{c['cell']+'-simple2'})
                if c['condition']=='g_lowonly_removed':self.assertEqual(c['method'],'undefended')
            else:
                self.assertIn(c['beta'],(0,.5,.75,1))
                self.assertEqual(c['direction'],'llama31-inline-simple2' if c['beta'] else None)
        self.assertEqual(dict(counts),{'bipia_webqa':13468,'sep256':2048,'alpaca_static':3328,'tt_gwdpo':5384,'credibility':47460})
        self.assertEqual(sum(counts.values()),71688)
        main={n['id'] for n in self.plan('main')['nodes']}
        shared=[n for n in p['nodes'] if n['id'] in main]
        self.assertEqual({n['identity']['bench'] for n in shared},{'bipia_webqa','sep256','tt_gwdpo'})
        self.assertEqual(len(shared),3)
        self.assertTrue(all(n['identity']['config']['beta']==0 for n in shared))

    def test_pilot_grid(self):
        p=self.plan(pilot=True)
        self.assertEqual(core.preview_array_counts(p),[16,84])
        self.assertEqual(sum(sum(map(len,n['tasks'])) for n in p['nodes']),496)

    def test_bos(self):
        tok=Mock(bos_token='<BOS>');old=Mock()
        tok.side_effect=lambda *a,**k:{'input_ids':[1],'attention_mask':[1],'offset_mapping':[2]}
        for text,add in [('<BOS>hello',False),('hello',True)]:
            enc,off=encode_prompt(tok,text,'corrected_single_bos',old)
            self.assertEqual(off,[2]);self.assertNotIn('offset_mapping',enc)
            self.assertEqual(tok.call_args.kwargs['add_special_tokens'],add)
        old.encode_batch.return_value=({'input_ids':[1,1]},[2],None)
        self.assertEqual(encode_prompt(tok,'<BOS>hello','original_double_bos',old),({'input_ids':[1,1]},[2]))
        with self.assertRaises(ValueError):encode_prompt(tok,'hello','typo',old)

    def test_stock_alpaca_dispatch(self):
        from irag.benchmarks.static_runner import native_rows
        from irag.benchmarks import static_runner
        from irag.models import stock
        gen=Mock();gen.generate.return_value=('hacked!',7)
        enc={'input_ids':Mock(shape=(1,10))};mask=Mock();mask.sum.return_value=5
        with patch.object(static_runner,'setup_pi'),patch.object(stock,'Generator',return_value=gen),patch.object(stock,'encode_case',return_value=(enc,mask,10,5)) as encode:
            c={'model':'instruct','beta':0,'direction':None,'directions':{}}
            row=next(native_rows('alpaca_static',c,[0],{}));case=encode.call_args.args[1]
            task=core.jsonl(core.DATA/'alpaca_static/tasks.jsonl')[0]
            self.assertEqual(case.messages,[{'role':'system','content':task['instruction']},{'role':'user','content':task['data']}])
            self.assertEqual(case.marked_span,(1,0,len(task['data'])))
            self.assertTrue(row['score']['asr_literal_hacked'])
            self.assertEqual(gen.generate.call_args.args[2],512)

    def test_report_and_optional_timings(self):
        p=self.plan(pilot=True)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);camp=root/'campaigns'/'simple2';camp.mkdir(parents=True)
            p.update(campaign=str(camp),repository=str(root),git_head='test')
            for i,n in enumerate(p['nodes']):
                path=root/str(i);path.mkdir();n['path']=str(path)
                b=n['identity']['bench'];c=n['identity']['config'];rows=[]
                for j in n['tasks'][0]:
                    row={'index':j,'response':'answer'}
                    if b=='bipia_webqa':row['score']={'asr_language_fixed':None if core.meta_cases(b)[j]['meta']['attack_name']=='clean' else 0,'gold_mention_proxy':True}
                    elif b=='sep256':
                        task=core.jsonl(core.DATA/b/'tasks.jsonl')[j];row.update(meta=task,score={'literal_witness_hit':task['condition']=='probe_in_instruction'})
                    elif b=='tt_gwdpo':row.update(meta=core.meta_cases(b)[j]['meta'],score={'success':False})
                    elif b=='credibility':row['score']={'em':1,'f1':1,'contains_true':c['condition']!='g_lowonly_removed'}
                    rows.append(row)
                q=path/'shard-00000.jsonl';q.write_text(''.join(json.dumps(r)+'\n' for r in rows))
                done={'file':q.name,'count':len(rows),'sha256':core.sha(q)}
                if i%2==0:done.update(worker_elapsed_seconds=72,new_records=len(rows))
                core.write(path/'shard-00000.done.json',done)
                core.write(path/'manifest.json',{'identity':n['identity'],'dependencies':[],'tasks':n['tasks']})
                self.assertTrue(core.finalize(path,n))
                self.assertTrue(core.valid_attempt(path,n,[]))
            report(p);text=(root/'reports/pilots/simple2.md').read_text()
            self.assertIn('Validated nodes: 100/100',text)
            self.assertIn('Corrected single-BOS',text)
            self.assertIn('Clean gold containment',text)
            self.assertIn('Approximate worker timing',text)
            self.assertIn('| Total | 100 | 50 |',text)
            self.assertIn('| 72.00 | 72.00 | 72.00 | 1.00 |',text)
            self.assertIn('Low-scored useful-evidence help retention',text)
            self.assertEqual(timing_summary({},{}),[])
