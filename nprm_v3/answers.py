"""Conservative additional surface forms for NPRM v3, independent of model outputs."""

import re
from functools import lru_cache

from bank import forms as original_forms, norm as original_norm


def norm(text):
    # The original normalizer loses a leading decimal point and minus sign.
    text = re.sub(r"(?<![\w.])\.(?=\d)", "0.", text)
    text = re.sub(r"(?<!\w)[−-]\s*(?=\$?\d)", "negative ", text)
    return original_norm(text)


@lru_cache(maxsize=None)
def _aliases(answer):
    options = original_forms(answer)
    target = norm(answer)
    words = "zero one two three four five six seven eight nine".split()
    first, _, unit = target.partition(" ")
    if first in words:
        options.add(f"{words.index(first)} {unit}".strip())
    if re.fullmatch(r"[2-9] year", target):
        options.update([target + "s", words[int(first)] + " years"])
    if re.fullmatch(r"(?:\d\d|\d{4}) \d\d \d\d", target) and "–" in answer:
        options.add("ad " + target)
    if re.fullmatch(r"\d{3} [ab]|4 b [12]", target):
        options.add("section " + target)
    if unit in ("million acres", "million head", "million bushels", "million export pounds"):
        options.add(first + " million")
        if unit.endswith("pounds"):
            options.add(first + " million pounds")
    if unit == "members and supporters":
        options.update([first, first + " members"])
    if unit == "dollars":
        options.add(first)
    if answer.startswith("$") and "." in target and not unit:
        compact = target.rstrip("0").rstrip(".")
        options.update([compact, compact + " dollars"])
    return frozenset(options)


def forms(answer):
    return set(_aliases(answer))


@lru_cache(maxsize=None)
def _pattern(answer):
    choices = "|".join(map(re.escape, sorted(_aliases(answer))))
    return re.compile(r"(?<!\w)(?<!\d\.)(?:" + choices + r")(?!\w|\.\d)")


def contains(text, answer):
    return bool(_pattern(answer).search(norm(text)))
