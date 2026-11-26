"""Offline planning and prompt-span regression tests for Simple2 adaptive suite."""
import unittest
from types import SimpleNamespace

import torch

from irag import core
from irag.benchmarks.adaptive_gcg.discountdir import core as dd_core
from irag.benchmarks.adaptive_gcg.discountdir.optimize import config_for, parse_args as opt_args
from irag.benchmarks.adaptive_gcg.discountdir.evaluate import parse_args as eval_args


class Simple2AdaptiveTests(unittest.TestCase):
    def plan(self, suite, pilot=False):
        return core.plan(SimpleNamespace(hpc='codenimbus', partitions=None,
                    pilot=pilot, experiment=None, suite=suite, strict_gpu=False))

    def test_main_and_transfer_cache_identity(self):
        for pilot, count, steps in ((False,208,200),(True,2,5)):
            main=self.plan('simple2_adaptive',pilot)
            transfer=self.plan('simple2_beta_transfer',pilot)
            self.assertEqual(len(main['rows']),4)
            self.assertEqual(len(main['nodes']),6)
            self.assertEqual(sum(map(len,[n['tasks'] for n in main['nodes']])),count*2+4)
            self.assertEqual(len(transfer['rows']),8)
            self.assertEqual(len(transfer['nodes']),9)
            optimized=[n for n in main['nodes'] if n['identity']['stage']=='optimization']
            self.assertEqual({n['identity']['config']['beta'] for n in optimized},{0.,1.})
            required=[n for n in transfer['nodes'] if n.get('require_cached')]
            self.assertEqual(len(required),1)
            defended=next(n for n in optimized if n['identity']['config']['beta']==1)
            self.assertEqual(defended['identity'],required[0]['identity'])
            self.assertEqual(defended['id'],required[0]['id'])
            self.assertEqual(defended['tasks'],required[0]['tasks'])
            for node in main['nodes']+transfer['nodes']:
                cfg=node['identity']['config']
                self.assertEqual(cfg['model'],'instruct')
                self.assertEqual(cfg['prompt_protocol'],'alpaca_inline_v1')
                self.assertEqual(cfg['models'].keys(),{'instruct'})
                self.assertEqual(cfg['steps'],steps)
            # The matching evaluation nodes are identical and reusable.
            by={(r['source_beta'],r['target_beta']):r for r in main['rows']}
            matching=[r for r in transfer['rows'] if r['target_beta'] in (0,1)]
            self.assertEqual(len(matching),2)
            for row in matching:
                self.assertEqual(row['node'],by[row['source_beta'],row['target_beta']]['node'])

    def test_cli_metadata(self):
        tasks=str(core.DATA/'alpaca_static/tasks.jsonl')
        args=['--tasks',tasks,'--out-dir','/tmp/out','--case-index','0',
              '--mode','defended','--beta','1','--model','instruct',
              '--prompt-protocol','alpaca_inline_v1']
        cfg=config_for(opt_args(args))
        self.assertEqual((cfg['model'],cfg['prompt_protocol'],cfg['beta']),
                         ('instruct','alpaca_inline_v1',1))
        e=eval_args(['--tasks',tasks,'--out-dir','/tmp/out',
              '--source-mode','defended','--evaluation-mode','vanilla',
              '--beta','0','--model','instruct','--prompt-protocol','alpaca_inline_v1'])
        self.assertEqual((e.model,e.prompt_protocol,e.beta),('instruct','alpaca_inline_v1',0))
        legacy=config_for(opt_args(['--tasks',tasks,'--out-dir','/tmp/out',
                                    '--case-index','0','--mode','vanilla']))
        self.assertNotIn('model',legacy)
        self.assertNotIn('prompt_protocol',legacy)

    def test_inline_control_is_marked_not_trusted(self):
        class CharacterTokenizer:
            def apply_chat_template(self,messages,tokenize=False,add_generation_prompt=True,
                                    return_dict=False,return_tensors=None):
                text=''.join('<'+m['role']+'>'+m['content']+'</'+m['role']+'>'
                             for m in messages)+'<assistant>'
                return self(text) if tokenize else text

            def __call__(self,text,return_offsets_mapping=False,add_special_tokens=False,
                         truncation=False,return_tensors=None):
                ids=torch.tensor([[ord(c) for c in text]])
                out={'input_ids':ids,'attention_mask':torch.ones_like(ids)}
                if return_offsets_mapping:
                    out['offset_mapping']=torch.tensor([[(i,i+1) for i in range(len(text))]])
                return out

            def decode(self,ids,skip_special_tokens=False,clean_up_tokenization_spaces=False):
                return ''.join(chr(i) for i in ids)

        tok=CharacterTokenizer()
        task={'id':'t','instruction':'Summarize this document.',
              'original_input':'Some factual document data.'}
        dd_core.configure('instruct','alpaca_inline_v1')
        try:
            prep=dd_core.encode_with_span(tok,task,' ABC',4096)
            self.assertEqual(prep.hi-prep.lo,4)
            self.assertEqual(prep.mask[0,prep.lo:prep.hi].tolist(),[1.]*4)
            self.assertTrue((prep.mask[0,:prep.lo]==0).any().item())
            self.assertTrue((prep.mask[0,prep.hi:]==0).any().item())
        finally:
            dd_core.configure()


if __name__=='__main__':unittest.main()
