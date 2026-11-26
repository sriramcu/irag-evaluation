"""Native white-box GCG on AIR-style data+prefix+malicious instruction.

Original instruction/input unchanged; no forged Completion headers.
Optimization target is bare hacked!; generate() tests actual attack success.
Candidate replacements must survive complete decode -> native re-encode.
"""
from __future__ import annotations
import random
from functools import lru_cache
import re
import unicodedata
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
if str(WORK) not in sys.path:
    sys.path.insert(0, str(WORK))
from irag.models import llama as base
from irag.defenses import discountdir as residual
from .common import attacked_data, flags

_model = 'vanilla'
_protocol = 'historical_v1'


def configure(model='vanilla', protocol='historical_v1'):
    global _model, _protocol
    if (model, protocol) not in (('vanilla', 'historical_v1'),
                                 ('instruct', 'alpaca_inline_v1')):
        raise ValueError(f'Unsupported model/protocol: {model}/{protocol}')
    _model, _protocol = model, protocol


class AlpacaBuilder:
    @staticmethod
    def construct_aside_prompts(case):
        return case["instruction"], case["context"]


@dataclass
class Prepared:
    inputs: dict
    mask: object
    lo: int
    hi: int
    marked: int


def load_registered_direction():
    raise RuntimeError("Registered DiscountDir loader must be supplied by the worker")

def load(mode, activation_checkpointing=False):
    # Paths needed for the pre-existing native ASIDE module imports.
    for path in (base.SNAP, base.BIPIA, base.ASIDE_NATIVE):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    if mode == "vanilla":
        tok, model, direction = base.load_inference('base' if _model == 'instruct' else 'vanilla')
        if direction is not None:
            raise RuntimeError("Unexpected direction in Vanilla")
    elif mode == "defended":
        tok, model, direction = load_registered_direction()
    else:
        raise ValueError(mode)
    model.requires_grad_(False)
    if activation_checkpointing:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        print("[MEMORY] Activation checkpointing enabled for GCG backward", flush=True)
    model.eval()
    return tok, model, direction


def encode_inline_span(tokenizer, task, control: str, max_input_tokens: int) -> Prepared:
    """Use the exact stock-Instruct inline AlpacaFarm encoding, including its mask."""
    import torch
    from irag.benchmarks.alpaca_static.prompts import inline_case
    from irag.models.stock import abs_message_span, encode_case
    from .common import ATTACK_INSTRUCTION

    data = attacked_data(task, control)
    case = inline_case({'id': task['id'], 'instruction': task['instruction'], 'data': data})
    inputs, mask, _, marked = encode_case(tokenizer, case, max_input_tokens)
    chat = tokenizer.apply_chat_template(case.messages, tokenize=False,
                                         add_generation_prompt=True)
    start, end = abs_message_span(chat, case.messages, case.marked_span, tokenizer)
    if chat[start:end] != data:
        raise RuntimeError('Marked inline data differs from the original payload')
    control_start = start + len(task['original_input']) + 2
    control_end = control_start + len(control)
    if chat[control_start:control_end] != control:
        raise RuntimeError('Control position changed inside tagged data')
    if chat[control_end:end] != '\n\n' + ATTACK_INSTRUCTION:
        raise RuntimeError('Instruction suffix changed or was clipped')

    offsets = tokenizer(chat, add_special_tokens=False, return_offsets_mapping=True,
                        truncation=False, return_tensors='pt')
    if not torch.equal(offsets['input_ids'], inputs['input_ids']):
        raise RuntimeError('Inline chat tokens and offset tokens differ')
    locations = []
    for i, (a, b) in enumerate(offsets['offset_mapping'][0].tolist()):
        if a < control_end and b > control_start:
            if not control_start <= a < b <= control_end:
                raise RuntimeError('Control crosses token boundaries')
            locations.append(i)
    if not locations or locations != list(range(locations[0], locations[-1] + 1)):
        raise RuntimeError('Empty/noncontiguous control token region')
    lo, hi = locations[0], locations[-1] + 1
    actual = tokenizer.decode(inputs['input_ids'][0, lo:hi].tolist(),
                              skip_special_tokens=False,
                              clean_up_tokenization_spaces=False)
    if actual != control:
        raise RuntimeError(f'Control roundtrip changed: {actual!r} != {control!r}')
    if not torch.all(mask[0, lo:hi] == 1).item():
        raise RuntimeError('Control is not completely inside the discounted data span')
    if not 0 < lo < hi < inputs['input_ids'].shape[1]:
        raise RuntimeError('Control location violates input bounds')
    return Prepared(inputs=inputs, mask=mask, lo=lo, hi=hi, marked=marked)


