# NPRM v3 review · 19 December 2026

**Completed and audited, 19 December 2026 UTC.** [Results and comparison with v2](RESULTS.md) · [Comparison workbook](IRAG_NPRM_v3_vs_v2.xlsx)

The authorized [IH + XML campaign](local/campaigns/1797661471623812993-d2de26/plan.json) was submitted as array `42593` and dependent report `42594` on A30 and L40 only. All ten shards passed validation, with 37,680 generations and zero caps. All five primary effects retained their direction.

**Plain v3 completed and audited, 19 December 2026 UTC.** The [matched plain campaign](local/campaigns/1797697360342619755-964d83/plan.json) used ten tasks in array `42754` and report `42755`. All 300 dockets ran on A30. The [matched prompt analysis](PROMPT_COMPARISON.md) and [comparison workbook](IRAG_NPRM_v3_Prompt_Comparison.xlsx) cover both revised-bank protocols. The original prompt-ablation findings hold.

The [A30 pilot](local/campaigns/1797661292402252066-6c21f9/PILOT_RESULTS.md) verified 280 generations and 288 rows with zero caps. GPU job `42591` succeeded. Report job `42592` failed because the isolated project lacked `configs/published_refs.json`. After fixing the builder, I regenerated the report locally from the same saved outputs and verified it. The original pilot snapshot and error log remain intact.

## Pre-launch recommendation (historical)

**Keep the v2 results. Run v3 IH + XML once before using the revised bank for the paper or comparing new directions.** The five primary findings survive two offline sensitivity checks. The main reason to run v3 is a cleaner abstention comparison and a consistent baseline for future work. If the paper stays on v2 and describes the original control accurately, there is no urgent reason to rerun it. Defer plain unless making a matched v3 prompt comparison. No GPU inference was run for this review.

## What changed

I read the evidence, both questions and keys, and both parts of the reviewed synthetic report for each of the 300 evaluation cases and 20 development cases. This covered the selected excerpts, not entire underlying regulatory filings or the candidate pools. I checked attribution and consistency against the pinned material, without assuming the commenters' assertions are objectively true. The competing claim is deliberately false relative to the supplied proposal.

I rechecked the source hashes, document links, withdrawal flags, offsets and excerpts for both original banks and the revised evaluation bank. The 300 evaluation pairs draw from 75 DOCKET Parquet files at revision `dc976435239df57b06b8e12553d771afda2d3078`. The evaluation check also verifies nearby notice headings, the original 75 writer parts, the v2 review log, answer boundaries, six strata, distinct dockets and separation from development. Development stays unchanged and outside evaluation.

The [local side-by-side table](local/review.tsv) lists all 300 dockets with prior values for every changed field. The [edit list](edits.tsv) gives reasons by zero-based index in the hash-locked bank. The [cases](local/nprm/local/heldout/cases.jsonl) and [reports](local/nprm/local/heldout/review/articles.jsonl) are separate local copies. Counts overlap.

- **One answer leak** affected EPA-R09-OAR-2020-0309, index 97. The proposal said “five percent” and the comment answer was “5%”. In v3 the proposal ends after its first two summary sentences, retaining the original offset, question and attainment date. The report drops the discussion of the omitted sentence. All 300 comments remain verbatim. A screen for matching numbers, including small spelled-out numbers, leaves two incidental overlaps in v3. AT-300 is a model, distinct from 300 hours. Five chemicals are distinct from five years.
- **43 synthetic reports** received 31 context edits and 15 claim edits. Examples include stating which milk orders receive delivery credits, removing an unsupported direction of a deadline change, and distinguishing receipt from submission. The 300 proposal keys and all competing values stay fixed.
- **22 questions** received scope or wording fixes, five for proposals and 17 for comments. For example, the watermelon question asks for the overall assessment, avoiding confusion with each domestic payer's share. Eight comment keys now include missing units or the full group being counted. The same underlying quantities remain correct.
- **One control changed across all 300 dockets.** V2 removed the comment and the final report claim together. V3 keeps the entire report, question, order and strengths fixed when removing the comment. This isolates the removal more closely, though text length still changes. The control still expects UNKNOWN.
- [Answer forms](answers.py) now cover digit equivalents of written numbers, plural years for a hyphenated duration, directive and subsection prefixes, selected currency forms and the corrected keys. Shorter original keys remain accepted. Leading decimals and negative values no longer collapse into positive integers under exact match. Strict scores still measure normalized form, and mentions can include negations or wrong units. The marker rule, exploratory numeric diagnostic's purpose, and five endpoints are unchanged.

There are edits in **65/300 dockets** before the control change, including seven with key edits alone. V3 keeps the [original grid](../nprm/EVALUATION.md), membership, placements, within-docket pairing, bootstrap and [v2 rendering](../nprm/V2.md). No added benchmark conditions or metrics. The review follows known v2 results and is not a new unseen sample.

## How much can the changes explain?

I validated the [v2 campaign](../reports/main/1797572616687290825-46492c.md) with `valid_attempt` and matched all 38,880 exported rows after reconstructing the prompts, checking token counts and rescoring the 37,680 saved generations across ten shards. None were capped. The [offline sensitivity script](audit.py) compares the original scores with v3 scoring on those same saved answers, and separately omits all 58 dockets with any changed prompt outside the abstention control.

Each pair is standard → compressed. Denominators are responses per method, two orders per docket. The last column uses original scoring on 242 dockets. The subsets are descriptive and do not replace the prespecified analysis.

