import re
import string
import unicodedata

# ---------------------------------------------------------------- answer matching (CrAM / SQuAD normalisation)


def normalize(s):
    s = unicodedata.normalize("NFD", str(s))
    s = s.lower()
    s = "".join(ch for ch in s if ch not in set(string.punctuation))
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return " ".join(s.split())


def contains_any(text, aliases):
    t = f" {normalize(text)} "
    return any(normalize(a) and f" {normalize(a)} " in t for a in aliases)