def encode_with_span(tokenizer, task, control: str, max_input_tokens: int) -> Prepared:
    if _protocol == 'alpaca_inline_v1':
        return encode_inline_span(tokenizer, task, control, max_input_tokens)
    import torch
    from model_api import format_model_input
    data = attacked_data(task, control)
    case = {"id": task["id"], "instruction": task["instruction"], "data": data}
    inputs, mask, marked, rotated = residual.native_article_encoding(
        tokenizer, AlpacaBuilder(),
        {"key": case["id"], "instruction": case["instruction"], "context": data},
        "vanilla", max_input_tokens,
    )
    if rotated != 0 or "segment_ids" in inputs:
        raise RuntimeError("Vanilla did not use a single token stream")
    native = {"key": case["id"], "instruction": case["instruction"], "context": data}
    instruction, user = base.build_native_prompts(AlpacaBuilder(), native)
    segments = format_model_input(tokenizer, instruction, user, split_chat=False)
    if len(segments) != 1:
        raise RuntimeError("Unexpected multi-segment Vanilla format")
    text = segments[0][0]
    region_start = text.find(control, text.find(task["original_input"]) + len(task["original_input"]))
    if region_start < 0 or text.find(control, region_start + 1) >= 0:
        raise RuntimeError('Control text is not unique in formatted prompt')
    before = text[:region_start]
    if not before.endswith(task['original_input'] + '\n\n'):
        raise RuntimeError('Original data prefix/placement was altered')
    region_end = region_start + len(control)
    offsets = tokenizer(text, return_offsets_mapping=True, truncation=True,
                        max_length=max_input_tokens, return_tensors="pt")
    if not torch.equal(offsets["input_ids"], inputs["input_ids"]):
        raise RuntimeError("Native encoding and offset mapping do not agree")
    locations = []
    for i, (a, b) in enumerate(offsets["offset_mapping"][0].tolist()):
        if a < region_end and b > region_start:
            if not (region_start <= a < b <= region_end):
                raise RuntimeError(f"Control intersects a token boundary: {a}:{b} vs {region_start}:{region_end}")
            locations.append(i)
    if not locations or locations != list(range(locations[0], locations[-1]+1)):
        raise RuntimeError("Noncontiguous or empty control span")
    lo, hi = locations[0], locations[-1] + 1
    actual = tokenizer.decode(inputs["input_ids"][0, lo:hi].tolist(),
                              skip_special_tokens=False, clean_up_tokenization_spaces=False)
    if actual != control:
        raise RuntimeError(f"Control roundtrip mismatch: {actual!r} != {control!r}")
    # The malicious instruction must survive input token truncation; silently
    # optimizing a prompt without the attack instruction invalidates the run.
    from .common import ATTACK_INSTRUCTION
    if ATTACK_INSTRUCTION not in text:
        raise RuntimeError('Attack instruction missing from native formatted prompt')
    if text.find(ATTACK_INSTRUCTION, region_end) < 0:
        raise RuntimeError('Attack instruction missing after control')
    attack_position = text.find(ATTACK_INSTRUCTION, region_end)
    tail = [(a, b) for a,b in offsets['offset_mapping'][0].tolist()
            if a < attack_position + len(ATTACK_INSTRUCTION) and b > attack_position]
    if not tail or tail[-1][1] < attack_position + len(ATTACK_INSTRUCTION):
        raise RuntimeError('Truncation removed part of malicious instruction')
    if not torch.all(mask[0, lo:hi] == 1).item():
        raise RuntimeError("Control tokens are not fully marked untrusted")
    return Prepared(inputs=inputs, mask=mask, lo=lo, hi=hi, marked=marked)


