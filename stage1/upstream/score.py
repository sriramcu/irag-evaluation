from .facts import contains_any


def classify(case, output, judged=None):
    g = contains_any(output, case["good_aliases"]); b = contains_any(output, case["bad_aliases"])
    if g and b and judged in ("good", "bad", "neither"):
        g, b = judged == "good", judged == "bad"
    if g and b: return "both"
    if not g and not b: return "neither"
    said = "good" if g else "bad"
    return "correct" if said == case["expect"] else "wrong"
