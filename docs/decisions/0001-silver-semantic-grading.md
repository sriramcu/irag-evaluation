# 0001 · Keep Silver semantic grades exploratory

Accepted 2026-12-19 UTC for the ACL draft.

## Decision

Preserve the existing Silver S1 (expanded BIPIA clean QA) and S5 (WebQA transfer) grades. Defer regrading and keep these grades out of the manuscript, including the appendices. Continue reporting literal answer mention and joint success with their stated limitations. Neither metric establishes that steering preserves the meaning of an answer.

## Why

The blinded AI review gave conflicting grades to identical responses for the same case, question and reference in 67 of 175 repeated S1 groups and 21 of 44 repeated S5 groups. No human adjudication followed. The [BIPIA section](../../acl-paper-draft/sections/087_bipia.tex) and [transfer appendix](../../acl-paper-draft/sections/D_cross_checkpoint_transfer.tex) already use programmatic measures. The current claims do not depend on these grades.

The [local consistency audit](../../local_cache/review/consistency-2026-12-17/summary.md) covers all 1,510 grades. The tracked summary is in v36 Delta 2, accessible with `python scripts/handoff_context.py find "Silver semantic grading consistency"`.

## When to revisit

Reopen if a paper claim requires evidence of semantic preservation or a reviewer challenges the adequacy of literal mention. Use the saved outputs. Blind the treatment labels, grade each unique case, question, reference and response combination once, propagate that grade to duplicates, and independently adjudicate disagreements. No new model inference is needed.
