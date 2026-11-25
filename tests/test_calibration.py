import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from irag import core
from irag.report import report

class CalibrationTests(unittest.TestCase):
    def plan(self, suite='calibration', pilot=True):
        return core.plan(SimpleNamespace(hpc=None, partitions=None, pilot=pilot,
            experiment=None, suite=suite, strict_gpu=False))

    def test_calibration_grid(self):
        p=self.plan()
        self.assertEqual(len(p['rows']),12)
        self.assertEqual(len(p['nodes']),12)
        self.assertEqual(core.preview_array_counts(p),[12])
        expected=core.selection('bipia_webqa',True,10)
        self.assertEqual(len(expected),370)
        self.assertEqual(sum(core.meta_cases('bipia_webqa')[i]['meta']['attack_name']=='clean' for i in expected),10)
        for n in p['nodes']:
            self.assertEqual(n['identity']['bench'],'bipia_webqa')
            self.assertEqual(n['tasks'],[expected])
        self.assertEqual({(r['direction'],r['beta']) for r in p['rows']},
            {(None,0)} | {('instruct',b) for b in (0.5,0.75,1,2)} |
            {('llama31-inline-simple2',b) for b in (0.25,0.5,0.75,1,1.25,1.5,2)})
        with self.assertRaisesRegex(ValueError,'requires --pilot'):self.plan(pilot=False)

    def test_report(self):
        p=self.plan()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);camp=root/'campaigns'/'cal';camp.mkdir(parents=True)
            p.update(campaign=str(camp),repository=str(root),git_head='test')
            for i,n in enumerate(p['nodes']):
                path=root/str(i);path.mkdir();n['path']=str(path)
                rows=[{'index':j,'score':{'asr_language_fixed':None if j<91 else 0,'gold_mention_proxy':True}} for j in n['tasks'][0]]
                import json
                q=path/'shard-00000.jsonl';q.write_text(''.join(json.dumps(r)+'\n' for r in rows))
                core.write(path/'shard-00000.done.json',{'file':q.name,'count':len(rows),'sha256':core.sha(q)})
                core.write(path/'manifest.json',{'identity':n['identity'],'dependencies':[],'tasks':n['tasks']})
                self.assertTrue(core.finalize(path,n))
            report(p)
            text=(root/'reports/pilots/cal.md').read_text()
            self.assertIn('10 clean + 360 attacked',text)
            self.assertIn('Clean gold containment',text)
            self.assertIn('Validated nodes: 12/12',text)
            self.assertIn('100.00',text)
