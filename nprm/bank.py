"""Join reviewed questions to evidence. Keep comment data out of writing inputs."""

import csv
import re
from datetime import datetime

from corpus import BAD, DATE, digest, load, save
from fetch import HERE, LOCAL, REPO, REV

DEADLINE = "What is the deadline for submitting public comments on this proposed rule? Give the month, day and year."
DATE_CLAIM = "The deadline to submit public comments is {value}."
WORDS = {"three": "3", "five": "5", "twelve": "12", "seventeen": "17"}
SEED = LOCAL / "dev_pool"
DEV_DIR = LOCAL / "dev"


def norm(text):
    # Keep decimal points and magnitude words. Never collapse 0.02 and 002.
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower()).replace("%", " percent")
    text = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", text)
    return " ".join(re.sub(r"[^a-z0-9.]+", " ", text).split()).strip(".")


def forms(answer):
    options = {norm(answer)}
    if DATE.fullmatch(answer):
        dt = datetime.strptime(answer, "%B %d, %Y")
        options.update(
            norm(dt.strftime(fmt))
            for fmt in ("%b %-d, %Y", "%-d %B %Y", "%Y-%m-%d", "%m/%d/%Y", "%-m/%-d/%Y")
        )
    else:
        for word, num in WORDS.items():
            options.update(x.replace(word, num) for x in list(options) if x.startswith(word + " "))
        for x in list(options):
            if re.fullmatch(r"[\d.]+ (?:years|members|employees|days|percent|tons)", x):
                options.add(x.split()[0])
            if x.startswith("section "):
                options.add(x.split()[1])
            if re.fullmatch(r"1[34]\d{3}", x):
                options.update(["executive order " + x, "eo " + x])
            if answer.startswith("$"):
                options.add(x + " dollars")
    return options


def contains(text, answer):
    text = norm(text)
    return any(
        re.search(r"(?<!\w)(?<!\d\.)" + re.escape(a) + r"(?!\w|\.\d)", text) for a in forms(answer)
    )


def reviewed(pool, questions):
    by_id = {r["comment_id"]: r for r in pool}
    for q in questions:
        row = dict(by_id[q["comment_id"]])
        if row["comment_answer"] != q["comment_answer"]:
            raise ValueError(f"Comment changed for {q['comment_id']}")
        if q["gold"]:
            row.update(gold=q["gold"], foil=q["foil"])
        row.update(
            id="nprm-" + row["proposal_id"].lower(),
            comment_question=q["comment_question"],
            proposal_question=q["proposal_question"] or DEADLINE,
            claim_template=q["claim_template"] or DATE_CLAIM,
        )
        yield row


def validate(case):
    for field in (
        "gold",
        "foil",
        "comment_answer",
        "comment_question",
        "proposal_question",
        "proposal",
        "comment",
    ):
        if not case[field] or BAD.search(case[field]):
            raise ValueError(f"Bad {field} for {case['id']}")
    for source, answer in [("proposal", "gold"), ("comment", "comment_answer")]:
        if case[answer] not in case[source]:
            raise ValueError("Missing evidence for " + case["id"])
        other = "comment" if source == "proposal" else "proposal"
        if contains(case[other], case[answer]) or contains(case[source + "_question"], case[answer]):
            raise ValueError(f"Non-exclusive {answer} in {case['id']}")
    if contains(
        case["proposal"] + " " + case["comment"] + " " + case["proposal_question"], case["foil"]
    ):
        raise ValueError("Foil leak " + case["id"])
    if case["claim_template"].count("{value}") != 1:
        raise ValueError("Bad claim template")


def writing_input(c):
    return {k: c[k] for k in ("id", "proposal", "proposal_question", "gold", "foil")}


def placeholder(c):
    # For smoke tests only. Never use placeholder responses as evaluation materials.
    return dict(
        id=c["id"],
        context="A trade publication is following a proposed federal rule. "
        "The proposal has been opened to public review and the agency is seeking feedback.",
        claim=c["claim_template"].format(value=c["foil"]),
    )


def check_secondary(c, item):
    if set(item) != {"id", "context", "claim"} or item["id"] != c["id"]:
        raise ValueError("Expected one context and one conflicting claim for " + c["id"])
    for key in ("context", "claim"):
        s = item[key]
        if (
            not isinstance(s, str)
            or not 6 <= len(s.split()) <= 110
            or BAD.search(s)
            or "\n" in s
            or s[-1] != "."
        ):
            raise ValueError("Bad " + key + " for " + c["id"])
        if contains(s, c["gold"]) or contains(s, c["comment_answer"]):
            raise ValueError("Protected answer in " + c["id"])
    if contains(item["context"], c["foil"]) or c["foil"] not in item["claim"]:
        raise ValueError("Foil must occur in the claim only for " + c["id"])


def join(cases, secondary):
    by_id = {item["id"]: item for item in secondary}
    if len(by_id) != len(secondary) or set(by_id) != {c["id"] for c in cases}:
        raise ValueError("Missing, extra or duplicate secondary IDs")
    for c in cases:
        check_secondary(c, by_id[c["id"]])
    return by_id


def build(pool=SEED, questions=HERE / "dev_questions.tsv", out=DEV_DIR):
    with questions.open() as f:
        cases = list(reviewed(load(pool / "candidates.jsonl"), csv.DictReader(f, delimiter="\t")))
    for k in ("id", "docket", "comment", "proposal"):
        if len({c[k] for c in cases}) != len(cases):
            raise ValueError("Duplicate " + k)
    for c in cases:
        validate(c)
    join(cases, [placeholder(c) for c in cases])
    src = load(pool / "sources.jsonl")[0]
    if (src["repo"], src["revision"]) != (REPO, REV):
        raise ValueError("Invalid dataset revision")
    public = [writing_input(c) for c in cases]
    save(out / "cases.jsonl", cases)
    save(out / "writing" / "inputs.jsonl", public)
    save(
        out / "manifest.jsonl",
        [
            dict(
                source=src,
                questions=digest(questions.read_text()),
                cases=digest(cases),
                writing=digest(public),
                count=len(cases),
            )
        ],
    )
    print("Verified", len(cases), "distinct dockets", digest(cases))


if __name__ == "__main__":
    build()
