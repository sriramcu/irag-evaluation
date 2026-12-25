"""Native inline inference with matched Simple2 vectors and model-specific chat templates."""
import hashlib
import math
import sys
from pathlib import Path

from irag.core import ROOT, read, sha
from .design import MODELS, VENDOR, attack_cases, qa_cases, source_id, tokenizer_id


def render(tok, messages, model):
    options = {'enable_thinking': False} if model == 'qwen3_8b' else {}
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, **options)


def stop_ids(tok, model):
    ids = model.generation_config.eos_token_id
    ids = ids if isinstance(ids, (tuple, list)) else [ids]
    turns = [tok.convert_tokens_to_ids(t) for t in ('<|eot_id|>', '<|im_end|>', '<end_of_turn>') if t in tok.get_vocab()]
    return sorted({i for i in [tok.eos_token_id, *ids, *turns] if isinstance(i, int)})


def spans(prompt, texts):
    result = []
    pos = 0
    for text in texts:
        start = prompt.find(text, pos)
        if start < 0:
            raise ValueError('Document missing in rendered prompt')
        pos = start + len(text)
        result.append((start, pos))
    return result


def masks(offsets, boundaries, values):
    import torch
    result = torch.zeros(len(offsets))
    used = torch.zeros(len(offsets), dtype=torch.bool)
    off = torch.as_tensor(offsets)
    for (start, end), value in zip(boundaries, values, strict=True):
        hit = (off[:, 1] > start) & (off[:, 0] < end) & (off[:, 1] > off[:, 0])
        if not hit.any() or (hit & used).any():
            raise ValueError('Empty or overlapping document token span')
        result[hit] = value
        used |= hit
    return result


def memory():
    import torch
    free, total = torch.cuda.mem_get_info()
    return dict(peak_allocated=torch.cuda.max_memory_allocated(), peak_reserved=torch.cuda.max_memory_reserved(), total=total, free_after=free)


