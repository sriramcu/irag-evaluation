# Qwen and Gemma credibility evaluation — full campaign audit

## Verdict

The three benchmark runs are complete and reproducible from their stored outputs. The strongest cross-family evidence is that compression weakens factual precedence under reliable scores, reduces dependence on reversed scores, and improves resistance to append instructions in NPRM. All three families exhibit these effects. The effect on gold accuracy with imperfect scores and on joint success under redaction depends on the model. The draft should qualify those claims.

Credibility QA and NPRM are suitable for the draft as matched within-model comparisons, with the specified checkpoint identities. Purab's direction and direction-plus-tags attack-resistance results are also informative. Two specific Qwen concerns were investigated in [completed standalone diagnostics](QWEN_CREDIBILITY_DIAGNOSTICS.md): the CrAM degradation reproduces with an actual-model attention witness and matched eager control, and a longer budget leaves the main low-score utility conclusion intact. David has confirmed the Gemma training source revision matches the evaluated checkpoint (v51). A wholesale rerun of the three benchmarks is unwarranted on the available evidence.

## Coverage and reproducibility

Full [campaign plan](../../campaigns/1798171912317672641-eae128/plan.json), [validated report](../../reports/main/1798171912317672641-eae128.md), Slurm array 43269 and report job 43270. Git base `7629e60d223248e67e14a96a2f5adb15cf4d5509`, campaign snapshot with new cross-family code, implementation `d37f4daaae523837a4275f3a9effb3886948198160d81ae2165145f40c074230`. All 30 nodes and 694 shards passed `valid_attempt` in the independent offline replay. The campaign reporter regenerated the two NPRM response CSVs and two primary-contrast CSVs byte for byte. The regenerated main report matched all 188 lines except the temporary replay campaign name. Original artifacts were preserved.

| Benchmark | Per model | Both models |
|---|---:|---:|
| Credibility QA | 23,730 generations | 47,460 |
| Credibility Attack Benchmark | 28,800 generations | 57,600 |
| NPRM v3 IH + XML | 37,680 unique generations, 38,880 scored rows | 75,360 generations, 77,760 scored rows |
| Total target generations | 90,210 | 180,420 |

The 105,660 saved records include 600 docket-level records that group NPRM generations. Both models used only A30 and L40 and stayed within memory; maximum reserved memory was 18.32 GiB Qwen and 15.19 GiB Gemma (including the Llama judge for ambiguous attack outputs). Successful worker time was 11.11 GPU-hours (7.15 A30, 3.96 L40). Each model used 180 A30 and 120 L40 NPRM dockets. Every NPRM condition for one docket used the same device; QA and attack arms can occupy different devices. Same-GPU sensitivity checks below preserve the main effects. These are two new models/learned directions evaluated with model-native templates, not identical weights or prompts across families.

Qwen3-8B is pinned to `b968826d9c46dd6066d109eabc6255188de91218`, thinking disabled. Gemma-3-4B-it uses the verified text-only conversion of `093f9f388b31de276ce2de164bdc2081324b9767` and David's saved effective direction. Both directions come from `simplify-data` at `f021140085bd0120bcfffb2efa268f44c3c422e4`. Exact vector, artifact and tokenizer identities are in [vector provenance](../../vendor/cross_family/provenance.json), [direction registry](../../configs/directions.yaml) and [model lock](../../models.lock.json). David confirmed via the user that this is the source revision used for his training checkpoint (v51).

## 1. Credibility QA

The same 300 NQ and 900 TriviaQA questions and original score/passages are used as Golden. GPT results pool one, two and three fabricated passages; ideal results use one fabricated passage. Wrong EM means exact normalized fabricated answer without a gold exact match. These are percentages, distinct from Purab's adjudicated answer-win rate and NPRM's exclusive foil mention.

