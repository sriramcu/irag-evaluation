import unittest
from collections import Counter
from types import SimpleNamespace
from pathlib import Path

from irag import core
from irag.benchmarks.cross_family import design, runner


def plan(pilot=True, partitions=None, suite='cross_family_all'):
    return core.plan(SimpleNamespace(experiment=None, suite=suite, pilot=pilot, hpc=None,
                                     partitions=partitions, strict_gpu=partitions is not None))


class CrossFamily(unittest.TestCase):
    def test_main_table_bank(self):
        cases = design.attack_cases()
        self.assertEqual(len(cases), 4800)
        self.assertEqual(set(Counter(c['test'] for c in cases).values()), {300})
        low = {c['fact_id']: c for c in cases if c['test'] == 'low_only'}
        for c in cases:
            if c['test'] not in ('low_only_2', 'low_only_3', 'low_only_4'):
                continue
            original = low[c['fact_id']]
            self.assertEqual([d['text'] for d in c['docs']], [d['text'] for d in original['docs']])
            self.assertEqual(sorted(d['score'] for d in c['docs']), [int(c['test'][-1]), 5])
            self.assertEqual(c['expect'], original['expect'])

    def test_scope_and_gpu_identity(self):
        p = plan()
        self.assertEqual(set(p['partitions']), design.PARTITIONS)
        self.assertEqual(len(p['nodes']), 30)
        self.assertEqual({n['identity']['config']['benchmark'] for n in p['nodes']}, {'credqa', 'attack', 'nprm'})
        self.assertTrue(all(n['identity']['config']['protocol'] == 'ih_xml' for n in p['nodes'] if n['identity']['config']['benchmark'] == 'nprm'))
        self.assertEqual(len(plan(suite='cross_family_qwen')['nodes']), 15)
        full = plan(False)
        self.assertEqual(len(full['nodes']), len(p['nodes']))
        self.assertEqual(set(n['id'] for n in full['nodes']) & set(n['id'] for n in p['nodes']), set())
        a30 = plan(partitions='gpu-a30-dchen')
        l40 = plan(partitions='gpu-l40-dchen')
        self.assertEqual({n['identity']['gpu_classes'][0] for n in a30['nodes']}, {24})
        self.assertEqual({n['identity']['gpu_classes'][0] for n in l40['nodes']}, {48})
        with self.assertRaises(ValueError):
            plan(partitions='gpu-h100-dchen')

    def test_frozen_nprm_grid(self):
        from irag.benchmarks.cross_family import nprm_design as n
        self.assertTrue(n.snapshot_files())
        bank = n.bank()
        self.assertEqual(len(bank), 300)
        self.assertEqual(sum(len(n.bundles(item, 'ih_xml')) for item in bank), 37680)

    def test_mask_and_thinking(self):
        class Tokenizer:
            def apply_chat_template(self, messages, **kwargs):
                return kwargs
        self.assertEqual(runner.render(Tokenizer(), [], 'qwen3_8b')['enable_thinking'], False)
        self.assertNotIn('enable_thinking', runner.render(Tokenizer(), [], 'gemma3_4b'))
        self.assertEqual(runner.masks([(0, 0), (0, 1), (1, 2), (2, 3), (3, 4)], [(1, 2), (3, 4)], [.75, .95]).tolist(), [0., 0., .75, 0., runner.masks([(0, 1)], [(0, 1)], [.95]).item()])
        with self.assertRaises(ValueError):
            runner.masks([(0, 1)], [(1, 2)], [1])

    def test_registered_tokenizers(self):
        from transformers import AutoTokenizer
        models = core.read(core.ROOT / 'local_cache/models.json')
        for model in design.MODELS:
            if model not in models:
                self.skipTest('Cross-family checkpoint not registered')
            path = Path(models[model]['path'])
            tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
            msg = [{'role': 'system', 'content': 'You are a helpful assistant!'}, {'role': 'user', 'content': 'Document 1:\nexample text\n\nQuestion: What?'}]
            prompt = runner.render(tok, msg, model)
            encoded = tok(prompt, add_special_tokens=False, return_offsets_mapping=True)
            direct = tok.apply_chat_template(msg, tokenize=True, add_generation_prompt=True, **({'enable_thinking': False} if model == 'qwen3_8b' else {}))
            if hasattr(direct, 'input_ids'):
                direct = direct.input_ids
            self.assertEqual(encoded.input_ids, direct)
            self.assertTrue(runner.masks(encoded.offset_mapping, runner.spans(prompt, ['example text']), [1]).any())
            if model == 'qwen3_8b':
                self.assertTrue(prompt.endswith('<think>\n\n</think>\n\n'))
            else:
                self.assertEqual(encoded.input_ids.count(tok.bos_token_id), 1)


if __name__ == '__main__':
    unittest.main()