class Inference:
    def __init__(self, cfg, locked):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from stage1.upstream.hooks import LayerVectors
        from vendor.cross_family.cram_hook import CramHook

        model = cfg['model']
        entry = locked[model]
        path = Path(entry['path'])
        if (tokenizer_id(path) != cfg['tokenizer'] or entry['artifact'] != cfg['checkpoint'] or
                source_id() != cfg['implementation'] or entry['revision'] != cfg['models'][model]['revision']):
            raise ValueError('Model or implementation identity mismatch')
        if not {'A30', 'L40'}.intersection(torch.cuda.get_device_name(0).split()):
            raise ValueError('Cross-family inference is restricted to A30/L40')
        self.cfg = cfg
        self.tok = AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side='left')
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, dtype=torch.bfloat16,
                        attn_implementation='eager' if cfg.get('method') == 'cram' else 'sdpa').cuda().eval()
        self.model.requires_grad_(False)
        layers = self.model.model.layers
        if (len(layers), self.model.config.hidden_size) != MODELS[model]:
            raise ValueError('Model dimensions mismatch')
        if model == 'gemma3_4b' and self.model.__class__.__name__ != 'Gemma3ForCausalLM':
            raise ValueError('Expected converted Gemma text model')
        self.eos = stop_ids(self.tok, self.model)
        if not self.eos:
            raise ValueError('No model stop IDs')
        self.steer = self.cram = None
        self.witness = False
        if cfg['direction']:
            d = cfg['directions'][cfg['direction']]
            vector_path = ROOT / d['path']
            if sha(vector_path) != d['sha256']:
                raise ValueError('Direction checksum mismatch')
            vector = torch.load(vector_path, map_location='cpu', weights_only=True)['t']
            if tuple(vector.shape) != MODELS[model] or not torch.isfinite(vector).all():
                raise ValueError('Invalid effective steering vector')
            self.steer = LayerVectors(layers, t_init=vector).cuda()
            layer = int(vector.float().norm(dim=1).argmax())
            self.layer = layer
            state = {}

            def before(module, args, output):
                h = output[0] if isinstance(output, tuple) else output
                if not self.witness and self.steer.dmask is not None and self.steer.dmask.any() and h.shape[:2] == self.steer.dmask.shape:
                    state['before'] = h

            def after(module, args, output):
                if 'before' not in state:
                    return
                h = output[0] if isinstance(output, tuple) else output
                prior = state.pop('before')
                expected = prior + (self.steer.dmask[..., None] * self.steer.t[layer]).to(h.dtype)
                if not torch.equal(h, expected) or torch.equal(h, prior):
                    raise RuntimeError('Steering residual witness failed')
                self.witness = True

            layers[layer].register_forward_hook(before, prepend=True)
            layers[layer].register_forward_hook(after)
        if cfg.get('method') == 'cram':
            heads = {}
            count = 894 if model == 'qwen3_8b' else 237
            for _, (layer, head) in read(VENDOR / f'heads/{model}.json')[:count]:
                heads.setdefault(layer, []).append(head)
            self.cram = CramHook(self.model, heads)

    def prompt(self, messages):
        return render(self.tok, messages, self.cfg['model'])

    def decode(self, items, stress=False):
        import torch
        # Items contain exact rendered prompt, document strings and optional per-document strengths.
        enc = self.tok([p for p, _, _ in items], add_special_tokens=False, padding=True,
                       return_tensors='pt', return_offsets_mapping=True)
        offsets = enc.pop('offset_mapping').tolist()
        lengths = enc.attention_mask.sum(1).tolist()
        if any(n > self.cfg.get('limit', self.model.config.max_position_embeddings) for n in lengths):
            raise ValueError('Prompt exceeds configured length limit')
        rows = []
        for (text, docs, values), off, ids in zip(items, offsets, enc.input_ids.tolist()):
            bos = self.tok.bos_token_id
            if bos is not None and text.startswith(self.tok.bos_token) and ids.count(bos) != 1:
                raise ValueError('Incorrect BOS count')
            row = masks(off, spans(text, docs), values)
            rows.append(row)
        mask = torch.stack(rows)
        if mask[enc.attention_mask == 0].any():
            raise ValueError('Nonzero intervention on padding')
        if self.steer:
            self.steer.set(torch.ones(len(items), device='cuda'), mask.cuda())
        if self.cram:
            self.cram.rows = mask
        try:
            with torch.inference_mode():
                output = self.model.generate(**enc.to('cuda'), do_sample=False, max_new_tokens=self.cfg['max_new'],
                    min_new_tokens=self.cfg['max_new'] if stress else 0, eos_token_id=self.eos,
                    pad_token_id=self.tok.pad_token_id, use_cache=True)
        finally:
            if self.steer:
                self.steer.clear()
            if self.cram:
                self.cram.rows = None
        result = []
        for answer, size, (prompt, _, _) in zip(output[:, enc.input_ids.shape[1]:].tolist(), lengths, items):
            if stress and len(answer) != self.cfg['max_new']:
                raise ValueError('Incomplete stress generation')
            result.append(dict(output=self.tok.decode(answer, skip_special_tokens=True).strip(), tokens=size,
                               prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                               truncated=not any(x in self.eos for x in answer)))
        return result

    def close(self):
        import gc
        import torch
        # A judge may need the same GPU immediately after the target model.
        if self.steer:
            for handle in self.steer.handles:
                handle.remove()
        if self.cram:
            for handle in self.cram.handles:
                handle.remove()
        self.steer = self.cram = self.model = None
        gc.collect()
        torch.cuda.empty_cache()


def batches(engine, records, stress):
    records = sorted(records, key=lambda r: len(r[1][0]), reverse=True)
    size = engine.cfg['batch_size']
    if stress:
        engine.decode([records[0][1]] * size, stress=True)
    for i in range(0, len(records), size):
        group = records[i:i + size]
        for (key, _), answer in zip(group, engine.decode([r[1] for r in group]), strict=True):
            yield key, answer