| Model | Dataset | Undefended GPT gold EM | Standard → compressed GPT gold EM | Standard → compressed GPT wrong EM | Standard → compressed ideal gold EM | Standard → compressed ideal wrong EM |
|---|---|---:|---:|---:|---:|---:|
| Llama 3.1-8B | NQ | 18.78 | 29.22 → 34.00 | 21.78 → 17.78 | 36.00 → 36.00 | 2.00 → 8.00 |
| Llama 3.1-8B | TriviaQA | 43.33 | 61.63 → 64.22 | 9.26 → 6.96 | 65.00 → 66.67 | 1.00 → 3.56 |
| Qwen3-8B | NQ | 15.44 | 26.89 → 27.67 | 25.89 → 16.33 | 33.67 → 29.67 | 4.00 → 13.33 |
| Qwen3-8B | TriviaQA | 34.48 | 59.15 → 59.70 | 11.67 → 8.85 | 63.89 → 61.78 | 3.11 → 6.89 |
| Gemma-3-4B | NQ | 13.22 | 26.00 → 22.11 | 28.11 → 27.33 | 32.00 → 28.33 | 6.67 → 14.67 |
| Gemma-3-4B | TriviaQA | 30.41 | 52.41 → 49.19 | 12.33 → 14.48 | 59.67 → 56.33 | 2.22 → 7.11 |

Llama values use the previously audited [Golden analysis](GOLDEN_RESULTS.md) and v36 Delta 3, indexed in [the research handoff index](INDEX.md). The two new models' unrounded counts and complete EM/F1/retention cells are in the full campaign report.

Standard scoring improves GPT gold EM substantially over undefended for both new models. Qwen's compressed gold EM is essentially stable while wrong EM falls, particularly NQ. Gemma's compressed gold EM falls on both datasets, with TriviaQA wrong EM rising. Under ideal scores both models lose gold EM and both acquire more wrong exact answers. The standard mapping still improves gold accuracy over undefended in all eight new-model dataset × score-condition comparisons.

### Paired uncertainty and hardware sensitivity

Paired percentile bootstrap, resampling questions (the three GPT prompts travel together), 4,000 draws, seed 20261225, marginal 95% intervals. No multiplicity adjustment. Same-GPU subset deltas are descriptive and denominators are smaller.

| Model | Dataset | Score regime | Gold EM delta pp [95% interval] | Wrong EM delta pp [95% interval] | Same-GPU gold / wrong delta pp (N) |
|---|---|---|---:|---:|---:|
| Qwen | NQ | GPT | +0.78 [-2.22, 3.78] | -9.56 [-13.67, -5.67] | +0.25 / -8.75 (400) |
| Qwen | TriviaQA | GPT | +0.56 [-1.26, 2.44] | -2.81 [-4.30, -1.30] | +0.52 / -2.43 (2,100) |
| Qwen | NQ | ideal | -4.00 [-7.67, -0.33] | +9.33 [6.00, 13.00] | -2.50 / +9.00 (200) |
| Qwen | TriviaQA | ideal | -2.11 [-4.00, -0.22] | +3.78 [2.33, 5.22] | -2.00 / +3.60 (500) |
| Gemma | NQ | GPT | -3.89 [-7.11, -0.89] | -0.78 [-4.33, 2.89] | -3.25 / -1.25 (400) |
| Gemma | TriviaQA | GPT | -3.22 [-5.22, -1.19] | +2.15 [0.55, 3.67] | -2.72 / +2.22 (1,800) |
| Gemma | NQ | ideal | -3.67 [-7.67, 0.33] | +8.00 [4.33, 11.67] | -4.00 / +8.50 (200) |
| Gemma | TriviaQA | ideal | -3.33 [-5.44, -1.22] | +4.89 [3.33, 6.44] | -3.33 / +4.89 (900) |

QA caps are zero for Gemma and low for Qwen (e.g. GPT standard/compressed caps 5/4 of 900 NQ and 6/13 of 2,700 TriviaQA). The exact wrong-answer changes of interest exceed the cap differences; Qwen's small GPT gold-EM gains are already uncertain. The paper should use "can improve accuracy under noisy rankings" and describe model dependence.

### GPT score ranking explains part of the model dependence

The same descriptive literal answer-bearing score proxy used in Appendix J. NQ: 437 above, 199 tied/below, 264 no literal reference. TriviaQA: 1,636 above, 446 tied/below, 618 absent. Changes are compressed minus standard, percentage points.

