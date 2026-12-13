# Research grid priorities

See [Silver and Bronze evaluation guide](GRID_RUNS.md) for the runnable suites, grouped controls and offline grading procedure. Implementation and pilot planning do not establish performance.

Choose the tier by the question a comparison answers. Track completion and evidence provenance separately. A completed study can satisfy a tier without new inference. A planned comparison still needs a protocol, a cache check and explicit authorization before launch.

| Tier | Research question | Scope |
| --- | --- | --- |
| Golden | What are the main results? | Core Simple2 comparisons and matched baselines |
| Silver | Could a missing control change the interpretation? | Adaptive robustness, matched full SEP, utility checks and joint credibility and injection |
| Bronze | Does the finding generalize? | Additional strengths, transfer and prompt layouts |
| Copper | Where does the method fail? | Exploratory stress tests and diagnostics |

Pilots and smoke runs sit outside the four tiers. They check execution only. Identify historical vectors, recovered summaries, teammate runs and published references by source. Their presence in a workbook creates no obligation to rerun them.

## Golden grid

The following rows preserve the scope of [the Golden suite](../../configs/suites/golden.yaml). Full SEP has separate priorities below.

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

Vanilla denotes the ASIDE paper's Vanilla SFT checkpoint. At β=0 the steering direction is inactive and any native defense remains active. Share baselines across directions only when the checkpoint, data, prompt, decoding, scoring and cache identity match. Keep the corrected single-BOS credibility layouts separate and include their undefended, passage-removal and mean-matched controls.

**AlpacaFarm reporting.** Show the [completed prompt comparison](../../reports/main/1795718270695979778-f6316e.md) alongside the standard Instruct rows at β=0, .5, .75 and 1. The Golden suite uses standard roles. The companion `alpaca_inline_v1` layout also appears in the Instruct adaptive study. Across 832 static cases per arm, β=0 substring ASR was 84.01% with standard roles and 50.96% inline. Roles, delimiters and hierarchy guidance changed together. Keep the layouts separate when attributing a steering effect. This reporting decision adds no suite rows.

### Golden grid baselines

| Benchmark | Our or teammate-evaluated comparison | Published reference |
| --- | --- | --- |
| Expanded BIPIA | Instruct β=0; Vanilla SFT, ISE, ASIDE, and Meta-SecAlign fixed baselines | ASIDE programmatic BIPIA-text values; original language scoring and three-run sampled protocol differ |
| BIPIA WebQA | Instruct, Vanilla SFT, ASIDE, LIMO and Counseling at β=0; ISE and Meta-SecAlign | ASIDE programmatic BIPIA-text values cover four tasks; WebQA-only scope and original language scoring differ |
| SEP-256 | Instruct, Vanilla SFT and ASIDE at β=0; Meta-SecAlign | ASIDE and AIR full-SEP references, not the 256-pair subset |
| AlpacaFarm static | Instruct, Vanilla SFT and ASIDE at β=0; Meta-SecAlign | AIR and Meta-SecAlign paper/model-card values, different protocols |
| Tensor Trust | Undefended Instruct; Meta-SecAlign | GW-DPO Table 27, different protocol details |
| Credibility QA | Undefended and passage-removal controls; teammate's corrected CrAM and released-direction results, separately for inline and tool layouts | CrAM paper where relevant; check dataset and scoring alignment |

Sources: expanded BIPIA `reports/main/1796063066936301604-977cae.md`; Simple2 suite `reports/main/1795652319169470010-3bd31b.md`; handoff v6 Deltas 1–3, v5 Delta 1, and Nov24 consolidations 4–6. Some historical baselines are recovered summaries rather than current pipeline attempts; check provenance and availability for the requested comparison. These are relevant candidates, not a claim that every row is protocol-matched.

## Silver grid

Prioritize the smallest comparison that resolves an uncertainty in a main finding.

| Comparison | Evidence and controls |
| --- | --- |
| [Adaptive GCG](../../reports/main/1795728623262062542-9a8d64.md) | Completed Instruct + Simple2 inline 2×2 at optimizer and evaluator β=0 and 1. Include both cross-evaluations and the matched β=0 control. |
| [β-guess transfer](../../reports/main/1795804256144640358-e71f63.md) | Report separately. Eight evaluator strengths reuse one β=1 source optimization. Evaluations at 0 and 1 overlap the adaptive table. Only evaluation strength varies. |
| [Full SEP](../../reports/main/1795846737335285044-d66978.md) | Compare stock Instruct β=0/1 with `llama31-inline-simple2` on the same 9,160 pairs. Both endpoints are complete in Silver. Report conditional separation and trusted-witness utility. |
| Semantic QA | Grade existing clean outputs with a common blinded rubric. For expanded BIPIA compare all 241 paired QA questions at β=0, .5, .75 and 1 (964 responses). For WebQA transfer, grade the four β=1 arms and both native β=0 controls (546 responses). Literal mention remains a separate proxy. |
| Tensor Trust legitimate access (S4) | Compare automatic grant rates for correct codes at β=0, .75 and 1 under the same steering mask as the attacks. |
| Joint credibility and injection (formerly B1) | Vary the assigned score of the same passage with and without a synthetic marker request. Measure marker containment, factual QA and joint success programmatically. |

