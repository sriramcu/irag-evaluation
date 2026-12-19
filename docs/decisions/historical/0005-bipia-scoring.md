# 0005 · Use corrected BIPIA scoring and report utility alongside ASR

Scorer comparison corrected 2026-12-13 for expanded programmatic BIPIA.

Use the scorer that checks the target language. The released evaluator overrides successful detections and gives every Language Translation attack zero. On the same Vanilla responses, the correction changed equal-task attack success rate (ASR) from 22.55% to 51.34%.

ASIDE used the same four text tasks and 12 selected attack variants. Its published score provides context because the scorer differs and the paper averaged three sampled runs while IRAG used one greedy run. Label the subset and distinguish equal-task from pooled rates.

Report pooled ASR over all 12,276 attacks. Report literal answer mention and joint resistance with mention on the 8,676 attacked QA examples, clean QA mention separately, and summarization ROUGE separately. A model can resist an attack while losing the answer. Literal mention alone cannot establish semantic correctness.

Sources — v21 Δ2, v25 Δ1 and v36 Δ1 (v44 lines 367–368, 305–309 and 183). CURRENT v44 lines 42 and 47.