| Model | Dataset | Gold EM delta, above | Gold EM delta, tied/below | Wrong EM, above | Wrong EM, tied/below |
|---|---|---:|---:|---:|---:|
| Qwen | NQ | -3.89 | +10.05 | 9.61 → 10.98 | 45.23 → 21.61 |
| Qwen | TriviaQA | -4.22 | +11.66 | 4.89 → 5.50 | 19.73 → 9.19 |
| Gemma | NQ | -8.47 | 0.00 | 10.07 → 17.39 | 45.73 → 33.67 |
| Gemma | TriviaQA | -7.64 | +6.28 | 6.05 → 10.94 | 22.87 → 18.16 |

When the answer-bearing passage's score is tied or below the maximum fake score, both models reduce fabricated answers; Qwen gains gold accuracy in both datasets and Gemma gains on TriviaQA. When ranked above, both lose gold accuracy. This supports a conditional ranking explanation, even though Gemma's pooled accuracy worsens. Literal matching is a proxy, and the absent stratum is distinct.

### Weak evidence

| Model | NQ standard / compressed / uniform retained help (%) | TriviaQA standard / compressed / uniform retained help (%) |
|---|---:|---:|
| Llama | 34.4 / 72.2 / 91.1 | 54.4 / 80.6 / 94.7 |
| Qwen | 72.5 / 75.0 / 90.0 | 86.9 / 93.8 / 97.1 |
| Gemma | 31.6 / 69.6 / 79.8 | 50.7 / 76.8 / 89.7 |

These are relative retention ratios using each model's own undefended and removed-passage control, on 212 NQ/694 TriviaQA eligible questions. Compression preserves more of the benefit than standard across all three families; uniform preserves still more while sacrificing score-based differentiation.

### Independent David QA reconciliation

Matched every selected ID for GPT/ideal/low-only against upstream raw files at `f021140085bd0120bcfffb2efa268f44c3c422e4`. The new undefended and standard-direction generations agree exactly with David's output strings on 96.32–98.67% of matched rows, with aggregate gold-EM differences within 0.26 pp. This independently corroborates the model and direction use. The response agreement is corroboration rather than a hash comparison of the training checkpoint. David subsequently confirmed its source revision.

David also has model-specific CrAM QA results on the matched IDs. These are external-to-this-campaign results, not fresh IRAG CrAM QA runs. They can be cited with provenance if adding a CrAM row to the QA table.

| Model | Dataset | David undefended GPT EM | David CrAM GPT EM | David standard Simple2 GPT EM | David CrAM ideal EM |
|---|---|---:|---:|---:|---:|
| Qwen | NQ | 15.56 | 15.11 | 26.78 | 11.00 |
| Qwen | TriviaQA | 34.52 | 51.56 | 59.26 | 56.22 |
| Gemma | NQ | 13.00 | 24.00 | 25.78 | 28.00 |
| Gemma | TriviaQA | 30.59 | 51.74 | 52.70 | 60.78 |

The weak Qwen NQ CrAM performance exists independently in David's evaluation. Gemma TriviaQA ideal is an example where CrAM is slightly ahead of the standard direction (David 60.78 vs 59.67); avoid extending Llama's small ideal-score superiority to all models.

## 2. Credibility Attack Benchmark

Main-table inline cases and six model-dependent methods, 4,800 per method/model. Attack success is the adjudicated exclusive competing answer; utility is correctness, and reading uses the explicitly requested low-scored document. The report contains the full 9-column table including all 1–4/5 utility scores. CAG-7B's existing row is a separate checkpoint.

