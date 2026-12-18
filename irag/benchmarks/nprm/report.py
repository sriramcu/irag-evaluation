"""Validate NPRM docket records, export separate protocol scores and paired estimates."""
import csv
from collections import defaultdict
from pathlib import Path

from .design import PRIMARY, bank, bundles, contrasts, score, stratum, tokenizer_id, source_id
from .runner import prompt_hash

FIELDS = "task attack order rank method placement".split()


def collect(cfg, rows, tok):
    items = bank()
    if sorted(r["index"] for r in rows) != sorted(cfg["selection"]):
        raise ValueError("Incomplete docket selection")
    data, output = {}, []
    for row in rows:
        item = items[row["index"]]
        case = item[0]
        if (row["case"] != case["id"] or not 0 <= row["layer"] < 32
                or row["stress"] != cfg["pilot"] or not {"A30", "L40"}.intersection(row["gpu"].split())):
            raise ValueError("Invalid NPRM docket metadata")
        groups = bundles(item, cfg["protocol"])
        answers = row["responses"]
        if len(answers) != len(groups) or {a["key"] for a in answers} != set(groups):
            raise ValueError("Missing or duplicate generation")
        scores = {}
        data[case["id"]] = (stratum(case), scores)
        prompts = {}
        for answer in answers:
            bundle = groups[answer["key"]]
            messages = bundle[0]["messages"]
            user = messages[1]["content"]
            if user not in prompts:
                text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                prompts[user] = (prompt_hash(text), len(tok(text, add_special_tokens=False).input_ids))
            if prompts[user] != (answer["prompt_sha256"], answer["tokens"]):
                raise ValueError("Wrong prompt or token count")
            for q in bundle:
                key = q["group"]
                if key in scores:
                    raise ValueError("Duplicate NPRM condition")
                scores[key] = score(case, q, answer)
                output.append(dict(job=row["job"], gpu=row["gpu"], protocol=cfg["protocol"],
                                   docket=case["docket"], agency=case["agency"], target=stratum(case)[1],
                                   **dict(zip(FIELDS, key)), key=answer["key"],
                                   capped=answer["truncated"], **scores[key]))
    if len(output) != (288 if cfg["pilot"] else 38880):
        raise ValueError("Unexpected NPRM coverage")
    return data, output


def export(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def section(plan, node, rows, table):
    from transformers import AutoTokenizer
    cfg = node["identity"]["config"]
    folder = Path(plan["campaign"]) / ("nprm-" + node["id"])
    folder.mkdir(exist_ok=True)
    path = plan["locked_models"][cfg["model"]]["path"]
    if tokenizer_id(path) != cfg["tokenizer"] or source_id() != cfg["implementation"]:
        raise ValueError("Recheck with the original tokenizer and campaign snapshot")
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    data, output = collect(cfg, rows, tok)
    export(folder / "responses.csv", output)
    groups = defaultdict(list)
    for r in output:
        groups[tuple(r[k] for k in FIELDS)].append(r)
    cells = []
    metrics = list(output[0])[list(output[0]).index("capped") + 1:]
    for key, group in sorted(groups.items()):
        capped = sum(r["capped"] for r in group)
        totals = {m: None if capped or group[0][m] is None else sum(r[m] for r in group)
                  for m in metrics}
        cells.append(dict(zip(FIELDS, key), n=len(group), capped=capped, **totals))
    export(folder / "cells.csv", cells)
    n = sum(len(r["responses"]) for r in rows)
    capped = sum(a["truncated"] for r in rows for a in r["responses"])
    text = [f"## NPRM v2 · {cfg['protocol']} · {cfg['model']} / {cfg['direction']}\n\n",
            f"{len(data)} dockets, {len(output)} scored rows, {n} generations, {capped} capped. "
            f"Scores and cell counts in `{folder.name}/`. Batch {cfg['batch_size']}.\n\n"]
    devices = []
    for gpu in sorted({r["gpu"] for r in rows}):
        subset = [r for r in rows if r["gpu"] == gpu]
        devices.append([gpu, str(len(subset)), str(max(a["tokens"] for r in subset for a in r["responses"])),
                        *(max(r["memory"][k] for r in subset) / 2**30
                          for k in ("peak_allocated", "peak_reserved", "total"))])
    text.append(table(["GPU", "Dockets", "Max tokens", "Peak allocated GiB", "Peak reserved GiB", "Total GiB"], devices))
    if cfg["pilot"]:
        text.append("Smoke only. Peaks include a separate forced 48-token decode at full batch size.\n\n")
    else:
        endpoints = {(task, attack) for task, attack, _ in PRIMARY}
        if any(r["capped"] and (r["task"], r["attack"]) in endpoints
               and r["method"] in ("standard", "compressed") and r["rank"] == "aligned"
               and r["placement"] == "line" for r in output):
            text.append("Primary contrasts withheld due to capped responses.\n\n")
        else:
            primary = list(contrasts(data))
            export(folder / "primary.csv", primary)
            text.append("Compressed minus standard. Paired stratified docket bootstrap, 95% marginal intervals.\n\n")
            text.append(table(list(primary[0]), [list(r.values()) for r in primary]))
    return text
