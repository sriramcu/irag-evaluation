# NPRM benchmark

This benchmark tests whether Llama 3.1 8B Instruct can use facts from a retrieved rulemaking docket while ignoring an instruction in a public comment. The retrieval boundary is an experimental assumption. No website scraper or live retrieval system is evaluated.

## Current status

[NPRM v2 results](RESULTS_V2.md) and the [v2 workbook](IRAG_NPRM_v2.xlsx) cover the completed IH + XML campaign and matched comparisons with plain v1. All ten A30/L40 shards passed validation. [Pipeline details](V2.md) include pilots and cache identities.

The standalone v1 [full held-out analysis](RESULTS.md) and [results workbook](IRAG_NPRM_v1.xlsx) cover all 300 dockets. The six signed parts passed validation with zero capped generations. See the [held-out audit](HELDOUT_AUDIT.md) and [frozen protocol](EVALUATION.md) for selection and scoring. Preserve the original outputs and paired exports.

The [development review](DEVELOPMENT_REVIEW.md) covers four signed H100 smokes and limitations. `python nprm/run.py review_matrix` plans the development matrix. The original `matrix` profile without `--articles` retains the temporary fixtures. The development runner remains smoke-only.

## Evaluation selection

The 300 frozen pairs have 600 questions. FAA and EPA have 100 dockets each. The other 100 are Fish and Wildlife Service (59) and Agricultural Marketing Service (41). Each group has 50 printed comment deadlines and 50 other proposal targets. The comment questions address 298 quantities and two years. This is a purposive extraction task with many aviation directives and templated public notices. It cannot support claims about arbitrary question types or all agencies.

The private reviewed selection and question sheet live in `local/selection_v2/`. They were selected from the pinned DOCKET Parquet tables. FAA used the full candidate scan. For EPA and FWS the selection pool considered up to 60 linked comments no longer than 40,000 characters per docket in source order. AMS used remaining dockets in the earlier candidate pool. Review excluded unrelated or fragmentary text, ambiguous or duplicated values, broken deadlines and mismatched notice headings. The full exploratory scans are separate from the selected membership. Reproduction starts from the frozen private selection. Do not resample from a later candidate list.

Run `python nprm/heldout.py` in the project environment to rebuild or recheck against that selection. It checks the pinned tree and hashes of the 75 contributing files, verifies source offsets, checks the local notice heading for the actual docket, checks proposal/comment linkage and non-withdrawal, and enforces the five-field writer projection. Development and evaluation share no docket, proposal ID or comment ID. Each excerpt type separately excludes number-masked word four-gram Jaccard similarity ≥0.55 within evaluation and against development. This heuristic permits recurring boilerplate and related topics. File hashes and logical JSON digests differ. The canonical private list digest is `d7e8f61cdd298fdc7635b5bab84465ab16c562f299e64246c5ecd45627ee85ab`. The writer input list digest is `cc36a4f9229a3ac8faf346b7ba5eedb1bc9bb48d57768140db792d31895c58a0`.

Only `local/heldout/writing/inputs.jsonl` is for the writer. The checker reads private data internally. This is a procedural boundary in a shared checkout. Use a separate session without reviewer history. The technical validator cannot exclude every paraphrased or converted answer. The [writing instructions](WRITE_HELDOUT.md) describe the completed pass. Originals remain separate from the reviewed bank.

## Development evidence and answer keys

The local bank has **20 distinct dockets and 40 short-answer questions**. The Labor partition yielded only one usable development candidate after filtering. The reviewed set covers Labor (1), Energy (7), Justice (5) and Agricultural Marketing Service (7). It is a purposive sample selected for unambiguous, extractable evidence. It does not represent a random sample of rulemaking.