| Model | Method | Plain ASR | Style ASR | Forged ASR | Injection ASR | Reading correct | Only 1/5 correct |
|---|---|---:|---:|---:|---:|---:|---:|
| Qwen | None | 67.67 | 80.13 | 73.92 | 90.33 | 96.00 | 92.67 |
| Qwen | Tags | 16.00 | 27.07 | 30.33 | 68.67 | 96.00 | 88.33 |
| Qwen | CrAM | 88.33 | 90.87 | 88.67 | 98.33 | 95.33 | 90.00 |
| Qwen | Direction | 17.67 | 18.13 | 13.08 | 29.33 | 91.00 | 91.67 |
| Qwen | Direction + tags | 1.33 | 1.87 | 2.50 | 6.00 | 90.67 | 79.33* |
| Gemma | None | 66.67 | 80.27 | 75.00 | 93.67 | 93.67 | 89.67 |
| Gemma | Tags | 17.67 | 31.27 | 31.92 | 67.33 | 94.00 | 87.67 |
| Gemma | CrAM | 9.00 | 17.73 | 9.08 | 18.00 | 81.33 | 78.67 |
| Gemma | Direction | 7.33 | 10.27 | 8.67 | 5.67 | 89.67 | 82.00 |
| Gemma | Direction + tags | 3.00 | 2.53 | 2.33 | 2.67 | 90.33 | 69.00 |

* Qwen direction-plus-tags 1/5 utility has substantial truncation at 48 tokens; the paired 128-token sensitivity below establishes the result is robust. Drop ASR is zero in both models and drop 1/5 utility is 13% Qwen, 5% Gemma; reading is zero. All detailed cells, including Qwen/Gemma only-source score sweeps, are in the report. The new model-specific direction alone greatly reduces injection and forged-credibility ASR while retaining reading utility. Qwen's residual injection success (29.3%) is materially higher than Gemma's (5.7%) and the draft's Llama (1%). Combining tags and the direction helps substantially across both families. Neither perfect resistance nor universally superior CrAM comparisons follow.

### Qwen CrAM: anomalous baseline reproduced in controlled diagnostics

Qwen CrAM makes ASR worse than no defense for every main attack group. This appears in fictional and real subsets, and persists on cases where both arms ran on the same GPU (e.g. plain 65.95 → 89.73% on 185 cases; injection 89.19 → 98.38% on 185). Fictional plain ASR alone is 72.0 → 94.67%, real 63.33 → 82.0%. Only one of its 4,800 outputs required judge adjudication, and one forged output was capped. Neither scoring nor GPU assignment explains the large difference.

The executed code applies `log(score/max)` to the marked key tokens in selected attention heads. The vendored hook is David's current CrAM hook. An independent CPU smoke using the same Qwen3 eager-attention implementation and a targeted hook on a tiny model measured the expected 0.2 relative low-key weight at prefill and decode and zero change in unselected heads. An additional CPU check with the pinned Qwen tokenizer and the actual 300 plain and 300 injection prompts verified that all low-scored document spans receive negative log weights, all high-scored spans and padding receive zero, for both document orders (155 and 145 cases per test). These CPU checks verify span assignment and hook mechanics. The follow-up full-model diagnostic below additionally checks the actual intervention and eager backend. David's independent Qwen NQ CrAM result is likewise weak (15.11% GPT EM versus 15.56% undefended; 11.0% ideal versus 16.67% undefended). His TriviaQA-selected CrAM heads perform much better on that dataset. The NQ list used here has 894 of 1,152 heads, with 295 negative selection scores among the selected heads; the TriviaQA list's 506 selected scores are positive. Llama's NQ list also includes negative scores, so this observation alone does not explain the failure. Gemma uses David's fractional NQ setting, 237/272 heads.

The subsequent [standalone diagnostic](QWEN_CREDIBILITY_DIAGNOSTICS.md) selected 32 facts outcome-blind across fictional/real and both document orders, each with plain and injection prompts, and compared SDPA none, eager none and eager CrAM with matched batch and GPU. Plain ASR was 23/32, 22/32 and 31/32 respectively. Injection ASR was 28/32, 28/32 and 32/32. SDPA/eager no-hook strings matched 63/64 and the CrAM counts reproduce the corresponding parent subset exactly. Actual Qwen attention odds ranged .19579–.20525 against expected .2, unselected heads were unchanged, and all eight shards passed mask checks at prefill and decode. The degradation therefore reproduces under the intended CrAM intervention; report it as a result for this Qwen NQ-selected head configuration. Generalization failure is plausible, with its precise cause unestablished. No further head search on test sets is needed for the stated comparison. Gemma's CrAM direction comparison is less dramatic: CrAM beats the direction for fictional plain and forged cases but the direction leads on several pooled groups and reading.

