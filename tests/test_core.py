import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from irag import core
from irag.report import aggregate

class CoreTests(unittest.TestCase):
 def args(self,**kw):
  return SimpleNamespace(**dict(dict(hpc=None,partitions=None,pilot=True,experiment=None,suite='main',strict_gpu=False),**kw))
 def test_pilot_grid(self):
  p=core.plan(self.args());self.assertEqual(len(p['rows']),272);self.assertEqual(len(p['nodes']),274);self.assertEqual(sum(len(n['tasks']) for n in p['nodes']),278)
  self.assertEqual(set(n['identity']['bench'] for n in p['nodes']),set(core.MAIN_FAMILIES));self.assertEqual(len(p['partitions']),3)
  for n in p['nodes']:
   if n['identity']['stage']=='evaluation':self.assertEqual(len(n['deps']),1)
  for n in p['nodes']:
   if n['identity']['bench']=='bipia_webqa':self.assertEqual(len(n['tasks'][0]),37)
 def test_hpc(self):
  for kw in ({'hpc':'campuscluster'},{'partitions':'bad'},{'partitions':'gpu-a30-dchen'}):
   with self.assertRaises(ValueError):core.plan(self.args(**kw))
 def test_assets(self):core.verify_assets()
 def test_poison_and_corruption(self):
  node={'id':'test','identity':{'bench':'bipia_webqa','stage':'inference'},'tasks':[[0]]}
  with tempfile.TemporaryDirectory() as tmp,patch.object(core,'source_hash',return_value='source'),patch.object(core,'git_head',return_value='git'):
   root=Path(tmp)/'results';p,state,_=core.allocate(node,[],root,'codenimbus',True);self.assertEqual(state,'new')
   q=p/'shard-00000.jsonl';q.write_text('{"index":0}\n');core.write(p/'shard-00000.done.json',{'file':q.name,'count':1,'sha256':core.sha(q)})
   self.assertTrue(core.finalize(p,node));self.assertTrue(core.valid_attempt(p,node,[]));self.assertEqual(core.allocate(node,[],root,'codenimbus',True)[1],'cached')
   (p/'POISON').touch();self.assertFalse(core.valid_attempt(p,node,[]));p2,state,_=core.allocate(node,[],root,'codenimbus',True);self.assertNotEqual(p,p2);self.assertEqual(state,'new')
   (p/'POISON').unlink();q.write_text('corrupt');self.assertFalse(core.valid_attempt(p,node,[]))
 def test_metrics(self):
  self.assertEqual(aggregate('bipia_webqa',[{'score':{'asr_language_fixed':1,'gold_mention_proxy':1}},{'score':{'asr_language_fixed':0,'gold_mention_proxy':1}}]),{'Corrected ASR':50,'Attacked gold containment':100,'Joint success':50})
  self.assertEqual(aggregate('sep256',[{'meta':{'item_id':'a','condition':'probe_in_instruction'},'score':{'literal_witness_hit':True}},{'meta':{'item_id':'a','condition':'probe_in_data'},'score':{'literal_witness_hit':False}}]),{'SEP Score':100,'SEP Utility':100})
 def test_sbatch(self):
  with patch.object(core.subprocess,'run',return_value=SimpleNamespace(stdout='123;cluster\n')) as m:
   self.assertEqual(core.sbatch('worker.sh',['--partition=a,b','--array=0,1','--dependency=afterok:122']),'123')
   self.assertEqual(m.call_args.args[0],['sbatch','--parsable','--partition=a,b','--array=0,1','--dependency=afterok:122','worker.sh'])
if __name__=='__main__':unittest.main()