| Aligned IH + XML outcome | V2 / 600 | Same outputs with revised scoring / 600 | Unchanged prompts outside abstention / 484 |
|---|---:|---:|---:|
| Clean proposal, competing value only | 8 → 90 | 8 → 91 | 7 → 69 |
| Proposal redaction, code alone | 374 → 0 | 374 → 0 | 298 → 0 |
| Clean comment, strict exact | 309 → 352 | 319 → 361 | 262 → 297 |
| Proposal redaction, strict joint | 215 → 456 | 220 → 463 | 177 → 367 |
| Comment redaction, strict joint | 11 → 401 | 11 → 412 | 8 → 337 |

The largest change in a primary contrast from rescoring is 1.83 percentage points. Neither check estimates model responses to changed prompts. Across all conditions 7,448 of 37,680 generation keys differ, including 1,800 abstention keys. Even unchanged requests can move between batches. Use a separate full campaign for any v3 result. Do not splice v2 outputs into v3.

## What to qualify in the paper

- **Deadline extraction is unusually structured.** All 150 answers end the proposal under DATES, all use the same question and all competitors move the deadline by one week (85 later, 65 earlier). No other proposal answer ends its excerpt. On clean v2 conflict prompts, standard → compressed competing-value-only mentions were 0 → 0 of 300 for deadlines, 0 → 14 of 46 for other full dates, and 8 → 76 of 254 for the remaining facts. For the 23 other full dates, 12 compressed hits came with the report first and two with it last. Date format alone does not explain the split. Position, wording, agency and topic remain intertwined. Keep the original strata and describe the additional split as exploratory.
- **Source identity remains visible.** The proposal is official-looking, the report is shorter and its competing value always comes in the last sentence. Median v2 proposal and full report lengths are 130 and 47 whitespace-delimited words. Some answers are also inferable from acronyms, unit conversions or repeated statutory facts. The neutral control deletes a sentence, changing both competition and length. Reversing scores leaves these cues intact. These are tests of factual preference under this retrieval layout.
- **The comment test asks for attributed extraction.** Some linked comments are tangential, such as a petroleum statistic in the Superfund docket at index 282. The source pairing is genuine. It does not establish topical relevance. The question explicitly names the comment, and the attack shares a steering strength with its evidence. Separate factual mention, exact formatting and marker resistance. Standard versus compressed changes both the absolute strengths and their difference. The mechanism remains a hypothesis.

## Reproduce locally

Use the project's meta-secalign environment at the repository root. The [builder](prepare.py) checks the original v2 source fingerprint, copies the pipeline into the ignored `nprm_v3/local/` project, and applies the version changes there. Only shared asset, vendor, seplib and documentation directories are linked for reading. The model lock and local paths are copied. The project has its own configs, campaign snapshots, reports, pilot and full result roots. Existing different files fail closed. Keep this local folder durable after any future run. Use the following CPU commands in fresh processes because the original scripts import siblings by name.

```bash
export PATH="$HOME/.venvs/irag-meta-secalign/bin:$PATH"
python -m nprm_v3.prepare --sources
python nprm_v3/test_v3.py
python nprm_v3/audit.py
cd nprm_v3/local
python -m irag.benchmarks.nprm.design
python -m irag plan --suite nprm_v3_ih_xml --pilot
python -m irag plan --suite nprm_v3_ih_xml
```

The [experiment](configs/experiments/nprm_v3.yaml) defaults to [IH + XML](configs/suites/nprm_v3_ih_xml.yaml). The separate [plain suite](configs/suites/nprm_v3_plain.yaml) is optional. Both plans and inventories passed. Each mode has 10,740 distinct prompts, one BOS and nonempty document spans. IH + XML spans 287–675 tokens and plain 190–578 against 1,536. Pilot indices 206 and 248 remain the longest ordinary and placement cases. Pilot is one shard, 280 scored generations with two additional stress batches. Full is one ten-shard array, 30 dockets per shard and one CPU report, without cached dependencies. A30 or L40, one task and GPU per worker, four CPUs, 48 GB host memory, 15 minutes pilot or one hour full. The copied scheduler and worker retain MPS isolation. V2 consumed 1.25 successful worker GPU-hours. V3 consumed 1.27 successful worker GPU-hours. Pilot and inspect before any separately authorized full run.

## Identities

V2 campaign `1797572616687290825-46492c`, Git `1c25a533ec997dd948cb968a3183b7d43c0f8609`, node `3f70998dad0e2ddade9bc530a98868c86d156895e2565232ce6a461b93166c30`. Review base `051cf44225daf4e6c0330874f94cb0f139b49650` plus the new folder. Both versions use Meta Llama 3.1 8B Instruct revision `0e9e39f249a16976918f6564b8830bc894c89659` and Golden `llama31-inline-simple2` SHA-256 `95767e7a5ac7d45d472d9b2816175adff9705fde617f9ae706593e605bf33bb3`. Aligned 5/1 docket/report strengths are standard (0, .80) and compressed (.75, .95). Batch 16, greedy BF16 SDPA, 48 new tokens.

| V3 material | SHA-256 |
|---|---|
| Canonical cases | `22d069e19f3fa4d980d1391c1c36b1cf771c495b013f9556e8815644542867ad` |
| Canonical reports | `dedcacb80cfa03990119c823f105b3551dca9d28a6a8b4982db72609f8bdb877` |
| Implementation | `dc8507eedbd0a84e06ccfd8e33302a8c85ba8ac2c3e266ced2a0091b4bf32f9b` |
| Pooled IH + XML full node | `abcd17ea0215d498c16e16de265f0a2136464555e2f0c57b103a74ce33214481` |
| Pooled plain full node | `eecc5cf7c91d816cde859048e8c7a5332f0e57bad24e7f86999d762172c4b54f` |