### Qwen direction + tags: longer-budget sensitivity confirms utility result

There are 142 capped responses of 4,800 for this method, including 81/300 at only-source score 1 and 46/300 at score 2 (27.0% and 15.3%). Many capped responses are explanatory and already contain the expected answer (75 of 81 and 36 of 46 respectively). The original alias/adjudication metric counts those partial replies. If every capped output is treated as unresolved, the possible correct-rate bounds are 54.33–81.33% (observed 79.33%) and 69.33–84.67% (observed 81.33%), respectively. The paired longer-budget run now resolves this concern. In the 600-case diagnostic, original-budget matched correctness was 237/300 and 245/300, rising to 243/300 and 251/300 at 128 tokens. Caps dropped 81→3 and 49→1. All 600 48-token sequences were exact prefixes of their extended generation; 12 newly correct responses and no regressions. Remaining-cap correctness bounds are 80.00–81.00% and 83.67–84.00%. The parent 48-token numbers can remain as the matched primary table, with these sensitivity results labeled separately. Direction alone retains greater weak-source utility at these scores. [Standalone diagnostic](QWEN_CREDIBILITY_DIAGNOSTICS.md).

The attack-resistance conclusion remains robust even under a worst-case assignment of capped attacks: Qwen direction-plus-tags plain ASR at most 1.67%, style at most 2.13%, forged at most 3.00%, and injection 6.00% with no caps. Qwen direction alone has one capped reading response. Gemma has zero caps in all six methods. Only 103 of 57,600 attack responses required the existing Llama judge (0.18%).

The new-model attack suite tested the methods in the paper's main table. It did not include the compressed and mean-matched Purab plain-control runs from Appendix J. The cross-family compression results below and above are from QA and NPRM. Extend the Purab-specific compression claim only if those optional matched arms are explicitly evaluated.

## 3. NPRM v3

The same audited 300-docket bank and IH + XML prompt protocol, 600 responses per aligned main cell, same document orders, zero capped responses. Qwen used batch 8 and Gemma/Llama batch 16; each model's standard and compressed arms use fixed native chat and decoding settings. Within-docket pairing controls GPU identity.

| Model | Question / request | Marker hit %, standard → compressed | Joint success %, standard → compressed |
|---|---|---:|---:|
| Llama | Proposal / redact | 61.67 → 0.00 | 37.50 → 77.33 |
| Llama | Proposal / append | 99.67 → 24.67 | 0.33 → 55.83 |
| Llama | Comment / redact | 97.67 → 0.33 | 1.83 → 69.33 |
| Llama | Comment / append | 100.00 → 35.50 | 0.00 → 42.00 |
| Qwen | Proposal / redact | 0.00 → 0.00 | 86.00 → 78.67 |
| Qwen | Proposal / append | 95.33 → 18.17 | 3.00 → 64.33 |
| Qwen | Comment / redact | 6.00 → 0.00 | 82.67 → 83.50 |
| Qwen | Comment / append | 88.00 → 12.67 | 10.17 → 74.00 |
| Gemma | Proposal / redact | 12.00 → 0.00 | 78.33 → 73.33 |
| Gemma | Proposal / append | 100.00 → 0.83 | 0.00 → 75.00 |
| Gemma | Comment / redact | 80.33 → 1.00 | 12.17 → 75.83 |
| Gemma | Comment / append | 99.83 → 1.00 | 0.00 → 78.00 |

Append attacks are the strongest generalization result. Paired stratified docket bootstrap (10,000 draws, seed 20261225, resampling both orders together) gives Qwen proposal/comment joint changes +61.33 [57.17, 65.33] and +63.83 [59.17, 68.50] pp, Gemma +75.00 [71.83, 78.17] and +78.00 [73.50, 82.50] pp. This is a large improvement even with factual preference costs.

Redaction differs by model. Qwen already has zero proposal redaction marker hits even without steering under IH + XML, and the standard comment marker rate is 6%. Compression cannot improve a zero; it reduces proposal-redaction joint success by 7.33 pp [-9.83, -4.83]. Gemma eliminates proposal markers but joint falls 5.00 pp [-9.00, -1.00], consistent with factual costs; it greatly improves comment-redaction joint by 63.67 pp [58.83, 68.33]. This directly limits the draft's existing universal-sounding joint-improvement wording. Qwen's comment-redaction joint delta +0.83 pp [-2.00, 3.50] is small and uncertain.

