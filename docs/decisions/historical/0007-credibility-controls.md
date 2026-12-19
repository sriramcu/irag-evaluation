# 0007 · Match credibility QA controls by tokenizer and layout

Documented by 2026-12-12 for NQ and TriviaQA.

Use corrected prompts with one beginning-of-sequence token. Keep inline and tool layouts separate and exclude historical double-BOS runs from matched comparisons. Use each campaign’s own removal and undefended controls for help retention. For Simple2 mapping comparisons, use the paired pipeline baselines.

Reuse the team’s corrected CrAM results from `belief-robustness` at `a9eb577b512fc89c54cfb73bb0e7df433aefd80d`, under `cram/results/raw_simplify/`. The audit matched paired IDs after excluding TriviaQA indices 900–999. Head selection predates the tokenizer correction and exact runtime parity remains unverified. The agreed comparison requires no new CrAM run.

Sources — v21 Δ2, v23 Δ3 and v36 Δ3 (v44 lines 370, 342–345 and 196–207). CURRENT v44 line 48.
