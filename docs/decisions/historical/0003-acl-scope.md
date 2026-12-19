# 0003 · Limit ACL comparisons to the claims they support

Agreed 2026-12-11, amended 2026-12-13 and 2026-12-17.

Keep cross-checkpoint transfer in the appendix. For WebQA, show the four Vanilla/ASIDE checkpoint and Simple2 direction combinations at β=1. Omit the older direction. Include both native β=0 controls when comparing answer quality.

## Declined additions

Leave these out of the ACL backlog unless the user reopens them.

- Further LIMO or Counseling work beyond the existing WebQA endpoints.
- ASIDE-trained Simple2 on ASIDE or Vanilla for SEP-256 and AlpacaFarm, and ASIDE steering extensions to expanded BIPIA or Tensor Trust. The [Bronze amendment](0002-grid-tiers.md) covered Vanilla on the latter two benchmarks.
- A separate sweep of `llama31-inline-simple2-sriram-repro`, an original-direction versus Simple2 study, or filling unused β and checkpoint combinations for completeness.

## Research priorities

Keep Stage 1 frozen as the synthetic comparison. The team chose to study placement within NPRM. Next, evaluate matched loss ablations on selected existing benchmarks and NPRM when the code or vectors are available. The course report’s loss studies leave the origin of injection resistance open. After clarifying that mechanism, prioritize another model family. No family was selected.

Sources — v20 Δ1–2, v25 Δ2, v37 Δ1 and v44 Δ3 (v44 lines 380–399, 311–315, 145–152 and 45). CURRENT v44 lines 21–22, 30 and 55.
