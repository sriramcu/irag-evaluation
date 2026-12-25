"""CPU-only render and token-mask preflight for all planned pilot records."""
import argparse
from types import SimpleNamespace
from unittest.mock import patch

from irag.core import plan
from irag.benchmarks.cross_family import runner


class Inventory:
    def __init__(self, cfg, path):
        from transformers import AutoTokenizer
        self.cfg = cfg
        self.tok = AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side='left')
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.layer = 0
        self.longest = 0
        self.count = 0

    def prompt(self, messages):
        return runner.render(self.tok, messages, self.cfg['model'])

    def decode(self, items, stress=False):
        import torch
        enc = self.tok([p for p, _, _ in items], add_special_tokens=False, padding=True,
                       return_tensors='pt', return_offsets_mapping=True)
        for (prompt, docs, vals), offsets, attention, ids in zip(items, enc.offset_mapping, enc.attention_mask, enc.input_ids):
            mask = runner.masks(offsets, runner.spans(prompt, docs), vals)
            if mask[attention == 0].any():
                raise ValueError('Padding received a steering strength')
            n = int(attention.sum())
            self.longest = max(n, self.longest)
            if n > self.cfg.get('limit', 32768):
                raise ValueError('Pilot token budget exceeded')
            bos = self.tok.bos_token_id
            if bos is not None and prompt.startswith(self.tok.bos_token) and int((ids == bos).sum()) != 1:
                raise ValueError('BOS mismatch')
        self.count += len(items)
        return [dict(output='', tokens=int(x.sum()), prompt_sha256='', truncated=False) for x in enc.attention_mask]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', default='cross_family_all')
    args = parser.parse_args()
    p = plan(SimpleNamespace(experiment=None, suite=args.suite, pilot=True, hpc=None,
                             partitions='gpu-a30-dchen,gpu-l40-dchen', strict_gpu=False))
    handlers = {'credqa': runner.qa_inputs, 'attack': runner.attack_inputs, 'nprm': runner.nprm_inputs}
    with patch.object(runner, 'memory', return_value={}):
        for node in p['nodes']:
            cfg = node['identity']['config']
            engine = Inventory(cfg, p['locked_models'][cfg['model']]['path'])
            rows = list(handlers[cfg['benchmark']](cfg, engine, cfg['selection']))
            if len(rows) != len(cfg['selection']):
                raise ValueError('Pilot selection mismatch')
            print(cfg['model'], cfg['benchmark'], cfg.get('dataset', ''), cfg.get('method', cfg.get('protocol')),
                  'rows', len(rows), 'rendered incl stress', engine.count, 'max tokens', engine.longest, flush=True)


if __name__ == '__main__':
    main()
