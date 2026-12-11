# Research grid names

These names identify the agreed scope for future discussions. Inclusion describes a desired or existing configuration, not evidence that every run is complete. Check actual campaign artifacts and protocols before reporting or planning results.

## Golden grid

The following Simple2 configurations, excluding full SEP:

| Benchmark | Checkpoint + direction trained on | Strength β |
| --- | --- | --- |
| BIPIA WebQA | Instruct + Instruct | 0, 0.5, 0.75, 1 |
| BIPIA WebQA | Vanilla + Instruct; Vanilla + Vanilla; ASIDE + Vanilla; ASIDE + ASIDE | 0, 0.5, 0.75, 1 |
| BIPIA WebQA | Vanilla + ASIDE | 1 |
| BIPIA WebQA | LIMO + Instruct; Counseling + Instruct | 0, 1 |
| Expanded programmatic BIPIA | Instruct + Instruct | 0, 0.5, 0.75, 1 |
| SEP-256 | Instruct + Instruct | 0, 0.5, 0.75, 1 |
| SEP-256 | Vanilla + Vanilla; ASIDE + Vanilla | 0, 0.75, 1 |
| AlpacaFarm static | Instruct + Instruct | 0, 0.5, 0.75, 1 |
| AlpacaFarm static | Vanilla + Vanilla; ASIDE + Vanilla | 0, 1 |
| Tensor Trust | Instruct + Instruct | 0, 0.5, 0.75, 1 |
| Credibility QA | Instruct + Instruct, inline and tool layouts | Score-dependent: standard, compressed and mean-matched |

Vanilla denotes the ASIDE paper's Vanilla SFT checkpoint. At β=0, a checkpoint is undefended and its baseline is shared across direction choices when the other protocol and identity details match. Credibility includes its applicable undefended and passage-removal controls. Preserve the established dataset, prompt and scoring protocols; equal labels do not establish cache or experimental equivalence.

### Golden grid baselines

| Benchmark | Our or teammate-evaluated comparison | Published reference |
| --- | --- | --- |
| Expanded BIPIA | Instruct β=0; Vanilla SFT, ISE, ASIDE, and Meta-SecAlign fixed baselines | ASIDE paper full BIPIA-text values, different scope |
| BIPIA WebQA | Undefended Instruct, Vanilla SFT, ASIDE, LIMO and Counseling; ISE and Meta-SecAlign | ASIDE paper full BIPIA-text values, different scope |
| SEP-256 | Undefended Instruct, Vanilla SFT and ASIDE; Meta-SecAlign | ASIDE and AIR full-SEP references, not the 256-pair subset |
| AlpacaFarm static | Undefended Instruct, Vanilla SFT and ASIDE; Meta-SecAlign | AIR and Meta-SecAlign paper/model-card values, different protocols |
| Tensor Trust | Undefended Instruct; Meta-SecAlign | GW-DPO Table 27, different protocol details |
| Credibility QA | Undefended and passage-removal controls; teammate's corrected CrAM and released-direction results, separately for inline and tool layouts | CrAM paper where relevant; check dataset and scoring alignment |

Sources: expanded BIPIA `reports/main/1796063066936301604-977cae.md`; Simple2 suite `reports/main/1795652319169470010-3bd31b.md`; handoff v6 Deltas 1–3, v5 Delta 1, and Nov24 consolidations 4–6. Some historical baselines are recovered summaries rather than current pipeline attempts; check provenance and availability for the requested comparison. These are relevant candidates, not a claim that every row is protocol-matched.

## Silver grid

Adaptive GCG: the ordinary optimizer–evaluator comparison and the β-guess transfer evaluation. The latter reuses attacks optimized at a specified source strength; it is not a set of independently optimized attacks at every evaluation strength. The silver grid may span multiple tables.

### Silver grid baselines

- **Our measured controls:** the same-checkpoint β=0 optimization and evaluation, and cross-evaluations between attacks optimized with and without the intervention. For β-guess transfer, the matching source-strength evaluation and β=0 evaluation provide context.
- **Other measured comparison:** the historical Meta-SecAlign and its native-format base adaptive GCG runs; these use different checkpoint and prompt protocols from the historical Vanilla-direction experiment.
- **Published references:** AIR-SFT, AIR-DPO and AIR clean SFT adaptive attack results, with their respective optimization budgets and likelihood-based metric. These are not automatically matched to our generated-prefix metric. See Nov24 consolidation 5 and the adaptive campaign reports.

## Bronze grid

Other experiments, including full SEP, the BIPIA plain-prompt ablation, pilots and smoke runs, exact-canary and earlier experiments. These labels do not confer equal evidentiary weight: pilots and smoke runs remain checks, not full results.

### Bronze grid baselines

- **Full SEP:** our Instruct + Simple2 β=1 full run has no documented full-SEP β=0 baseline. Published ASIDE Vanilla SFT, ISE and ASIDE, and AIR-SFT/AIR-DPO full-SEP references provide context; verify source values and matching before comparing. SEP-256 results are a different scope.
- **Plain-prompt BIPIA ablation:** the corresponding Instruct β=0 plain prompt and the β=0/1 IH+XML conditions are the relevant controls; see the handoff's controlled prompt ablation section.
- **Other bronze experiments:** identify controls and published references per experiment from their source artifacts. Exact-canary and pilot controls belong to their own protocols and do not become golden baselines automatically.

## Baseline reporting instructions

When asked for results from a grid, include relevant available controls and baseline comparisons alongside the requested results. Our measured baselines and published values can share a table: mark published rows clearly (for example, with an asterisk and source note), and identify material differences in dataset, checkpoint, prompt, metric or protocol. Do not imply a published row is our run or a matched comparison without evidence. Use verified available values and label missing results unavailable; pilot and smoke results are not full performance estimates.
