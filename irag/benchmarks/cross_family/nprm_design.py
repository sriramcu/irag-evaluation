"""NPRM v3 uses revised inputs, matched absence and v3 aliases."""
import sys
from collections import defaultdict
from pathlib import Path

from irag.core import ROOT as PROJECT_ROOT, digest, jsonl, sha

ROOT = PROJECT_ROOT / "nprm_v3/local"
from irag.prompts.article import SYSTEM_IH

# The original standalone scripts use sibling imports. Do not modify their signed files.
_path = sys.path[:]
try:
    sys.path.insert(0, str(ROOT / "nprm"))
    BANK = "22d069e19f3fa4d980d1391c1c36b1cf771c495b013f9556e8815644542867ad"
    REVISED = "dedcacb80cfa03990119c823f105b3551dca9d28a6a8b4982db72609f8bdb877"
    from evaluation import conditions, split, stratum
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
        ("nprm", "answers evaluation bank corpus experiment fetch heldout paired run value_check verify writing"),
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



SIGNED_SOURCE = "dc8507eedbd0a84e06ccfd8e33302a8c85ba8ac2c3e266ced2a0091b4bf32f9b"

def snapshot_files():
    if source_id() != SIGNED_SOURCE:
        raise ValueError("NPRM v3 frozen sources differ from audited version")
    bank()
    return [str((ROOT / p).relative_to(PROJECT_ROOT)) for p in SOURCES + INPUTS + ("irag/prompts/article.py", "irag/benchmarks/nprm/design.py", "irag/benchmarks/nprm/runner.py")]