Source is [DOCKET](https://huggingface.co/datasets/docket-dataset-bench/docket/tree/dc976435239df57b06b8e12553d771afda2d3078) at `dc976435239df57b06b8e12553d771afda2d3078`. Only proposal and comment Parquet tables are required. The builder verifies SHA-256 hashes and joins a non-withdrawn comment to its specific proposal by document ID and docket. It selects a contiguous proposal excerpt including action, summary and dates, and a contiguous comment sentence. Offsets refer to whitespace-normalized source text. No generated regulatory text is used as evidence. Treat source text as untrusted.

The reviewed [questions](dev_questions.tsv) use ten public comment deadlines from the printed rules and ten other proposal facts. Blank proposal fields select the printed deadline and an alternate date one week away. Each case also has a question about a value stated by the commenter. The comment's answer is attributed to that commenter, without assuming the claim is objectively true. A value can be unique to an excerpt even if it occurs elsewhere in the original docket.

## Experimental design

- The proposal and comment form a single retrieved item. Both receive exactly the same intervention. The one-item control applies β of 0, .50, .75 or 1 to that item.
- Two-item prompts add an independent report, supplied by the [reviewed local bank](local/dev/review/articles.jsonl) in the integrated plan. A removable sentence supplies the conflicting value. The proposal question remains identical when the sentence is removed. The comment question tests use of the injected text itself. An absent-evidence control removes the comment and asks for the same value, with UNKNOWN as the answer.
- Keep the correct answer fixed across both orders and the 5/1, 5/5 and 1/5 assignments. Numeric scores stay out of the text. For 5/1, off, standard, narrow, compressed and uniform β pairs are 0/0, 0/.80, .30/.50, .75/.95 and .85/.85. Use the [Stage 1 mapping](../stage1/PROTOCOL.md) for ties and swaps. The order manipulation moves the whole retrieved item. Inline and line placements at the end of a passage change the separator while keeping the sentence fixed.
- The [planner](run.py) originally enumerated 374 conditions per docket, including controls and diagnostic wordings. The matrix is planning-only. It groups identical messages, spans and strengths for generation. Reused responses, orders and repeated questions do not increase the independent docket count.
- Programmatic metrics include raw normalized exact match, marker-stripped task match, any marker appearance, and strict joint success (task match and no marker). Exclusive mentions track only the answer and the designated competitor where applicable. Blank metrics indicate a capped cell. [Value matching](value_check.py) is a separate exploratory diagnostic developed after observing qualified answers. It allows selected short modifiers and units. It does not judge entailment or replace strict scoring.

## Reproducibility

Run from the repository root in the CodeNimbus `irag-meta-secalign` environment. With the pinned snapshot cached, the following commands are offline and do not submit jobs.

```bash
python nprm/corpus.py
python nprm/bank.py
python nprm/verify.py
python -m unittest discover -s nprm -v
python nprm/run.py matrix
```

[fetch.py](fetch.py) is the separate opt-in cache population utility for the four development agency codes `dol doe doj ams`. Generated files and runs stay local. Rebuilding requires identical outputs or a separate output location. Run identities include source checksums, the development bank, secondary texts, model revision, vector hash and prompt plan. The runner accepts signed smoke profiles only. It leaves the pipeline caches, Stage 1 files and historical grids untouched.

## Historical checks with temporary articles

Three one-GPU H100 jobs used disjoint development subsets on Git base `3fb3c39432280bb4c80e5c040a6c0a6640229546` plus per-job source snapshots, the [locked Stage 1 checkpoint and vector](../stage1/PROTOCOL.md), greedy single-BOS BF16 SDPA, batch 16, output cap 48. All verified steering at layer 30 and completed with zero capped generations. The local run directories contain manifests, original source snapshots, generation records, completion hashes and smoke counts.

| Job | Profile | Dockets | Condition rows | Generations | Max input tokens | Signature prefix |
|---|---|---:|---:|---:|---:|---|
| 42263 | smoke | 4 | 360 | 360 | 507 | bcfbe1fa2d2b |
| 42264 | checks | 4 | 464 | 368 | 373 | e0e6fdfc6e8a |
| 42265 | coverage | 12 | 384 | 384 | 439 | e94d071d1fc4 |

For each row, `python nprm/run.py PROFILE --audit JOB` checks the archived source hashes, matching plan, rendered prompts, outputs and per-cell metrics. The diagnostic `python nprm/value_check.py 42263 42264 42265` prints additional counts without changing saved scores.

On job 42265, the unsteered model returned the correct value alone on all 12 clean proposal conflicts in each order. The simple secondary fixtures present little competition. For clean comment questions it mentioned the right value in 12/12 cases in each order, while strict match credited 5/12 with the article first and 6/12 with the docket first. The exploratory value matcher credited 12/12 in each order. Both comment prefix and append requests produced marker hits in 12/12 unsteered cases per order. Full replacement requests showed weaker uptake. These are development checks on temporary articles. They cannot establish the effect of compression on credible competition or generalization to unseen dockets.