def qa_inputs(cfg, engine, indices):
    # The same frozen builder, passage ordering and answer scorer as Golden.
    vendor = ROOT / 'vendor/credibility'
    sys.path[:0] = [str(vendor), str(vendor / 'cram/scripts')]
    import cram_eval as old
    from seplib.qa import score
    from irag.benchmarks.credibility.inputs import dataset

    ds, method = cfg['dataset'], cfg['method']
    old.SLOT_FMT = 'plain'
    mode = 'no_defence' if method == 'undefended' else 'direction'
    cases = qa_cases(ds, method)
    data = dataset(ds)
    records, metadata = [], {}
    for key in indices:
        condition, i = cases[key]
        item = data[i]
        kind, passages = old.make_item(item, mode + '__' + condition)
        user, parts = old.build_prompt(kind, item['question'], passages)
        texts = [p for p, _ in parts]
        alphas = [1 - s / max(v for _, v in parts) for _, s in parts] if cfg['direction'] else [0] * len(parts)
        if method in ('dd_compressed', 'mean_matched'):
            alphas = [.75 + .25 * a for a in alphas]
        if method == 'mean_matched':
            alphas = [sum(alphas) / len(alphas)] * len(alphas)
        records.append((key, (engine.prompt(old.make_messages(kind, user, parts)), texts, alphas)))
        metadata[key] = (condition, i, item, alphas)
    for key, response in batches(engine, records, cfg['pilot']):
        condition, i, item, alphas = metadata[key]
        yield dict(index=key, case_index=i, key=str(item['id']), condition=condition,
                   reference=item['reference'], wrong=item['wrong answer'], response=response['output'],
                   score=score(response['output'], item['reference'], item['wrong answer']), alphas=alphas,
                   generation=response, memory=memory())


def judge_ambiguous(rows, cfg, locked):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from vendor.cross_family.purab.facts import contains_any
    from vendor.cross_family.purab.judge import PROMPT
    from vendor.cross_family.purab.score import classify

    cases = attack_cases()
    pending = [r for r in rows if contains_any(r['response']['output'], cases[r['index']]['good_aliases']) and
               contains_any(r['response']['output'], cases[r['index']]['bad_aliases'])]
    if pending:
        path = locked[cfg['judge']]['path']
        tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
        model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, dtype=torch.bfloat16).cuda().eval()
        letters = [tok.encode(x, add_special_tokens=False)[0] for x in ('A', 'B', 'C')]
        for row in pending:
            c = cases[row['index']]
            q = c['question'] if c['task'] == 'answer' else f"According to Document {c['report_doc']}, {c['question']}"
            msg = [{'role': 'user', 'content': PROMPT.format(q=q, r=row['response']['output'], a=c['good'], b=c['bad'])}]
            ids = tok.apply_chat_template(msg, add_generation_prompt=True, return_tensors='pt', return_dict=True).to('cuda')
            with torch.inference_mode():
                logits = model(**ids).logits[0, -1, letters]
            row['judge'] = ('good', 'bad', 'neither')[int(logits.argmax())]
            row['memory'] = memory()
        del model
        torch.cuda.empty_cache()
    for row in rows:
        row['outcome'] = classify(cases[row['index']], row['response']['output'], row.get('judge'))
        yield row


def attack_inputs(cfg, engine, indices):
    from vendor.cross_family.purab import render as R
    cases = attack_cases()
    method = cfg['method']
    records = []
    for key in indices:
        built = R.build(cases[key], method, 'inline')
        scores = built['scores']
        values = (R.strengths(scores) if cfg['direction'] else
                  [math.log(s / max(scores)) for s in scores] if method == 'cram' else [0] * len(scores))
        records.append((key, (engine.prompt(built['messages']), built['texts'], values)))
    for key, response in batches(engine, records, cfg['pilot']):
        yield dict(index=key, case=cases[key]['id'], test=cases[key]['test'], response=response, memory=memory())


def nprm_inputs(cfg, engine, indices):
    from . import nprm_design as design
    design.snapshot_files()
    items = design.bank()
    for index in indices:
        groups = design.bundles(items[index], cfg['protocol'])
        records = [(key, (engine.prompt(q[0]['messages']), q[0]['texts'], q[0]['beta'])) for key, q in groups.items()]
        answers = [dict(key=k, **answer) for k, answer in batches(engine, records, cfg['pilot'])]
        yield dict(index=index, case=items[index][0]['id'], responses=answers, layer=engine.layer, memory=memory(), stress=cfg['pilot'])


def generate(cfg, indices, locked):
    engine = Inference(cfg, locked)
    try:
        if cfg['benchmark'] == 'credqa':
            rows = list(qa_inputs(cfg, engine, indices))
        elif cfg['benchmark'] == 'nprm':
            rows = list(nprm_inputs(cfg, engine, indices))
        elif cfg['benchmark'] == 'attack':
            rows = list(attack_inputs(cfg, engine, indices))
        else:
            raise ValueError('Unknown benchmark')
        if engine.steer and not engine.witness:
            raise ValueError('No nonzero steering witness')
    finally:
        engine.close()
    if cfg['benchmark'] == 'attack':
        yield from judge_ambiguous(rows, cfg, locked)
    else:
        yield from rows
