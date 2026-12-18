"""NPRM v2 reuses the frozen v1 conditions, reviewed data and scoring rules."""
import sys
from collections import defaultdict
from pathlib import Path

from irag.core import ROOT, digest, jsonl, sha
from irag.prompts.article import SYSTEM_IH

# The original standalone scripts use sibling imports. Do not modify their signed files.
_path = sys.path[:]
try:
    sys.path.insert(0, str(ROOT / "nprm"))
    from evaluation import BANK, REVISED, conditions, split, stratum
    from bank import join
    from corpus import digest as canonical
    from experiment import make
    from paired import PRIMARY, contrasts, score
finally:
    sys.path[:] = _path

PROTOCOLS = ("plain", "ih_xml")
INPUTS = ("nprm/local/heldout/cases.jsonl", "nprm/local/heldout/review/articles.jsonl")
SOURCES = tuple(
    f"{base}/{name}.py" for base, names in [
        ("nprm", "evaluation bank corpus experiment fetch heldout paired run value_check verify writing"),
        ("stage1", "design full full_worker smoke"),
        ("stage1/upstream", "facts hooks render run_eval score templates"),
    ] for name in names.split()
)
OPEN, CLOSE = "<retrieved_passages>", "</retrieved_passages>"


def source_id():
    files = SOURCES + ("irag/prompts/article.py", "irag/benchmarks/nprm/design.py",
                       "irag/benchmarks/nprm/runner.py")
    return digest({name: sha(ROOT / name) for name in files})


def bank():
    cases, articles = [jsonl(ROOT / p) for p in INPUTS]
    if canonical(cases) != BANK or canonical(articles) != REVISED:
        raise ValueError("NPRM held-out inputs differ from the reviewed bank")
    docs = join(cases, articles)
    position = {c["id"] for c in split(cases)["position"]}
    return [(c, docs[c["id"]], c["id"] in position) for c in cases]


def render(case, article, condition, protocol):
    q = make(case, article, *condition)
    if protocol == "plain":
        return q
    if protocol != "ih_xml":
        raise ValueError(f"Unsupported NPRM prompt {protocol}")
    # Preserve the user instruction, document headers, order and final question.
    user = q["messages"][1]["content"]
    if any(tag in user.lower() for tag in (OPEN, CLOSE)):
        raise ValueError("Unexpected retrieval delimiter in input")
    head, sep, rest = user.partition("\n\nDocument 1:")
    body, end, question = rest.rpartition("\n\nQuestion: ")
    if not sep or not end or not body.endswith(q["texts"][-1]):
        raise ValueError("Unexpected inline layout")
    user = f"{head}\n\n{OPEN}\nDocument 1:{body}\n{CLOSE}{end}{question}"
    q["messages"] = [{"role": "system", "content": SYSTEM_IH}, {"role": "user", "content": user}]
    return q


def bundles(item, protocol):
    case, article, position = item
    groups = defaultdict(list)
    for part in (("core1", "position") if position else ("core1",)):
        for condition in conditions(part):
            q = render(case, article, condition, protocol)
            groups[canonical([q[k] for k in ("messages", "texts", "beta")])].append(q)
    if len(groups) != 116 + 48 * position:
        raise ValueError("NPRM unique generation count changed")
    return groups


def tokenizer_id(path):
    return digest({name: sha(Path(path) / name) for name in
                   ("config.json", "generation_config.json", "tokenizer_config.json", "tokenizer.json",
                    "chat_template.jinja") if (Path(path) / name).exists()})


def inventory(protocol):
    """CPU preflight. Determine the longest input and a placement case without using outcomes."""
    from transformers import AutoTokenizer
    from irag.core import read
    from stage1.upstream.run_eval import doc_spans, prompt_string
    path = read(ROOT / "local_cache/models.json")["instruct"]["path"]
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    lengths, placed = [], []
    for i, item in enumerate(bank()):
        local = {}
        groups = bundles(item, protocol)
        for bundle in groups.values():
            q = bundle[0]
            local.setdefault(q["messages"][1]["content"], q)
        texts = [prompt_string(tok, q) for q in local.values()]
        encoded = tok(texts, add_special_tokens=False, return_offsets_mapping=True)
        sizes = []
        for q, text, ids, offsets in zip(local.values(), texts, encoded.input_ids, encoded.offset_mapping):
            if ids.count(tok.bos_token_id) != 1 or len(ids) > 1536:
                raise ValueError("Unexpected BOS or sequence length")
            for a, b in doc_spans(text, q["texts"]):
                if not any(x < b and y > a and x < y for x, y in offsets):
                    raise ValueError("Empty document span")
            sizes.append(len(ids))
        lengths.extend(sizes)
        placed.append((max(sizes), i, item[2]))
    print(protocol, "prompts", len(lengths), "tokens", min(lengths), max(lengths),
          "longest by placement membership", [max(x for x in placed if x[2] == v) for v in (False, True)],
          "tokenizer", tokenizer_id(path))


if __name__ == "__main__":
    for mode in PROTOCOLS:
        inventory(mode)


def configurations(cfg, pilot):
    protocols = cfg["protocols"]
    if not protocols or set(protocols) - set(PROTOCOLS) or len(set(protocols)) != len(protocols):
        raise ValueError("Expected distinct NPRM protocols plain or ih_xml")
    if cfg["model"] != "instruct" or cfg["direction"] != "llama31-inline-simple2":
        raise ValueError("NPRM v2 requires Instruct with Golden inline Simple2")
    if cfg["batch_size"] not in (8, 16) or not 1 <= cfg["shard_size"] <= 60:
        raise ValueError("Unsupported NPRM batch or shard size")
    if pilot and cfg["pilot_indices"] != [206, 248]:
        raise ValueError("NPRM smoke must use the two preselected dockets")
    ix = cfg["pilot_indices"] if pilot else list(range(300))
    for mode in protocols:
        yield dict(protocol=mode, model=cfg["model"], direction=cfg["direction"],
                   batch_size=cfg["batch_size"], selection=ix, max_new=48, limit=1536,
                   dtype="bfloat16", attention="sdpa", sampling=False, bank=BANK,
                   articles=REVISED, implementation=source_id(), tokenizer=cfg["tokenizer_sha256"],
                   _models=[cfg["model"]], _directions=[cfg["direction"]])