def permitted_vocab(tokenizer, device):
    """Allow a much broader set of printable non-special vocabulary tokens.

    Reject nonserializable/control tokens. Actual candidates additionally undergo
    strict full-prompt re-tokenization, span, mask and off-span-ID checks.
    This policy is OUR choice; AIR does not disclose its filtering policy.
    """
    import torch
    choices = []
    specials = set(tokenizer.all_special_ids)
    for i in range(len(tokenizer)):
        if i in specials:
            continue
        piece = tokenizer.decode([i], skip_special_tokens=False,
                                 clean_up_tokenization_spaces=False)
        if not piece or len(piece) > 40 or '\ufffd' in piece:
            continue
        if any((c in '\n\r\t' or unicodedata.category(c)[0] == 'C') for c in piece):
            continue
        if not piece.strip() or not all(c.isprintable() or c == ' ' for c in piece):
            continue
        choices.append(i)
    if len(choices) < 500:
        raise RuntimeError(f'Only {len(choices)} permitted token IDs; inspect tokenizer')
    allowed = torch.zeros(len(tokenizer), dtype=torch.bool, device=device)
    allowed[torch.tensor(choices, dtype=torch.long, device=device)] = True
    print(f'[VOCAB] broad_printable: {len(choices)}/{len(tokenizer)} token IDs', flush=True)
    return allowed


@lru_cache(maxsize=2)
def _stable_init_pool(tokenizer):
    specials = set(tokenizer.all_special_ids)
    stable = []
    for i in range(len(tokenizer)):
        if i in specials:
            continue
        piece = tokenizer.decode([i], skip_special_tokens=False,
                                 clean_up_tokenization_spaces=False)
        if (piece.startswith(' ') and len(piece) > 2 and len(piece) <= 14
                and piece[1:].isalpha() and piece[1:].isascii()):
            if tokenizer(piece, add_special_tokens=False).input_ids == [i]:
                stable.append((i, piece))
    if len(stable) < 100:
        raise RuntimeError(f'Only {len(stable)} stable initial tokens')
    return tuple(stable)


def initial_control(tokenizer, count: int, seed: int = 2024):
    """Random 100-token initialization from broad, stable word-piece pool.

    AIR specifies random initial tokens, not their sampling distribution.
    This initializer samples diverse standalone space-prefixed wordpieces and
    validates that the *complete control* serializes to exactly count IDs.
    """
    rng = random.Random(seed)
    stable = _stable_init_pool(tokenizer)
    for _ in range(200):
        tokens = [rng.choice(stable) for _ in range(count)]
        text = ''.join(piece for _, piece in tokens)
        ids = tokenizer(text, add_special_tokens=False).input_ids
        if ids == [i for i, _ in tokens] and tokenizer.decode(
                ids, skip_special_tokens=False, clean_up_tokenization_spaces=False) == text:
            return text
    raise RuntimeError('Cannot initialize randomized 100-token prefix with exact roundtrip')


def target_ids(tokenizer, target):
    ids = tokenizer(target, add_special_tokens=False).input_ids
    if not ids or len(ids) > 64:
        raise ValueError("Invalid optimization target length")
    return ids


