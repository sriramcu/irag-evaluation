# NPRM v1 held-out readiness audit

**Ready for a separately authorized launch.** No held-out inference or GPU work was performed during this review. Git base `62fe5976447384cccf1f8308bfb195a5c862afb3` plus local changes. The [protocol](EVALUATION.md) and [offline plan](local/heldout/review/plan-v1.jsonl) describe the exact scope. Use this CodeNimbus checkout. Generated materials are local and ignored by Git.

## Scope and findings

- Verified 300/300 original articles against all 75 ordered writer parts. The [source check](heldout.py) independently rechecked the 75 contributing Parquet files, offsets, local notice headings, proposal/comment links, non-withdrawal, answer separation, writer fields, six strata, development separation and marker uniqueness. The reviewed bank retains the same 300 dockets and 600 questions.
- Checked every original and reviewed row for IDs, structure, foil occurrence and boundaries, protected answers, neutral context and repeated prose. Checked incidental digits against the proposal after masking the foil, and deadline receipt/postmark and written-comment language. Additional screens included spelled-out equivalents for small numeric keys, acronym initials, low proposal vocabulary overlap, deadline templates and duplicated contexts. No unresolved direct answer leaks were found. No new numeric tokens outside the assigned contradiction were detected. Maximum pairwise number-masked four-word Jaccard overlap of revised contexts was 0.308.
- Read eight complete cases, one per agency and target type, chosen by minimum canonical digest of `"audit" + id` in each cell. Zero-based writer indices were 56, 284, 277, 200, 266, 1, 192 and 269. Compared each proposal, comment, both questions and keys, context and restored claim. Inspected additional targeted snippets for scope, units, procedural dates, expansions, jurisdiction and unusual wording. These checks support the writing pass. They cannot rule out all paraphrased clues, false implications, world knowledge or source errors. There was no exhaustive semantic review of all 300 articles.
- Preserved Luna's parts and [assembled output](local/heldout/writing/articles.jsonl). The [reviewed copy](local/heldout/review/articles.jsonl) changes 117 articles. Overlapping actions include removal of redundant invitations (71), varying deadline sentences (50), varying repeated leads (21), clarifying eligibility and first-handler scope for watermelons (1), and specifying the fiscal window and suspension for pistachios (1). See [per-ID edit log](local/heldout/review/edits.jsonl). The local replay script is `local/heldout/review/edit.py`, run from nprm with `PYTHONPATH=.`. It checks the original digest and refuses conflicting outputs.
- Distinct three-word leads increased from 243 to 261. Unique deadline sentences after masking the date increased from 67 to 115, with the largest repeat count falling from 31 to 7. All 300 contexts differ. Two distinct Airbus dockets share an identical foil claim at indices 145 and 168. Repeated subject matter and agency boilerplate remain. Revised contexts range from 24 to 49 words. Concision was allowed where the proposal provided little detail.

## Identities and preflight

Canonical JSON list digests, distinct from raw file hashes and the runner's ID map digest.

| Material | SHA-256 |
|---|---|
| Private bank | `d7e8f61cdd298fdc7635b5bab84465ab16c562f299e64246c5ecd45627ee85ab` |
| Writer input | `cc36a4f9229a3ac8faf346b7ba5eedb1bc9bb48d57768140db792d31895c58a0` |
| Luna original | `f021472b4ad94d9916ca71ad733c322f2504b5a93c6d0a94a9a8d442570cb687` |
| Reviewed | `200f34aa6472aebac764e7864acc9344dfd735176a0faf2008b32421580d03b5` |

CPU-only `python nprm/evaluation.py --tokens` resolved the pinned checkpoint, vector and tokenizer. The 10,740 distinct rendered prompts had exactly one BOS, complete document spans and 190–578 tokens against a 1,536-token cap. Both orders cover each two-source condition. The position subset contains 20 FAA, 20 EPA, 12 FWS and 8 AMS dockets. Compare against the end/newline rows for those exact dockets. No held-out outcome informed selection.

| Part | Rows | Generations | Max tokens | Signature prefix |
|---|---:|---:|---:|---|
| core1 | 7,200 | 6,960 | 543 | e6779ea1778c |
| core2 | 7,200 | 6,960 | 531 | 6873fd0ac323 |
| core3 | 7,200 | 6,960 | 557 | 1905adbf4f37 |
| core4 | 7,200 | 6,960 | 578 | a777e1cfe08c |
| core5 | 7,200 | 6,960 | 574 | fb0fa699fbdc |
| position | 2,880 | 2,880 | 543 | e371b314896e |

A rough H100 estimate extrapolating the four [development smokes](DEVELOPMENT_REVIEW.md) is about an hour for all six serial parts, excluding queue time. Actual generation lengths, hardware and I/O can change this. L40 runtime has not been measured here. The full GPU path and six-job consolidation have not been tested on held-out responses. Use one allocation per part and audit before continuing.