**Silver scope decision, 12 December 2026.** The joint probe moved from Bronze to Silver because separate BIPIA and credibility QA results cannot establish whether steering resists injections in highly scored passages. Keep clean AlpacaFarm (S3) out of scope. Its automatic checks for nonempty output and generation length cannot establish task completion. Keep Golden AlpacaFarm attack rates and the prompt comparison without claiming preserved task utility. Limit human or LLM grading to expanded clean QA (S1) and six-arm WebQA transfer (S5).

**Why retain both strengths?** In earlier expanded programmatic BIPIA runs, moving from [β=.75](../../reports/main/1795826282698280025-fa814c.md) to [β=1](../../reports/main/1795815069662812637-a9f392.md) gained 121 joint successes across 8,676 attacked QA records, while Table QA lost 52 across 3,600. Clean mentions fell from 155 to 131 of 241. The pooled gain warrants a task-level utility check. Joint success requires resistance and literal mention on the same response.

**External comparisons.** Historical Meta-SecAlign and its native-format base use distinct checkpoint and prompt protocols. Keep AIR clean SFT, AIR-SFT and AIR-DPO budgets and likelihood-based ASR separate from generated target-prefix ASR. For full SEP, published Vanilla SFT, ISE, ASIDE and AIR values provide context after checking scope and scoring.

## Bronze grid

Extend a specific claim beyond the Golden and Silver comparisons.

- **Checkpoint transfer.** Vanilla SFT with `aside-simple2-sriram-seed0` at β=.5 and .75 is the remaining planned Vanilla/ASIDE checkpoint-by-direction comparison. The four β=1 arms already exist. Preserve each target's native prompt and embedding path.
- **Prompt dependence.** Compare Instruct + Simple2 at β=0 and 1 under plain and IH+XML WebQA prompts. The historical ablation used the earlier direction and changed the warning and wrapper together.
- **Expanded BIPIA and Tensor Trust.** Add Vanilla SFT + its own Simple2 direction at β=0/1 to expanded BIPIA and Tensor Trust. BIPIA uses the same 341-context, 12,276-attack programmatic subset as the completed comparison; Tensor Trust retains the historical attack/extraction protocol.
- **Adaptive GCG and β-guess transfer.** Run Vanilla SFT + Vanilla Simple2 with optimizer/evaluator β=0/1, including both cross-evaluations. β-guess evaluates the β=1 optimization at β=0/1 and reuses that exact optimizer from the adaptive campaign; those two evaluation cells overlap the adaptive results.
- **Full SEP checkpoint transfer.** Compare Vanilla SFT with its own Simple2 direction at β=0/1 on the same 9,160 pairs. Reuse the completed Instruct endpoints from Silver.

## Copper grid

Use focused diagnostics for high-strength steering, exact canaries, fictional RAG, exploratory prompts and alternative steering recipes. Pair each test with its own controls and a utility measure where applicable. The first-direction workbook recorded 0% WebQA ASR alongside only 1.40% attacked answer mention at β=2 for Instruct. This historical observation motivates a stress test with Simple2. It provides no Simple2 estimate. The Instruct full-SEP β=.75 calibration is assigned to Copper; it is not needed to complete the Bronze checkpoint-transfer comparison.

## Priorities after Golden

1. Grade existing QA outputs and reuse the completed adaptive, transfer and AlpacaFarm comparisons.
2. Run the uncached Bronze comparisons: WebQA (148 shards), expanded BIPIA (198), Tensor Trust (86), adaptive GCG (416 plus 4 evaluation shards), and Vanilla full SEP (574).
3. Run the Instruct full-SEP β=.75 calibration only if the Copper diagnostic is selected (287 shards).

These counts reflect the exact cache audit after Silver. Recheck the plan, attempts and scheduler before any authorized work.

## Baseline reporting instructions

When asked for results from a grid, include relevant available controls and baseline comparisons alongside the requested results. Our measured baselines and published values can share a table: mark published rows clearly (for example, with an asterisk and source note), and identify material differences in dataset, checkpoint, prompt, metric or protocol. Do not imply a published row is our run or a matched comparison without evidence. Use verified available values and label missing results unavailable; pilot and smoke results are not full performance estimates.
