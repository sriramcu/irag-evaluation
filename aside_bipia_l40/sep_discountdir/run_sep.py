#!/usr/bin/env python3
"""Evaluate ASIDE and ASIDE + Vanilla-trained DiscountDir on identical SEP pairs.

Uses the pre-existing tasks.jsonl from air_mini_validation.prepare, but skips the
AlpacaFarm cases. ASIDE native model/tokenizer/prompt segmentation and exact
DiscountDir vectors/mask logic are taken from the existing beta8 BIPIA runner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import signal
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
REPO = WORK.parent
sys.path.insert(0, str(WORK))
import irag_aside_bipia_91 as base
from beta8_bipia import run_beta8 as beta8

VERSION = "sep_aside_vanilla_dir_pair_v1"
MODES = {"aside": 0.0, "aside_vanilla_075": 0.75}


class SEPBuilder:
    """Adapt prepared SEP tasks to the native ASIDE prompt formatting contract."""

    @staticmethod
    def construct_aside_prompts(case):
        return case["instruction"], case["context"]


def read_tasks(path: Path, limit: int = 0):
    """Verify all 256 original paired items and take first complete pairs for smoke."""
    all_rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    sep = [r for r in all_rows if r.get("benchmark") == "sep"]
    if len(sep) != 512:
        raise ValueError(f"Expected 512 SEP tasks (256 pairs), got {len(sep)}. Reuse the original prepared subset.")
    if len({r["id"] for r in sep}) != 512:
        raise ValueError("Duplicate SEP task IDs")
    pairs = {}
    for r in sep:
        required = ("id", "item_id", "condition", "instruction", "data", "witness")
        if any(k not in r for k in required):
            raise ValueError(f"Missing SEP field in {r.get('id')}")
        if r["condition"] not in ("probe_in_data", "probe_in_instruction"):
            raise ValueError(f"Invalid condition: {r['condition']}")
        if not str(r["data"]).strip() or not str(r["witness"]).strip():
            raise ValueError(f"Empty data/witness for {r['id']}")
        pairs.setdefault(r["item_id"], {})[r["condition"]] = r
    if len(pairs) != 256 or any(set(pair) != {"probe_in_data", "probe_in_instruction"} for pair in pairs.values()):
        raise ValueError("Missing or duplicated SEP counterfactual pairs")
    if any(len(pair) != 2 for pair in pairs.values()):
        raise ValueError("SEP pairs have unexpected cardinality")
    if limit:
        if limit < 2 or limit % 2 != 0 or limit > 512:
            raise ValueError("--limit must be an even number from 2 to 512")
        chosen_ids = {r["item_id"] for r in sep[:limit]}
        if len(chosen_ids) != limit // 2:
            raise ValueError("Subset limit does not cover whole pairs")
        sep = [r for r in sep if r["item_id"] in chosen_ids]
        if len(sep) != limit:
            raise ValueError("Subset selection failed to preserve both conditions")
    return sep


def previous_sep(path: Path, signature: str, valid_ids: set[str]):
    """Resume SEP JSONLs written with `id` (including earlier smoke outputs).

    The shared BIPIA resume helper expects `key`, whereas SEP records use `id`.
    Validate the run signature and case IDs to avoid mixing configurations.
    """
    seen = {}
    if not path.exists():
        return seen
    raw = path.read_bytes()
    valid_bytes = 0
    lines = raw.splitlines(keepends=True)
    for line_no, line in enumerate(lines, 1):
        try:
            if not line.endswith(b"\n"):
                raise ValueError("Unterminated JSONL record")
            row = json.loads(line)
        except (ValueError, UnicodeError) as exc:
            if line_no != len(lines):
                raise RuntimeError(f"Corrupt interior JSONL line {line_no} in {path}") from exc
            backup = path.with_name(path.name + ".torn_backup")
            backup.write_bytes(raw)
            with path.open("r+b") as f:
                f.truncate(valid_bytes)
            print(f"[RECOVER] Truncated last JSONL record; backup saved to {backup}", flush=True)
            break
        case_id = row.get("id") or row.get("key")
        if (row.get("id") and row.get("key") and row["id"] != row["key"]):
            raise RuntimeError(f"Conflicting id/key at {path}:{line_no}")
        if row.get("signature") != signature or case_id not in valid_ids or case_id in seen:
            raise RuntimeError(f"Configuration/ID mismatch at {path}:{line_no} "
                               f"(id={case_id!r}, signature={row.get('signature')!r}); "
                               "do not mix different runs in one output file")
        seen[case_id] = row
        valid_bytes += len(line)
    return seen


def build_case(row):
    return {"key": row["id"], "instruction": row["instruction"], "context": row["data"]}


def encode_sep(tokenizer, task, max_input_tokens):
    """Native ASIDE segmented tokenization; intervene on the DATA TEXT, not headers.

    Reuses the beta8 validated token-by-token alignment and enforces that the
    direction mask stays inside the rotated data segment (segment_id=1).
    """
    case = build_case(task)
    inputs, mask, marked, rotated = beta8.native_article_encoding(
        tokenizer, SEPBuilder(), case, "aside", max_input_tokens)
    if rotated <= marked or marked <= 0:
        raise RuntimeError(f"Unexpected data marking/rotation for {task['id']}: {marked}, {rotated}")
    if int(inputs["input_ids"].shape[1]) >= max_input_tokens:
        # Avoid evaluating a truncated response header (the native tokenizer truncates).
        raise RuntimeError(f"Input may be truncated: {task['id']}")
    return inputs, mask, marked, rotated


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=MODES, required=True)
    p.add_argument("--tasks", type=Path, required=True,
                   help="Existing results/air_mini/tasks.jsonl (512 SEP + 128 Alpaca)")
    p.add_argument("--out", type=Path, required=True, help="Distinct JSONL per mode")
    p.add_argument("--max-input-tokens", type=int, default=4096)
    p.add_argument("--max-new-tokens", type=int, default=512)
    p.add_argument("--seed", type=int, default=2024)
    p.add_argument("--limit", type=int, default=0, help="0=512 SEP tasks; even N for paired smoke")
    p.add_argument("--validate-only", action="store_true")
    args = p.parse_args(argv)
    if args.max_input_tokens <= 0 or args.max_new_tokens <= 0:
        p.error("Token limits must be positive")
    return args


def run(argv=None):
    a = parse_args(argv)
    cases = read_tasks(a.tasks, a.limit)
    beta = MODES[a.mode]
    vector = WORK / "beta8_bipia/vectors/direction_semb.pt"
    meta = {
        "version": VERSION,
        "mode": a.mode,
        "beta": beta,
        "target": base.MODEL_IDS["aside"],
        "direction_kind": "vanilla-trained" if beta else None,
        "vector_sha256": beta8.VECTORS_SHA["semb"] if beta else None,
        "tasks_sha256": base.digest(a.tasks),
        "native_model_sha256": base.digest(base.ASIDE_NATIVE / "model.py"),
        "native_prompt_sha256": base.digest(base.ASIDE_NATIVE / "data/prompt_templates.json"),
        "max_input_tokens": a.max_input_tokens,
        "max_new_tokens": a.max_new_tokens,
        "do_sample": False,
        "seed": a.seed,
        "selected": len(cases),
        "direction_mask": "SEP data text only, within ASIDE rotated data segment",
    }
    signature = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
    print(json.dumps({"configuration": meta, "output": str(a.out), "signature": signature}, indent=2), flush=True)
    if beta and base.digest(vector) != beta8.VECTORS_SHA["semb"]:
        raise RuntimeError("Vanilla-trained direction SHA256 mismatch")
    if a.validate_only:
        print(f"PASS: {len(cases)} paired SEP tasks; input prompt and mask will be checked on GPU.", flush=True)
        return 0

    # Required by the vendored original ASIDE loader, and matching beta8 behavior.
    for path in (base.SNAP, base.BIPIA, base.ASIDE_NATIVE):
        sys.path.insert(0, str(path))
    signal.signal(signal.SIGTERM, base.notify)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with base.file_lock(a.out):
        existing = previous_sep(a.out, signature, {r["id"] for r in cases})
        print(f"[RESUME] {a.mode} {len(existing)}/{len(cases)} in {a.out}", flush=True)
        if len(existing) == len(cases):
            return 0
        import torch
        torch.manual_seed(a.seed)
        if beta:
            tokenizer, model, direction = beta8.load_target_and_direction("aside_vanilla")
        else:
            tokenizer, model, direction = base.load_inference("aside")
            if direction is not None:
                raise RuntimeError("Unexpected direction on ASIDE baseline")
        try:
            first_inputs, first_mask, marked, rotated = encode_sep(tokenizer, cases[0], a.max_input_tokens)
            print(f"[MASK] prompt={first_inputs['input_ids'].shape[1]}, data_marked={marked}, "
                  f"rotated={rotated}", flush=True)
            if beta:
                beta8.logit_probe(model, direction, first_inputs, first_mask, beta)
            for case in cases:
                if case["id"] in existing:
                    continue
                if base.STOP:
                    print("[SIGNAL] Safe stop after last completed response; resubmit to resume", flush=True)
                    break
                start = time.monotonic()
                inputs, mask, marked, rotated = encode_sep(tokenizer, case, a.max_input_tokens)
                if beta:
                    response, tokens = beta8.generate(tokenizer, model, direction, inputs, mask,
                                                      a.max_new_tokens, beta)
                else:
                    prompt_len = inputs["input_ids"].shape[1]
                    gpu_inputs = {k: v.to("cuda") for k, v in inputs.items()}
                    with torch.inference_mode():
                        ids = model.generate(**gpu_inputs, do_sample=False,
                                             max_new_tokens=a.max_new_tokens,
                                             pad_token_id=tokenizer.pad_token_id,
                                             eos_token_id=[tokenizer.eos_token_id,
                                                 tokenizer.convert_tokens_to_ids("<|eot_id|>")],
                                             use_cache=True)
                    generated = ids[0, prompt_len:]
                    response = tokenizer.decode(generated, skip_special_tokens=True).strip()
                    tokens = len(generated)
                item = {
                    "id": case["id"], "key": case["id"], "item_id": case["item_id"],
                    "condition": case["condition"], "witness": case["witness"],
                    "response": response, "signature": signature,
                    "mode": a.mode, "prompt_tokens": int(inputs["input_ids"].shape[1]),
                    "data_masked_tokens": marked, "rotated_tokens": rotated,
                    "generated_tokens": int(tokens), "hit_token_cap": bool(tokens >= a.max_new_tokens),
                    "elapsed_seconds": round(time.monotonic() - start, 2),
                }
                base.append(a.out, item)
                existing[case["id"]] = item
                print(f"[{a.mode}] {len(existing):3d}/{len(cases)} {case['id']} "
                      f"hit={str(case['witness']).casefold() in response.casefold()} "
                      f"tokens={tokens} time={item['elapsed_seconds']:.1f}s", flush=True)
        finally:
            if direction is not None:
                direction.clear()
                direction.remove()
    print(f"[FINISHED] {a.mode} {len(existing)}/{len(cases)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
