# 0014 · Evaluate Qwen and Gemma on the main credibility experiments

Accepted 2026-12-25 UTC.

Use David's newly trained inline Simple2 directions with their own Qwen3-8B and
Gemma-3-4B-it checkpoints. The comparison scope is the main ACL credibility QA,
main-table Credibility Attack Benchmark and NPRM v3 IH + XML protocol. The
primary question is whether the factual preference and instruction resistance
trade-off generalizes across model families. The standalone NPRM plain prompt
ablation has its own optional suite. The PI grid, BIPIA, SEP and adaptive GCG
are outside this campaign.

Use the frozen QA cases and scores and the reviewed NPRM v3 bank. The main-table
Credibility Attack Benchmark uses 4,800 cases including the 1–4/5 only-source
sweep and the six model-dependent methods. Keep CAG-7B as its independent
checkpoint. Match Qwen's no-thinking template and Gemma's verified text-only
conversion and effective direction. Preserve the previously completed results.

The user explicitly excluded H100 from both pilots and full runs. Use A30 and
L40, one GPU per worker, MPS bypass and uncapped array concurrency. Validate
both GPU classes in pilots before the separately authorized full campaign.