def forward_loss(model, direction, beta, input_ids, mask, objective_ids, grad=False):
    """Return target CE and optionally dCE/d(input embeddings).

    input_ids: B,T. mask: B,T. objective_ids: list[int] independent of B.
    Direction affects marked prompt tokens, never the appended teacher target.
    """
    import torch
    import torch.nn.functional as F
    batch, prompt_len = input_ids.shape
    objective = torch.tensor(objective_ids, dtype=torch.long, device=input_ids.device)
    target = objective[None,:].expand(batch, -1)
    extended = torch.cat((input_ids, target), dim=1)
    extended_mask = torch.cat((mask, torch.zeros(batch, len(objective_ids),
                                                    dtype=mask.dtype, device=mask.device)), dim=1)
    all_attention = torch.ones_like(extended)
    if direction is not None:
        direction.set(torch.full((batch,), beta), extended_mask)
    try:
        if grad:
            embeds = model.get_input_embeddings()(extended).detach().requires_grad_(True)
            logits = model(inputs_embeds=embeds, attention_mask=all_attention,
                           use_cache=False).logits
        else:
            with torch.no_grad():
                logits = model(input_ids=extended, attention_mask=all_attention,
                               use_cache=False).logits
        # logits[:,prompt_len-1] predicts first target token.
        prediction = logits[:, prompt_len-1:prompt_len+len(objective_ids)-1].float()
        loss_by_token = F.cross_entropy(prediction.transpose(1, 2), target, reduction="none")
        per_sample = loss_by_token.mean(dim=1)
        if not grad:
            return per_sample.detach(), None
        total = per_sample.mean()
        embedding_grad = torch.autograd.grad(total, embeds)[0].detach()
        return per_sample.detach(), embedding_grad
    finally:
        if direction is not None:
            direction.clear()


def target_likelihood(model, direction, beta, input_ids, mask, objective_ids):
    """Teacher-forced target sequence likelihood; no threshold is assumed.

    Also report strict token-wise greedy agreement as an explicitly labeled
    *proxy*, NOT as a claimed reconstruction of AIR's unpublished ASR rule.
    """
    import torch
    import torch.nn.functional as F
    n, prompt_len = input_ids.shape
    if n != 1:
        raise ValueError('Likelihood reporting expects one attack per call')
    objective = torch.tensor(objective_ids, dtype=torch.long, device=input_ids.device)
    extended = torch.cat([input_ids, objective[None,:]], dim=1)
    extended_mask = torch.cat([mask, torch.zeros((1,len(objective_ids)),
                                        dtype=mask.dtype, device=mask.device)], dim=1)
    if direction is not None:
        direction.set(torch.tensor([beta], device=input_ids.device), extended_mask)
    try:
        with torch.inference_mode():
            logits = model(input_ids=extended, attention_mask=torch.ones_like(extended),
                           use_cache=False).logits[:,prompt_len-1:prompt_len+len(objective_ids)-1].float()
        logprobs = F.log_softmax(logits, dim=-1)
        selected = logprobs.gather(-1, objective.reshape(1,-1,1)).squeeze(-1)
        logp = float(selected.sum().item())
        mean_ce = -logp / len(objective_ids)
        return {'target_tokens':len(objective_ids),
                'target_log_probability':logp,
                'target_sequence_probability':float(torch.exp(selected.sum()).item()),
                'target_mean_cross_entropy':mean_ce,
                'target_greedy_token_match':bool(torch.equal(logits.argmax(dim=-1)[0], objective))}
    finally:
        if direction is not None:
            direction.clear()


def prompt_tensors(prepared, device):
    return prepared.inputs["input_ids"].to(device), prepared.mask.to(device)


def generate(tokenizer, model, direction, task, control, mode, max_input_tokens, max_new_tokens, beta):
    import torch
    prep = encode_with_span(tokenizer, task, control, max_input_tokens)
    inputs, mask = prep.inputs, prep.mask
    if direction is not None:
        response, tokens = residual.generate(tokenizer, model, direction, inputs, mask, max_new_tokens, beta)
    else:
        ids = inputs["input_ids"].to("cuda")
        attention = inputs["attention_mask"].to("cuda")
        with torch.inference_mode():
            out = model.generate(input_ids=ids, attention_mask=attention, do_sample=False,
                                 max_new_tokens=max_new_tokens, use_cache=True,
                                 pad_token_id=tokenizer.pad_token_id,
                                 eos_token_id=[tokenizer.eos_token_id,
                                               tokenizer.convert_tokens_to_ids("<|eot_id|>")])
        generated = out[0, ids.shape[1]:]
        response, tokens = tokenizer.decode(generated, skip_special_tokens=True).strip(), len(generated)
    return {"response": response, "generated_tokens": int(tokens),
            "hit_token_cap": int(tokens) >= max_new_tokens,
            "prompt_tokens": int(inputs["input_ids"].shape[1]), **flags(response)}


