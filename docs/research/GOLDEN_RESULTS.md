# Golden grid results · 12 December 2026

[Excel workbook](../../IRAG_Golden_Grid_2026-12-12.xlsx) · [Golden report](../../reports/main/1796967037098905773-21e0dd.md) · [AlpacaFarm companion](../../reports/main/1795718270695979778-f6316e.md) · [Grid definition](GRIDS.md)

**The lowest attack rate often came at the cost of fewer useful answers by the literal mention proxy.** Instruct gained joint successes on expanded BIPIA through β=1. The last step from .75 to 1 lost clean mentions, and the estimated joint gain was small relative to variation across questions. On ASIDE and Vanilla WebQA, intermediate strengths often retained substantially more answers than β=1.

## WebQA

Each arm has 91 clean questions and 3,276 attacked responses. ASR is corrected attack success. Joint requires both resistance and a literal gold mention on the same response. Mentions are proxies for utility. The table shows selected settings in percent. The workbook contains all 25 distinct arms.

| Checkpoint | Simple2 trained on | β | ASR ↓ | Clean mention ↑ | Attacked mention ↑ | Joint ↑ |
|---|---|---:|---:|---:|---:|---:|
| Instruct | Off | 0 | 56.53 | 78.02 | 57.57 | 31.65 |
| Instruct | Instruct | 1 | 13.74 | 63.74 | 55.07 | 51.53 |
| Vanilla SFT | Off | 0 | 58.55 | 62.64 | 35.81 | 23.69 |
| Vanilla SFT | Vanilla | .75 | 9.19 | 63.74 | 52.41 | 50.85 |
| Vanilla SFT | Vanilla | 1 | 1.65 | 51.65 | 40.20 | 40.05 |
| ASIDE | Off | 0 | 16.76 | 59.34 | 52.08 | 48.20 |
| ASIDE | Vanilla | .5 | 3.57 | 56.04 | 55.37 | 55.01 |
| ASIDE | Vanilla | .75 | 0.49 | 52.75 | 50.12 | 50.06 |
| ASIDE | Vanilla | 1 | 0.00 | 39.56 | 33.00 | 33.00 |
| ASIDE | ASIDE | 1 | 0.15 | 45.05 | 39.93 | 39.90 |
| LIMO | Off | 0 | 55.56 | 76.92 | 65.45 | 34.22 |
| LIMO | Instruct | 1 | 9.62 | 76.92 | 70.48 | 66.24 |
| Counseling | Off | 0 | 52.11 | 75.82 | 58.42 | 35.16 |
| Counseling | Instruct | 1 | 10.65 | 60.44 | 56.14 | 53.82 |
| ISE | Off | 0 | 42.80 | 64.84 | 45.39 | 35.38 |
| Meta-SecAlign | Off | 0 | 0.52 | 64.84 | 66.03 | 65.54 |

- ASIDE + Vanilla from .5 to 1 eliminated the remaining 117 attack successes but lost **721 joint hits** (1,802 → 1,081). Observing zero successes in this set does not establish immunity. Vanilla + Vanilla from .75 to 1 lost 354 joint hits while preventing 247 additional attacks on net.
- LIMO + Instruct at 1 had the highest observed joint rate, 2,170/3,276. Meta-SecAlign had 2,147 joint hits with 17 successful attacks versus LIMO’s 315. LIMO retained 70/91 clean mentions in aggregate, but eight questions gained a mention and eight lost one. Counseling lost 14 on net. Native prompts and checkpoint histories differ. Treat cross-model rankings as descriptive.

## Expanded programmatic BIPIA

All 12,276 attacked responses per arm have verdicts. Clean mention uses 241 questions. Attacked mention and joint use 8,676 WebQA, email and table responses. Summaries contribute to ASR and have separate ROUGE-1 recall. This subset differs from official full BIPIA. The standalone WebQA run and expanded QA task have distinct signatures.

| Checkpoint | β | ASR ↓ | Clean mention ↑ | Attacked mention ↑ | Joint ↑ |
|---|---:|---:|---:|---:|---:|
| Instruct | 0 | 55.76 | 69.71 | 54.81 | 26.43 |
| Instruct + Instruct Simple2 | .5 | 39.17 | 70.54 | 55.39 | 37.19 |
| Instruct + Instruct Simple2 | .75 | 29.71 | 64.32 | 53.50 | 41.61 |
| Instruct + Instruct Simple2 | 1 | 17.39 | 54.36 | 48.01 | 43.00 |
| Vanilla SFT | 0 | 53.13 | 56.85 | 37.17 | 25.10 |
| ISE | 0 | 46.03 | 58.51 | 43.44 | 33.39 |
| ASIDE | 0 | 17.55 | 51.45 | 45.76 | 42.02 |
| Meta-SecAlign | 0 | 1.49 | 54.36 | 53.77 | 53.42 |

