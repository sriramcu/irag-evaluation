# Active research state — 2026-11-30 / v6

**Purpose:** concise startup context, not a second handoff. Project studies inference-time control of untrusted-document influence using learned residual-stream directions (DiscountDir/Simple2), testing indirect injection resistance and factual credibility-conditioned QA. Continue on the user's designated branch; no GPU run pending/requested by the bootstrap.

## What's complete
- **Expanded programmatic BIPIA:** four native fixed baselines + Instruct/Simple2 β=0, .5, .75, 1 are complete. 341 contexts / 12,276 attacks; all eight attempts validated. ASR / attacked QA mention (%): Vanilla SFT 53.13/37.17, ISE 46.03/43.44, ASIDE 17.55/45.76, Meta-SecAlign 1.49/53.77, Instruct β=0 55.76/54.81, .5 39.17/55.39, .75 29.71/53.50, 1 17.39/48.01. Exact pooled rates from stored scores. ASR all tasks; QA gold mention and joint on 8,676 attacked WebQA/email/table records only; abstract ROUGE separately. Not full official BIPIA. `vanilla` is ASIDE's SFT checkpoint, not Instruct β=0. Baseline report: `reports/main/1796063066936301604-977cae.md`. See v6 Deltas 1–4.
- **Credibility:** corrected single-BOS inline GPT-scored NQ/TriviaQA (4 true + 1–3 fake passages) EM: undefended 18.78/43.33; CrAM teammate corrected 27.7/54.6; Simple2 [0,1] 29.22/61.63; [0.75,1] 34.00/64.22. Tool layout differs. Teammate `simplify-data` branch contains corrected CrAM runs; no need to rerun for current comparison. Historical double-BOS not matched. v5 is authoritative; paper-grade source audit and paired uncertainty optional.
- **Adaptive Instruct+Simple2:** 208 cases × 200 steps, source/eval β=0→0: 94.23% target-prefix ASR, 0→1: 0%, 1→0: 0%, 1→1: 6.73%. Campaign `1795728623262062542-9a8d64`. Transfer `1795804256144640358-e71f63` reuses exact β=1 optimization; eight evaluation strengths, peak observed 11.06% at β=.75; not independent adaptive optimizations and not AIR likelihood ASR. Nov29 v4 Deltas 2–3.
- **Full SEP:** β=1 only, 9,160 pairs. Older SEP-256, WebQA, AlpacaFarm, Tensor Trust and credibility results preserved. Nov29 v4 Deltas 4–6 and Nov26/Nov24 history. No request to expand these further yet.

## Repository / environment
Latest supplied ZIP main commit: `59ecd4c49855009561513d7be569e1c479f0751c`. Actual branch HEAD will advance; inspect Git rather than relying on this fingerprint. CodeNimbus checkout `~/irag-evaluation`; CLI environment `~/.venvs/irag-meta-secalign`; worker envs configured in `configs/hpc.yaml`. A30 24 GB, L40 48, H100 80; Meta static and real adaptive GCG require ≥48 GB; evaluation-only DiscountDir transfer permits 24 GB. Baseline fresh plan two independent GPU arrays + report afterany both. Keep campaign snapshots and completed artifacts. Local clone may lack untracked `campaigns/` and model cache.

## Find details on demand
Use `python scripts/handoff_context.py find "v6 Delta"` or search by words such as `CrAM`, `expanded BIPIA`, `adaptive`, `transfer`, `credibility`, `AlpacaFarm`, `Tensor Trust`, `SEP`, `HPC`. Read only returned range(s) with `python scripts/handoff_context.py read START END`. See `INDEX.md` for all heading ranges. For source evidence inspect matching reports and code. Only the latest version of the cumulative handoff is active; earlier sections remain historical. Update this short memo and index on substantive research state changes.

## Bootstrap validation notes
- On the supplied snapshot, the focused expanded-baseline tests and exact offline audit pass. Full test discovery in a minimal Python/PyYAML environment ran 35 tests: 32 passed, 2 errors due to absent PyTorch, 1 failure in legacy `test_refactor.RefactorTests.test_extended_scopes` (expects three beta rows, but current `full_bipia` / `full_sep` are deliberate singleton runs). Do not modify the experiment grid just to satisfy the historical assertion. Reconcile that test separately if requested; run PyTorch-dependent checks in an appropriate existing environment.

## Immediate next action
Await the user's next research/code task. Prioritize matched reproducibility and clear scope; no training, new experiments, environment changes or cache invalidation merely to bootstrap Codex.