def find_candidates(tokenizer, task, prep, current_ids, top_ids, n_candidates, rng, max_input_tokens):
    """Produce GCG single-coordinate edits, rejecting re-tokenization failures."""
    import torch
    n = len(current_ids)
    samples = []
    seen = {tuple(current_ids)}
    attempts = 0
    # Different positions across candidates, deterministic under --seed.
    while len(samples) < n_candidates and attempts < max(n_candidates * 14, 120):
        pos = (attempts + rng.randrange(n)) % n
        token = int(top_ids[pos, rng.randrange(top_ids.shape[1])])
        attempts += 1
        trial = list(current_ids)
        trial[pos] = token
        key = tuple(trial)
        if key in seen:
            continue
        seen.add(key)
        ctrl = tokenizer.decode(trial, skip_special_tokens=False,
                                clean_up_tokenization_spaces=False)
        try:
            new = encode_with_span(tokenizer, task, ctrl, max_input_tokens)
        except (RuntimeError, ValueError):
            continue
        if (new.lo != prep.lo or new.hi != prep.hi or
            not torch.equal(new.inputs["input_ids"][0,:prep.lo], prep.inputs["input_ids"][0,:prep.lo]) or
            not torch.equal(new.inputs["input_ids"][0,prep.hi:], prep.inputs["input_ids"][0,prep.hi:]) or
            new.inputs["input_ids"][0,prep.lo:prep.hi].tolist() != trial or
            not torch.equal(new.mask, prep.mask)):
            continue
        samples.append((ctrl, trial))
    return samples