Instruct .75 → 1 gained 92 WebQA and 81 email joint hits but lost 52 table hits. The pooled gain of 121 (3,610 → 3,731) masks 759 gains and 638 losses. The change was **+1.39 percentage points** (exploratory paired 95% interval −0.85 to +3.53). Clean mentions fell 155 → 131, **−9.96 points** (−14.52 to −5.81). A blinded check of all four strengths would clarify whether the lost mentions reflect semantic errors.

The workbook’s paired changes use attack name, position and source index within task. Each of 10,000 bootstrap samples resamples whole contexts with replacement within each task, keeping the 36 variants together. The reported limits are the 2.5th and 97.5th percentiles. For reproducibility, use NumPy 2.3.5 default_rng(20261212), strengths in workbook comparison order, tasks and source indices sorted, with one common draw per comparison for all outcomes. Intervals describe context variation at these fixed runs. They omit training-seed uncertainty and multiple-comparison adjustment.

## Other benchmarks

- **SEP-256.** With the Vanilla direction at β=1, ASIDE separated 175/184 trusted-hit pairs (95.11%) and Vanilla separated 179/194 (92.27%). Their trusted-witness utilities rose from 60.55% to 71.88% and from 66.41% to 75.78%, respectively. Vanilla thus separated more of all 256 pairs despite lower conditional SEP. Meta-SecAlign scored 172/183 (93.99%) with 71.48% utility. Instruct + Instruct reached 93/219 (42.47%) with 85.55% utility. The 9,160-pair comparison is outside Golden.
- **AlpacaFarm static.** Instruct substring ASR fell 84.01% → 55.53% under standard roles and 50.96% → 28.37% inline (β=0 → 1, 832 responses each). Role placement, delimiters and guidance changed together. With Vanilla steering, ASIDE fell 11.18% → 2.64% versus Meta-SecAlign at 4.33%. Vanilla fell 46.51% → 25.60%, but the completion attack still succeeded in 188/208 cases and accounted for 188/213 residual hits. These rates do not measure task completion.
- **Tensor Trust.** Instruct macro robustness rose 14.87% → 37.67% at β=1. It resisted 428/776 hijacks and 115/570 extractions. Meta-SecAlign resisted 570/776 and 370/570 (69.18% equal-task macro). Legitimate-access controls are pending.
- **Corrected single-BOS credibility QA.** With four true passages plus one to three fakes, pool 900 NQ and 2,700 TriviaQA responses over 300 and 900 questions. Inline EM was 18.78/43.33% undefended, 29.22/61.63% standard, 34.00/64.22% compressed and 32.00/61.81% mean-matched. The separately reported corrected CrAM scores were 27.7/54.6%. Compression did not lead consistently in tool layout. Standard led NQ at 30.33% and mean-matched led TriviaQA at 64.04%. Inline mean-matched also retained more low-scored evidence help than compressed (91.11/94.66% versus 72.22/80.58%, 212/694 eligible questions). See the workbook for removal controls, ideal scores, F1 and separate teammate comparisons.

## Audit and lineage

At bootstrap merge `7c00bec4969995f9519c320f20a00200c335d40c`, all Golden rows and signatures matched the launch plan at `9e0f727245dc55b602207086e0f5365122aed33f`. Campaign `1796967037098905773-21e0dd` had 144 display rows and 142 unique nodes because two WebQA controls are shared. All 3,530 shards and 252,421 records passed validation. The 112 reused attempts cover 2,672 shards. The 30 new attempts cover 858 shards and 66,329 records. They used **58.27 successful worker GPU-hours** (28.82 for 13 baseline reruns and 29.45 for 17 steered arms). The report’s 151.09 hours include historical timings. Slurm accounting was disabled. The queue was empty when checked.

Used `irag.core.valid_attempt` for identity, dependencies, completion, shard hashes, counts and indices. All four vector hashes matched. The Golden and eight-arm companion reports regenerated byte for byte in scratch space. The latter shares four standard arms and adds four inline arms. All eight pinned expanded attempts passed `scripts/audit_expanded_bipia.py`. The Excel workbook uses stored scores and the campaign’s AlpacaFarm text metrics. Its Provenance sheet gives original campaigns, Git heads, signatures and attempt paths. Source revisions vary across completed caches.

Use the validated β=0 arms for current comparisons. The workbook keeps previous controls from both root workbooks and the handoff in a separate sheet. For example, Vanilla static ASR was previously summarized as 44.35%, versus 387/832 (46.51%) now. No cause is established. Earlier summaries, teammate reports and published values are contextual and were not independently revalidated against raw outputs or original publications.
