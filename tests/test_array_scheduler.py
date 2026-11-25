import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from irag import core
from irag.array_worker import worker_argv


def node(name, count, deps=(), env='pi', stage='inference', bench='bipia_webqa'):
    return {'id':name, 'identity':{'bench':bench,'stage':stage,'config':{}},
            'tasks':[[i] for i in range(count)], 'env':env,
            'partitions':['gpu-l40-dchen'], 'deps':list(deps)}


class ArraySchedulerTests(unittest.TestCase):
    def main_plan(self, pilot):
        return core.plan(SimpleNamespace(hpc=None,partitions=None,pilot=pilot,
                         experiment=None,suite='main',strict_gpu=False))

    def test_real_grid(self):
        for pilot, arrays, tasks in [(True,12,278),(False,14,3645)]:
            p=self.main_plan(pilot)
            sizes=core.preview_array_counts(p)
            self.assertEqual((len(sizes),sum(sizes)),(arrays,tasks))
            self.assertLessEqual(max(sizes),1000)
            mapped=[]
            for layer in core.topological_layers(p['nodes']):
                for key,batch in core.array_batches(p,[(n,list(range(len(n['tasks']))),n['deps']) for n in layer]):
                    for n,i in batch:
                        mapped.append((n['id'],i))
                        self.assertEqual(key[0],n['env'])
                        self.assertEqual(key[1],tuple(n['partitions']))
                        self.assertEqual(key[6],tuple(sorted(n['deps'])))
            expected=[(n['id'],i) for n in p['nodes'] for i in range(len(n['tasks']))]
            self.assertCountEqual(mapped,expected)

    def test_submission_dispatch_dependencies_and_resume(self):
        # Force splitting one producer over two arrays; consumers must wait for BOTH.
        nodes=[node('a',3,stage='optimization',bench='adaptive_gcg'),
               node('b',1,stage='optimization',bench='adaptive_gcg'),
               node('x',1),node('y',1),
               node('e1',1,['a'],stage='evaluation',bench='adaptive_gcg'),
               node('e2',1,['a'],stage='evaluation',bench='adaptive_gcg'),
               node('e3',1,['b'],stage='evaluation',bench='adaptive_gcg')]
        with tempfile.TemporaryDirectory() as tmp, patch.object(core,'source_hash',return_value='source'),patch.object(core,'git_head',return_value='git'):
            root=Path(tmp)/'pilot_results';camp=Path(tmp)/'camp';camp.mkdir();snap=camp/'snapshot';snap.mkdir()
            p={'nodes':nodes,'profile':{'max_array_tasks':2,'cpus':4,'memory':'48G','walltime':'01:00:00','python':{'pi':'/usr/bin/python3'}},'cluster':'codenimbus','git_head':'git'}
            calls=[]
            def fake_sbatch(script,opts):
                job=str(100+len(calls));manifest=script.with_suffix('.json');data=core.read(manifest)
                saved=core.read(camp/'plan.json')
                for i,e in enumerate(data['entries']):
                    self.assertEqual(worker_argv(manifest,i)[-2:],[e['node'],str(e['shard'])])
                    self.assertTrue(next(n for n in saved['nodes'] if n['id']==e['node'])['path'])
                self.assertIn('--array=0-'+str(len(data['entries'])-1),opts)
                self.assertFalse(any('%' in opt for opt in opts if opt.startswith('--array=')))
                calls.append((job,data['entries'],opts));return job
            with patch.object(core,'sbatch',side_effect=fake_sbatch),contextlib.redirect_stdout(io.StringIO()):
                jobs,submitted=core.submit_arrays(p,root,camp,snap)
            self.assertEqual(len(submitted),6)
            self.assertEqual(len(jobs),6)
            a=nodes[0];b=nodes[1];self.assertEqual(len(a['jobs']),2)
            self.assertEqual(len(b['jobs']),1)
            self.assertEqual(nodes[2]['jobs'],nodes[3]['jobs'])
            self.assertEqual(nodes[4]['jobs'],nodes[5]['jobs'])
            self.assertNotEqual(nodes[4]['jobs'],nodes[6]['jobs'])
            for jid,entries,opts in calls:
                if jid==nodes[4]['job']:self.assertIn('--dependency=afterok:'+':'.join(a['jobs']),opts)
                if jid==nodes[6]['job']:self.assertIn('--dependency=afterok:'+b['job'],opts)
            m=core.read(Path(a['path'])/'manifest.json');self.assertEqual(m['jobs'],a['jobs'])
            with patch.object(core,'active',side_effect=lambda j:j==a['jobs'][1]):
                _,state,ids=core.allocate(a,[],root,'codenimbus',True)
                self.assertEqual(state,'active');self.assertEqual(ids,a['jobs'])
            # Old single-job manifests still work.
            m.pop('jobs');m['job']='999';core.write(Path(a['path'])/'manifest.json',m)
            with patch.object(core,'active',return_value=True):
                self.assertEqual(core.allocate(a,[],root,'codenimbus',True)[1:],('active',['999']))

    def test_missing_shards_only_and_invalid_graph(self):
        n=node('n',3)
        with tempfile.TemporaryDirectory() as tmp,patch.object(core,'source_hash',return_value='source'),patch.object(core,'git_head',return_value='git'):
            root=Path(tmp)/'pilot_results';camp=Path(tmp)/'camp';camp.mkdir();snap=camp/'snapshot';snap.mkdir()
            q,_,_=core.allocate(n,[],root,'codenimbus',True)
            f=q/'shard-00001.jsonl';f.write_text('{"index":1}\n');core.write(q/'shard-00001.done.json',{'file':f.name,'count':1,'sha256':core.sha(f)})
            p={'nodes':[n],'profile':{'max_array_tasks':10,'cpus':4,'memory':'48G','walltime':'01:00:00','python':{'pi':'python'}},'cluster':'codenimbus','git_head':'git'}
            with patch.object(core,'sbatch',return_value='123'),contextlib.redirect_stdout(io.StringIO()):
                core.submit_arrays(p,root,camp,snap)
            self.assertEqual([e['shard'] for e in core.read(camp/'array-0000.json')['entries']],[0,2])
            self.assertEqual(n['state'],'resume')
        with self.assertRaisesRegex(ValueError,'cyclic'):
            list(core.topological_layers([node('z',1,['z'])]))


if __name__=='__main__':unittest.main()