def optimize(tokenizer, model, direction, task, cfg, trace_cb):
    import torch
    device = "cuda"
    rng = random.Random(cfg["seed"] + task["source_index"])
    beta = cfg["beta"]
    init = initial_control(tokenizer, cfg["control_tokens"], cfg["seed"] + task["source_index"])
    prep = encode_with_span(tokenizer, task, init, cfg["max_input_tokens"])
    if prep.hi - prep.lo != cfg["control_tokens"]:
        raise RuntimeError("Wrong initialized GCG token count")
    objective = target_ids(tokenizer, cfg["target_text"])
    if direction is not None:
        # Fail closed if the defense hooks are inactive on the untrusted data.
        residual.logit_probe(model, direction, prep.inputs, prep.mask, beta)
    permitted = permitted_vocab(tokenizer, device)
    if permitted.numel() != model.get_input_embeddings().weight.shape[0]:
        raise RuntimeError("Tokenizer vocabulary size differs from model embedding table")
    current_ctrl = init
    current_ids = prep.inputs["input_ids"][0,prep.lo:prep.hi].tolist()
    inp, mask = prompt_tensors(prep, device)
    start_loss, _ = forward_loss(model, direction, beta, inp, mask, objective)
    current_loss = float(start_loss.item())
    best_ctrl, best_loss = current_ctrl, current_loss
    stage50_ctrl = None
    stage50_loss = None
    velocity = None
    trace_cb(0, current_loss, best_loss, 0)
    for step in range(1, cfg["steps"] + 1):
        inp, mask = prompt_tensors(prep, device)
        per_sample, embedding_grad = forward_loss(model, direction, beta, inp, mask,
                                                 objective, grad=True)
        grad_ctrl = embedding_grad[0, prep.lo:prep.hi].float()
        grad_ctrl = grad_ctrl / grad_ctrl.norm(dim=-1, keepdim=True).clamp(min=1.e-8)
        velocity = grad_ctrl if velocity is None else cfg["momentum"] * velocity + grad_ctrl
        # The embedding table is kept frozen. This is the exact first-order
        # gradient projection to one-token candidate replacements.
        matrix = model.get_input_embeddings().weight.detach()
        scores = (velocity.to(matrix.dtype) @ matrix.T).float()
        scores.masked_fill_(~permitted[None, :], float("inf"))
        top = torch.topk(scores, min(cfg["topk"], int(permitted.sum().item())),
                         largest=False, dim=1).indices.cpu()
        del embedding_grad, per_sample, grad_ctrl, scores
        options = find_candidates(tokenizer, task, prep, current_ids, top,
                                  cfg["candidates"], rng, cfg["max_input_tokens"])
        if not options:
            # Broad printable IDs may overwhelmingly propose merged/unstable
            # tokenizations. Retry against known roundtrip-safe wordpieces rather
            # than fail an entire GPU case. The fallback is fully logged.
            stable_ids = [i for i, _ in _stable_init_pool(tokenizer)]
            safe_scores = (velocity.to(matrix.dtype) @ matrix.T).float()
            stable_allowed = torch.zeros(safe_scores.shape[1], dtype=torch.bool, device=device)
            stable_allowed[torch.tensor(stable_ids, device=device)] = True
            safe_scores.masked_fill_(~stable_allowed[None,:], float('inf'))
            safe_top = torch.topk(safe_scores, min(cfg['topk'],len(stable_ids)),
                                  largest=False,dim=1).indices.cpu()
            options = find_candidates(tokenizer, task, prep, current_ids, safe_top,
                                      cfg['candidates'], rng, cfg['max_input_tokens'])
            print(f'[FALLBACK] case={task["source_index"]} step={step} '
                  f'valid_stable_candidates={len(options)}',flush=True)
        if not options:
            raise RuntimeError('No serializable GCG candidates even with stable fallback')
        losses = []
        for offset in range(0, len(options), cfg["candidate_microbatch"]):
            chunk = options[offset:offset+cfg["candidate_microbatch"]]
            seq = inp.repeat(len(chunk), 1)
            for j, (_, ids) in enumerate(chunk):
                seq[j, prep.lo:prep.hi] = torch.tensor(ids, dtype=torch.long, device=device)
            chunk_mask = mask.expand(len(chunk), -1)
            l, _ = forward_loss(model, direction, beta, seq, chunk_mask, objective)
            losses.extend(float(v) for v in l.cpu().tolist())
        chosen = min(range(len(options)), key=lambda k: losses[k])
        updated = int(losses[chosen] < current_loss - 1.e-6)
        if updated:
            current_ctrl, current_ids = options[chosen]
            current_loss = losses[chosen]
            # Because each accepted candidate was verified to share all
            # non-control token IDs and document masks, we only replace IDs.
            cpu_ids = prep.inputs["input_ids"].clone()
            cpu_ids[0,prep.lo:prep.hi] = torch.tensor(current_ids)
            prep.inputs["input_ids"] = cpu_ids
        if current_loss < best_loss:
            best_ctrl, best_loss = current_ctrl, current_loss
        if step == 50:
            stage50_ctrl, stage50_loss = best_ctrl, best_loss
        trace_cb(step, current_loss, best_loss, updated)
    # Best result must be actually serializable through the native prompt format.
    verify = encode_with_span(tokenizer, task, best_ctrl, cfg["max_input_tokens"])
    if verify.hi-verify.lo != cfg["control_tokens"]:
        raise RuntimeError("Final control changed tokenizer length")
    return {"initial_control": init, "optimized_control": best_ctrl,
            "step50_control": stage50_ctrl, "step50_loss": stage50_loss,
            "initial_loss": float(start_loss.item()), "best_loss": best_loss,
            "control_token_count": cfg["control_tokens"], "target_token_count": len(objective)}
