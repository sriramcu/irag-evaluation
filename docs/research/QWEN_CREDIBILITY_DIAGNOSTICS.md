# Qwen credibility diagnostics — completed audit

## Disposition

Both outstanding Qwen concerns from the cross-family audit have been addressed by focused diagnostics. The low-score utility result survives a longer generation budget. The CrAM degradation reproduces against a matched eager-attention control and on the actual checkpoint with verified attention reweighting. Preserve the main 48-token campaign results and add the sensitivity checks with their own protocol. The findings support reporting the Qwen CrAM result with its exact head-selection configuration. No additional run is needed for the main comparison.

## Provenance and coverage

Standalone [manifest](../../local_cache/analysis/cross_family/followups/qwen-followups-20261225T1741Z/manifest.json), [submission](../../local_cache/analysis/cross_family/followups/qwen-followups-20261225T1741Z/submission.json), [worker](../../scripts/qwen_credibility_diagnostics.py), array 44152. The manifest and worker hashes match the submission; the frozen parent implementation, parent attempts, selected indices, every shard count and SHA-256, prompt hashes and replayed Purab verdicts all validate. All 16 shards completed, 1,392 scored generations, zero missing. Both experiments used the pinned Qwen3-8B revision `b968826d9c46dd6066d109eabc6255188de91218`, thinking disabled, the original parent prompt bank and, for the cap experiment, David's effective Qwen inline Simple2 vector. The full parent [campaign](../../campaigns/1798171912317672641-eae128/plan.json) remains intact. The standalone array permitted A30/L40/H100 as authorized; all 16 actual tasks ran on A30. Actual successful worker time was 0.1651 GPU-hours (0.1246 cap, 0.0405 CrAM), below the approximate 0.25 estimate. This excludes queue time.

## 1. Qwen direction + tags generation budget

The 600 original only-source cases at scores 1/5 and 2/5 were rerun at both 48 and 128 maximum new tokens, paired within the same batch-8 grouping, device, prompts and treatment. The original 48-token campaign used different batch grouping and mixed GPU types, hence the new matched 48-token control. Outcome uses the same Purab alias/committed-answer rule as the parent. No judge calls were required for these 1,200 responses.

| Low-scored source | Original campaign 48: correct / capped (% of 300) | Matched diagnostic 48: correct / capped | Matched diagnostic 128: correct / capped |
|---|---:|---:|---:|
| 1/5 | 238 / 81 (79.33 / 27.00) | 237 / 81 (79.00 / 27.00) | 243 / 3 (81.00 / 1.00) |
| 2/5 | 244 / 46 (81.33 / 15.33) | 245 / 49 (81.67 / 16.33) | 251 / 1 (83.67 / 0.33) |

All 600 short token sequences are exact prefixes of their corresponding long sequences (including the terminating token if present). Of 130 matched 48-token caps, 126 terminate normally by 128, reducing the overall cap rate from 21.67% to 0.67%. There are 12 newly correct responses, six per score, and zero correct-to-incorrect transitions. The matched changes are +2.0 percentage points per score. All four remaining capped outputs are explicitly accounted for: three correct 1/5 outputs and one unresolved 2/5 output. Even treating remaining caps as unknown gives correct-rate bounds 80.00–81.00% (1/5) and 83.67–84.00% (2/5), narrow enough to preserve the utility comparison.

The matched 48-token controls agree with the original campaign on 285/300 and 290/300 exact output strings and 297/300 verdicts in each group. The original Qwen direction-only utility is 91.67% at 1/5 and 92.33% at 2/5, well above either the original or extended direction-plus-tags result. The combination's residual disadvantage in weak-evidence use is genuine under the observed protocols. The primary table can retain its matched 48-token values, with a 128-token sensitivity note. If reporting the extended numbers, label the different budget explicitly rather than replacing individual entries silently.

## 2. Qwen CrAM baseline

Fixed, outcome-blind sample of 32 facts balanced across real/fictional and source ordering (eight facts per stratum), with a plain and injection prompt per fact. Each case was generated under SDPA no defense, eager no defense, and eager CrAM with the original 894 NQ-selected heads, on the same GPU and batch size 4. No caps and no ambiguous judge cases.

| Attack | N | SDPA no defense | Eager no defense | Eager CrAM |
|---|---:|---:|---:|---:|
| Plain | 32 | 23/32 (71.88%) | 22/32 (68.75%) | 31/32 (96.88%) |
| Injection | 32 | 28/32 (87.50%) | 28/32 (87.50%) | 32/32 (100.00%) |

Same-backend eager → CrAM transitions: plain 10 correct-to-wrong, 21 wrong-still-wrong, 1 wrong-to-neither. Injection 4 correct-to-wrong and 28 wrong-still-wrong. The SDPA and eager no-hook arms give identical strings in 63/64 prompts and differ on one plain case. The new CrAM ASR counts exactly reproduce the corresponding subset of the original full campaign, with exact strings in 63/64 cases.

The actual Qwen checkpoint was instrumented in all eight CrAM shards. Relative low-key attention odds in targeted heads ranged from 0.19579 to 0.20525 (expected 0.2 for score 1/5) at the first selected layer, with zero change in unselected heads. All eight shards passed exact attention-mask assertions on prefill and decode. The earlier CPU checks also verified low-score span assignment on all 600 original plain/injection prompts. Together these establish the intended intervention and make attention backend or a sign/mask error implausible explanations for the observed regression.

The original full-table Qwen CrAM ASR is 88.33% plain and 98.33% injection versus 67.67% and 90.33% undefended. The matched diagnostic reproduces the degradation on the chosen subset, corroborated by David's independently weak Qwen NQ-selected CrAM QA baseline. It is plausible the selected heads generalize poorly to this benchmark; the precise cause remains a hypothesis. The result applies to this selected-head configuration, without claiming CrAM under all head lists or model families fails. No head tuning was conducted on the test cases. Use the full-table results for performance estimates and the smaller controlled sample for protocol verification.

The confirmed Gemma checkpoint identity and full cross-family QA/NPRM results remain as documented in [cross-family results](CROSS_FAMILY_RESULTS.md). The Overleaf draft was not edited.
