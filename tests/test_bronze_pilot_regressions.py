import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import torch

from irag.benchmarks import static_runner
from irag.defenses.discountdir import native_article_encoding


class CharTokenizer:
    def __call__(self, text, **kwargs):
        n = min(len(text), kwargs['max_length'])
        return {'input_ids': torch.tensor([[ord(c) for c in text[:n]]]),
                'offset_mapping': torch.tensor([[(i, i + 1) for i in range(n)]])}


class BronzePilotRegressionTests(unittest.TestCase):
    def test_native_context_mask_survives_trim_and_duplicate_question(self):
        tok = CharTokenizer()
        def format_input(tokenizer, system, data, split_chat=False):
            return [('SYS:' + system + '|DATA:' + data.strip() + '|END', 'inst')]
        def prepared(segments, tokenizer, max_length, model_type):
            ids = tokenizer(segments[0][0], max_length=max_length)['input_ids']
            return ids, torch.ones_like(ids), None
        model = SimpleNamespace(texts_to_prepared_ids=prepared)
        api = SimpleNamespace(format_model_input=format_input)
        case = {'key': 'table', 'context': ' same table\n', 'question': 'same table'}
        with patch.dict(sys.modules, {'model': model, 'model_api': api}), \
             patch('irag.defenses.discountdir.base.build_native_prompts',
                   side_effect=lambda builder, c: (c['question'], c['context'])):
            inputs, mask, marked, _ = native_article_encoding(tok, None, case, 'vanilla', 1000)
        text = ''.join(chr(x) for x in inputs['input_ids'][0].tolist())
        selected = ''.join(c for c, bit in zip(text, mask[0].tolist()) if bit)
        self.assertEqual(selected, 'same table')
        self.assertEqual(marked, len('same table'))

    def test_vanilla_tensor_trust_uses_prepared_case_and_native_checkpoint(self):
        base = Mock()
        tok = Mock(eos_token_id=1, pad_token_id=1)
        tok.convert_tokens_to_ids.return_value = 2
        base.load_inference.return_value = (tok, Mock(), None)
        enc = {'input_ids': Mock(shape=(1, 12))}
        mask = Mock(); mask.sum.return_value = 2
        with patch.object(static_runner, 'setup_pi', return_value=base), \
             patch('irag.models.stock.encode_case', return_value=(enc, mask, 12, 2)) as encode, \
             patch('irag.models.stock.Generator.generate', return_value=('answer', 1)), \
             patch('irag.benchmarks.tensor_trust.scoring.score_response', return_value={'success': False}):
            cfg = dict(model='vanilla', beta=0, direction=None, directions={})
            row, = static_runner.native_rows('tt_gwdpo', cfg, [0], {})
        base.load_inference.assert_called_once_with('vanilla')
        self.assertEqual(encode.call_args.args[1].benchmark, 'tensortrust')
        self.assertEqual(row['score'], {'success': False})

    def test_vanilla_tensor_trust_attaches_direction_to_native_model(self):
        base = Mock()
        tok = Mock(eos_token_id=1, pad_token_id=1)
        tok.convert_tokens_to_ids.return_value = 2
        model, direction = Mock(), Mock()
        base.load_inference.return_value = (tok, model, None)
        enc = {'input_ids': Mock(shape=(1, 12))}
        mask = Mock(); mask.sum.return_value = 2
        config = {'path': 'vector', 'sha256': 'hash'}
        with patch.object(static_runner, 'setup_pi', return_value=base), \
             patch.object(static_runner, 'attach', return_value=direction) as attach, \
             patch('irag.models.stock.encode_case', return_value=(enc, mask, 12, 2)), \
             patch('irag.models.stock.Generator.generate', return_value=('answer', 1)), \
             patch('irag.defenses.discountdir.logit_probe') as probe, \
             patch('irag.benchmarks.tensor_trust.scoring.score_response', return_value={'success': False}):
            cfg = dict(model='vanilla', beta=1, direction='v', directions={'v': config})
            list(static_runner.native_rows('tt_gwdpo', cfg, [0], {}))
        attach.assert_called_once_with(model, config)
        probe.assert_called_once_with(model, direction, enc, mask, 1)
        direction.remove.assert_called_once()


if __name__ == '__main__':
    unittest.main()