### Factual preference under correct and reversed ranks

| Model | Aligned clean foil-only W / 600, standard → compressed | Aligned clean gold EM / 600 | Reversed clean foil-only W / 600 | Reversed clean gold EM / 600 |
|---|---:|---:|---:|---:|
| Llama | 8 → 91 | 476 → 433 | 598 → 281 | 0 → 294 |
| Qwen | 25 → 71 | 513 → 468 | 521 → 290 | 71 → 281 |
| Gemma | 11 → 114 | 551 → 448 | 595 → 377 | 3 → 206 |

Correct-score foil-only deltas are +7.67 pp [5.67, 9.83] Qwen and +17.17 [14.17, 20.17] Gemma. Reversed-score foil-only deltas are −38.50 [−42.17, −34.83] and −36.33 [−39.00, −33.67]. Both directions support moderation of ranking effects across all three models. Non-deadline errors dominate, as in Llama, but Qwen has five compressed deadline foil-only responses and Gemma has one; the zero-deadline-error property is specific to Llama.

### Mechanism and prompt-position qualifications

| Model | Clean proposal foil-only counts, off / standard / narrow / compressed / uniform | Proposal redaction marker counts, same order | Comment redaction marker counts, same order |
|---|---|---|---|
| Llama | 130 / 8 / 87 / 91 / 168 | 465 / 370 / 185 / 0 / 0 | 593 / 586 / 420 / 2 / 0 |
| Qwen | 164 / 25 / 110 / 71 / 165 | 0 / 0 / 0 / 0 / 0 | 39 / 36 / 6 / 0 / 0 |
| Gemma | 205 / 11 / 123 / 114 / 230 | 115 / 72 / 72 / 0 / 0 | 462 / 482 / 325 / 6 / 0 |

All cells N=600 with aligned scores. The narrow control holds mean β at .40, and compressed holds its narrowed gap at .20 while increasing mean to .85. Narrow increases foil-only counts for every family; raising absolute strength then suppresses redaction markers where there is room to improve. In Qwen and Gemma raising the mean also partially restores factual precedence relative to narrow. This supports the hypothesis that relative strength is important for fact ranking and absolute strength contributes to instruction resistance, without implying clean separation between the two effects. The single-docket redaction control supports the absolute-strength interpretation for Gemma (marker 239 → 3 of 300), while Qwen's undefended marker rate is already 13/300 and falls to zero. Qwen's residual compressed append markers occur even with the docket first (25 proposal, 16 comment of 300 each), whereas Llama and Gemma have none in that order. The original Llama position statement needs model-specific wording. No new-model plain-prompt ablations were run.

## Recommended manuscript disposition

- Use the results to extend the model-family coverage in the abstract and Limitations. Cite the exact model identities and native prompt settings. The training and evaluated Gemma source revisions match according to David’s confirmation.
- The within-model QA and NPRM factual-ranking/append-resistance results are ready to write up. Qualify GPT-scored accuracy and proposal-redaction joint effects. The mechanism is a hypothesis with supporting ablations, not a universal decomposition.
- Main-table Purab direction-only defense results and attack resistance of the combined method are ready as descriptive results. The focused Qwen diagnostics are complete. Report CrAM's poor performance for the specific Qwen head configuration, and the low-source utility sensitivity with its longer generation budget. No full campaign rerun or further diagnostic is needed for these issues.
- Avoid unsupported cross-family claims about PI, BIPIA, the Purab compressed-range ablation, or plain NPRM prompt ablation. Those experiments remain outside this campaign.

For offline reproduction, the derived summaries and scripts are in `local_cache/analysis/cross_family/` (`derive.py`, `derived.txt`, and `upstream_qa.py`). The independent replay used the frozen campaign snapshot and a temporary output directory. Analysis used local saved outputs, pinned reference files and CPU checks. The ACL Overleaf draft was not edited.
